"""Free-only, three-provider LLM router with failover across a model fleet.

Order: NVIDIA NIM -> TokenHarbor -> OneAIAPIKey.

Policy: only zero-cost models are ever called.
  * TokenHarbor / OneAIAPIKey: model IDs must end in ':free'.
  * NVIDIA NIM: model IDs must appear in the discovered free catalog.

The catalog lives in data/presets/free_models.json and is produced by a tiny
12-token probe of every free candidate. The router tries the preferred models
first, then the rest of that provider's free pool, before moving to the next
provider. Every call returns text plus provider/model/latency metadata and a
per-attempt trace. Secrets are never logged or returned.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = REPO_ROOT / "data" / "presets" / "free_models.json"

DEFAULT_TIMEOUT = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
DEFAULT_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "512"))
DEFAULT_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))
DEFAULT_MAX_MODELS_PER_PROVIDER = int(os.getenv("LLM_MAX_MODELS_PER_PROVIDER", "0"))
DEFAULT_DEADLINE_S = float(os.getenv("LLM_DEADLINE_SECONDS", "75"))

# Used only when data/presets/free_models.json is absent (fresh clone).
FALLBACK_FREE_MODELS: dict[str, tuple[str, ...]] = {
    "nvidia": (
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "nvidia/nemotron-3-ultra-550b-a55b",
        "moonshotai/kimi-k3.1-pro",
    ),
    "tokenharbor": (
        "deepseek-v4.1-flash:free",
        "deepseek-v4-flash:free",
        "mimo-v2.5:free",
        "mimo-v2.6-flash:free",
    ),
    "oneai": (
        "nvidia-deepseek-v4-1-flash:free",
        "qwen-qwen3.8-27b:free",
        "qwen4-35b-abliterated:free",
        "gpt-6-luna:free",
        "glm-4.7-flash:free",
        "lfm-3-1-7b:free",
        "nvidia-nemotron-3-ultra-550b-a55b-1:free",
        "step-5:free",
    ),
}

# Quality / latency preference. Any discovered free model not listed here is
# appended afterwards, so the whole free fleet remains available.
PREFERRED_ORDER: dict[str, tuple[str, ...]] = {
    "nvidia": (
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "nvidia/nemotron-3-ultra-550b-a55b",
        "moonshotai/kimi-k3.1-pro",
        "mistralai/mistral-large-4-1t-a52b",
        "thinkingmachines/inkling-2-small",
        "stepfun-ai/step-5-preview",
        "poolside/laguna-xs-2.1",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "minimaxai/minimax-m3.1-flash",
    ),
    "tokenharbor": (
        "deepseek-v4.1-flash:free",
        "deepseek-v4-flash:free",
        "mimo-v2.5:free",
        "mimo-v2.6-flash:free",
    ),
    "oneai": (
        "nvidia-deepseek-v4-1-flash:free",
        "qwen-qwen3.8-27b:free",
        "qwen4-35b-abliterated:free",
        "gpt-6-luna:free",
        "glm-4.7-flash:free",
        "lfm-3-1-7b:free",
        "nvidia-nemotron-3-ultra-550b-a55b-1:free",
        "step-5:free",
        "hy4-flash:free",
        "ernie-5.5-flash-preview-2:free",
        "nemotron-3-5-lightning:free",
        "nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "nemotron-3.5-super-vl:free",
        "laguna-xs-2.1:free",
        "minimaxai-minimax-m3-1-flash:free",
        "deepseek-v4-flash-0731-1:free",
        "ernie-5.5-flash-preview:free",
        "nvidia-nemotron-3-ultra-550b-a55b-3:free",
        "nemotron-3-5-lightning-1:free",
        "nemotron-3-nano-omni-30b-a3b-reasoning-1:free",
        "nemotron-3.5-super-vl-2:free",
        "qwen3.8-27b-uncensored:free",
        "redhatai-kimi-k3-nvfp4:free",
    ),
}


def _load_catalog() -> dict[str, Any]:
    try:
        return json.loads(CATALOG_PATH.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


_CATALOG: dict[str, Any] = _load_catalog()


def _catalog_ids(name: str) -> tuple[str, ...]:
    block = ((_CATALOG.get("providers") or {}).get(name) or {})
    ids = [
        item.get("id")
        for item in block.get("models", [])
        if isinstance(item, dict) and item.get("id")
    ]
    if not ids:
        ids = list(FALLBACK_FREE_MODELS.get(name, ()))
    preferred = [m for m in PREFERRED_ORDER.get(name, ()) if m in ids]
    rest = [m for m in ids if m not in preferred]
    return tuple(preferred + rest)


def catalog_info() -> dict[str, Any]:
    """Non-secret metadata about the free-model catalog."""
    return {
        "path": str(CATALOG_PATH),
        "generated_at": _CATALOG.get("generated_at"),
        "policy": _CATALOG.get("policy", "free-only"),
        "providers": {
            name: len(_catalog_ids(name)) for name in ("nvidia", "tokenharbor", "oneai")
        },
    }


@dataclass(frozen=True)
class Provider:
    """One OpenAI-compatible endpoint with a free-only model pool."""

    name: str
    label: str
    api_key_env: str
    base_url_env: str
    default_base_url: str
    model_env: str
    default_model: str
    free_models: tuple[str, ...] = ()

    @property
    def api_key(self) -> str:
        return os.getenv(self.api_key_env, "").strip()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def base_url(self) -> str:
        # The base URL host must match the InstaBox secret's allowed host,
        # otherwise the outbound proxy will not inject the real key.
        return os.getenv(self.base_url_env, self.default_base_url).rstrip("/")

    @property
    def models(self) -> tuple[str, ...]:
        pool = self.free_models or _catalog_ids(self.name)
        override = os.getenv(self.model_env, "").strip()
        if override and _is_free_model(self.name, override, pool):
            return (override,) + tuple(m for m in pool if m != override)
        if override and override not in pool:
            log.warning("Ignoring non-free model override for %s: %s", self.name, override)
        return pool

    @property
    def model(self) -> str:
        models = self.models
        return models[0] if models else self.default_model


def _is_free_model(name: str, model: str, pool: tuple[str, ...]) -> bool:
    if model in pool:
        return True
    if name in ("tokenharbor", "oneai"):
        return model.endswith(":free")
    return False


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        name="nvidia",
        label="NVIDIA NIM",
        api_key_env="NVIDIA_API_KEY",
        base_url_env="NVIDIA_BASE_URL",
        default_base_url="https://integrate.api.nvidia.com/v1",
        model_env="NVIDIA_MODEL",
        default_model="nvidia/nemotron-3.5-bolt-e4b",
        free_models=_catalog_ids("nvidia"),
    ),
    Provider(
        name="tokenharbor",
        label="TokenHarbor",
        api_key_env="TOKENHARBOR_API_KEY",
        base_url_env="TOKENHARBOR_BASE_URL",
        default_base_url="https://tokenharbor.ai/v1",
        model_env="TOKENHARBOR_MODEL",
        default_model="deepseek-v4.1-flash:free",
        free_models=_catalog_ids("tokenharbor"),
    ),
    Provider(
        name="oneai",
        label="OneAIAPIKey",
        api_key_env="ONEAIAPIKEY_API_KEY",
        base_url_env="ONEAI_BASE_URL",
        default_base_url="https://api.oneaiapikey.com/v1",
        model_env="ONEAI_MODEL",
        default_model="nvidia-deepseek-v4-1-flash:free",
        free_models=_catalog_ids("oneai"),
    ),
)


@dataclass
class ProviderAttempt:
    provider: str
    label: str
    model: str
    ok: bool
    latency_ms: int
    error: str | None = None


@dataclass
class LLMResponse:
    text: str
    provider: str | None
    provider_label: str | None
    model: str | None
    latency_ms: int
    ok: bool
    attempts: list[ProviderAttempt] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "provider": self.provider,
            "provider_label": self.provider_label,
            "model": self.model,
            "latency_ms": self.latency_ms,
            "ok": self.ok,
            "attempts": [asdict(a) for a in self.attempts],
            "error": self.error,
        }


def provider_status() -> list[dict[str, Any]]:
    """Describe configured providers and their free model pools (no key values)."""
    return [
        {
            "name": p.name,
            "label": p.label,
            "configured": p.configured,
            "base_url": p.base_url,
            "model": p.model,
            "models": list(p.models),
            "free_model_count": len(p.models),
            "policy": "free-only",
        }
        for p in PROVIDERS
    ]


def _get_provider(name: str) -> Provider:
    for p in PROVIDERS:
        if p.name == name:
            return p
    raise KeyError(f"unknown provider: {name}")


def _clean_error(exc: BaseException) -> str:
    """Short, key-free error text."""
    text = f"{type(exc).__name__}: {exc}".replace("\n", " ")
    text = re.sub(r"(nvapi-|thk_live_|sk-|ibsec_|ibk_)[A-Za-z0-9._*\-]{4,}", r"\1[redacted]", text)
    text = re.sub(r"Bearer\s+[A-Za-z0-9._\-]+", "Bearer [redacted]", text)
    for p in PROVIDERS:
        key = p.api_key
        if key and key in text:
            text = text.replace(key, "[redacted]")
    return text[:400]


def _extract_text(response: Any) -> str:
    choices = getattr(response, "choices", None) or []
    if not choices:
        return ""
    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", None)
    if isinstance(content, str):
        return content.strip()
    # Some gateways return a list of content parts.
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(str(part.get("text", "")))
            else:
                parts.append(str(getattr(part, "text", "")))
        return "".join(parts).strip()
    return ""


def _call(
    provider: Provider,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    timeout: float,
    allow_empty: bool = False,
) -> tuple[str, int, str]:
    if not provider.configured:
        raise RuntimeError(f"{provider.api_key_env} is not set")

    client = OpenAI(
        api_key=provider.api_key,
        base_url=provider.base_url,
        timeout=timeout,
        max_retries=0,
    )
    started = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )
    except TypeError:
        # Newer OpenAI-compatible servers renamed max_tokens.
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_completion_tokens=max_tokens,
            temperature=temperature,
        )
    latency_ms = int((time.perf_counter() - started) * 1000)
    text = _extract_text(response)
    if not text and not allow_empty:
        raise RuntimeError("empty completion")
    return text, latency_ms, model


def ask_free_llm(
    prompt: str,
    system: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    temperature: float = DEFAULT_TEMPERATURE,
    timeout: float = DEFAULT_TIMEOUT,
    max_models_per_provider: int = DEFAULT_MAX_MODELS_PER_PROVIDER,
    deadline_s: float = DEFAULT_DEADLINE_S,
) -> LLMResponse:
    """Ask the free fleet, failing over across providers and models.

    Returns an LLMResponse even when every free model fails (ok=False).
    """
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    attempts: list[ProviderAttempt] = []
    started = time.perf_counter()
    deadline_hit = False

    for provider in PROVIDERS:
        if not provider.configured:
            attempts.append(
                ProviderAttempt(
                    provider=provider.name,
                    label=provider.label,
                    model=provider.model,
                    ok=False,
                    latency_ms=0,
                    error=f"{provider.api_key_env} not set",
                )
            )
            continue

        models = provider.models
        if max_models_per_provider > 0:
            models = models[:max_models_per_provider]

        for model in models:
            if time.perf_counter() - started > deadline_s:
                deadline_hit = True
                break
            try:
                text, latency_ms, used_model = _call(
                    provider, model, messages, max_tokens, temperature, timeout
                )
                attempts.append(
                    ProviderAttempt(
                        provider=provider.name,
                        label=provider.label,
                        model=used_model,
                        ok=True,
                        latency_ms=latency_ms,
                    )
                )
                log.info("LLM answered by %s/%s in %d ms", provider.name, used_model, latency_ms)
                return LLMResponse(
                    text=text,
                    provider=provider.name,
                    provider_label=provider.label,
                    model=used_model,
                    latency_ms=latency_ms,
                    ok=True,
                    attempts=attempts,
                )
            except Exception as exc:  # noqa: BLE001 - failover is the point
                err = _clean_error(exc)
                log.warning("Free model %s/%s failed: %s", provider.name, model, err)
                attempts.append(
                    ProviderAttempt(
                        provider=provider.name,
                        label=provider.label,
                        model=model,
                        ok=False,
                        latency_ms=0,
                        error=err,
                    )
                )
        if deadline_hit:
            break

    return LLMResponse(
        text="",
        provider=None,
        provider_label=None,
        model=None,
        latency_ms=0,
        ok=False,
        attempts=attempts,
        error="deadline exceeded while trying free models" if deadline_hit else "all free models failed",
    )


def ping_provider(name: str, timeout: float = 15.0, max_models: int = 3) -> ProviderAttempt:
    """Tiny 5-token health check for one provider's free pool."""
    provider = _get_provider(name)
    messages = [{"role": "user", "content": "Reply with the single word OK."}]
    if not provider.configured:
        return ProviderAttempt(
            provider=provider.name,
            label=provider.label,
            model=provider.model,
            ok=False,
            latency_ms=0,
            error=f"{provider.api_key_env} not set",
        )

    models = provider.models
    if max_models > 0:
        models = models[:max_models]
    errors: list[str] = []
    for model in models:
        try:
            text, latency_ms, used_model = _call(
                provider, model, messages, 5, 0.0, timeout, allow_empty=True
            )
            return ProviderAttempt(
                provider=provider.name,
                label=provider.label,
                model=used_model,
                ok=True,
                latency_ms=latency_ms,
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{model}: {_clean_error(exc)}")

    return ProviderAttempt(
        provider=provider.name,
        label=provider.label,
        model=provider.model,
        ok=False,
        latency_ms=0,
        error=" | ".join(errors)[:400],
    )


def ping_all(timeout: float = 15.0, max_models: int = 3) -> list[ProviderAttempt]:
    return [ping_provider(p.name, timeout=timeout, max_models=max_models) for p in PROVIDERS]


def ping_all_models(
    timeout: float = 20.0,
    limit_per_provider: int = 0,
    progress: Any = None,
) -> list[dict[str, Any]]:
    """Probe every free model sequentially.

    OneAI enforces a single free-lane request at a time, so this must not be
    parallelised. progress is an optional callable(done, total, result).
    """
    messages = [{"role": "user", "content": "Reply with the single word OK."}]
    jobs: list[tuple[Provider, str]] = []
    for provider in PROVIDERS:
        models = provider.models
        if limit_per_provider > 0:
            models = models[:limit_per_provider]
        for model in models:
            jobs.append((provider, model))

    results: list[dict[str, Any]] = []
    for index, (provider, model) in enumerate(jobs, start=1):
        if not provider.configured:
            result = {
                "provider": provider.name,
                "label": provider.label,
                "model": model,
                "ok": False,
                "latency_ms": 0,
                "error": f"{provider.api_key_env} not set",
            }
        else:
            try:
                _, latency_ms, _ = _call(
                    provider, model, messages, 5, 0.0, timeout, allow_empty=True
                )
                result = {
                    "provider": provider.name,
                    "label": provider.label,
                    "model": model,
                    "ok": True,
                    "latency_ms": latency_ms,
                    "error": None,
                }
            except Exception as exc:  # noqa: BLE001
                result = {
                    "provider": provider.name,
                    "label": provider.label,
                    "model": model,
                    "ok": False,
                    "latency_ms": 0,
                    "error": _clean_error(exc),
                }
        results.append(result)
        if callable(progress):
            progress(index, len(jobs), result)
    return results
