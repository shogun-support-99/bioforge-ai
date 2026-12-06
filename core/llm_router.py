"""OpenAI-compatible three-provider LLM router with failover.

Order: NVIDIA NIM -> TokenHarbor -> OneAIAPIKey.

Every call returns the text plus provider/model/latency metadata. A failed or
empty provider response falls through to the next provider; the caller always
gets a structured result instead of an exception.

Secrets are read from the environment (on InstaBox they are ibsec_ proxy
placeholders). Values are never logged or returned.
"""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from openai import OpenAI

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = float(os.getenv("LLM_TIMEOUT_SECONDS", "20"))
DEFAULT_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "320"))
DEFAULT_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))


@dataclass(frozen=True)
class Provider:
    """One OpenAI-compatible endpoint."""

    name: str
    label: str
    api_key_env: str
    base_url_env: str
    default_base_url: str
    model_env: str
    default_model: str

    @property
    def api_key(self) -> str:
        return os.getenv(self.api_key_env, "").strip()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def base_url(self) -> str:
        # NOTE: the base URL host must match the InstaBox secret's allowed host,
        # otherwise the outbound proxy will not inject the real key.
        return os.getenv(self.base_url_env, self.default_base_url).rstrip("/")

    @property
    def model(self) -> str:
        return os.getenv(self.model_env, self.default_model).strip()


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        name="nvidia",
        label="NVIDIA NIM",
        api_key_env="NVIDIA_API_KEY",
        base_url_env="NVIDIA_BASE_URL",
        default_base_url="https://integrate.api.nvidia.com/v1",
        model_env="NVIDIA_MODEL",
        default_model="nvidia/nemotron-3.5-bolt-e4b",
    ),
    Provider(
        name="tokenharbor",
        label="TokenHarbor",
        api_key_env="TOKENHARBOR_API_KEY",
        base_url_env="TOKENHARBOR_BASE_URL",
        default_base_url="https://tokenharbor.ai/v1",
        model_env="TOKENHARBOR_MODEL",
        default_model="deepseek-v4.1-flash",
    ),
    Provider(
        name="oneai",
        label="OneAIAPIKey",
        api_key_env="ONEAIAPIKEY_API_KEY",
        base_url_env="ONEAI_BASE_URL",
        default_base_url="https://api.oneaiapikey.com/v1",
        model_env="ONEAI_MODEL",
        default_model="nvidia-deepseek-v4-1-flash:free",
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
    """Describe the configured providers without revealing key values."""
    return [
        {
            "name": p.name,
            "label": p.label,
            "configured": p.configured,
            "base_url": p.base_url,
            "model": p.model,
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
            model=provider.model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )
    except TypeError:
        # Newer OpenAI-compatible servers renamed max_tokens.
        response = client.chat.completions.create(
            model=provider.model,
            messages=messages,
            max_completion_tokens=max_tokens,
            temperature=temperature,
        )
    latency_ms = int((time.perf_counter() - started) * 1000)
    text = _extract_text(response)
    if not text and not allow_empty:
        raise RuntimeError("empty completion")
    return text, latency_ms, provider.model


def ask_free_llm(
    prompt: str,
    system: str | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    temperature: float = DEFAULT_TEMPERATURE,
    timeout: float = DEFAULT_TIMEOUT,
) -> LLMResponse:
    """Ask the first healthy provider, failing over in order.

    Returns an LLMResponse even when every provider fails (ok=False).
    """
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    attempts: list[ProviderAttempt] = []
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
        try:
            text, latency_ms, model = _call(provider, messages, max_tokens, temperature, timeout)
            attempts.append(
                ProviderAttempt(
                    provider=provider.name,
                    label=provider.label,
                    model=model,
                    ok=True,
                    latency_ms=latency_ms,
                )
            )
            log.info("LLM answered by %s in %d ms", provider.name, latency_ms)
            return LLMResponse(
                text=text,
                provider=provider.name,
                provider_label=provider.label,
                model=model,
                latency_ms=latency_ms,
                ok=True,
                attempts=attempts,
            )
        except Exception as exc:  # noqa: BLE001 - failover is the point
            err = _clean_error(exc)
            log.warning("LLM provider %s failed: %s", provider.name, err)
            attempts.append(
                ProviderAttempt(
                    provider=provider.name,
                    label=provider.label,
                    model=provider.model,
                    ok=False,
                    latency_ms=0,
                    error=err,
                )
            )

    return LLMResponse(
        text="",
        provider=None,
        provider_label=None,
        model=None,
        latency_ms=0,
        ok=False,
        attempts=attempts,
        error="all providers failed",
    )


def ping_provider(name: str, timeout: float = 15.0) -> ProviderAttempt:
    """Tiny 5-token health check for one provider (used by diagnostics)."""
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
    try:
        text, latency_ms, model = _call(provider, messages, 5, 0.0, timeout, allow_empty=True)
        return ProviderAttempt(
            provider=provider.name,
            label=provider.label,
            model=model,
            ok=True,
            latency_ms=latency_ms,
        )
    except Exception as exc:  # noqa: BLE001
        return ProviderAttempt(
            provider=provider.name,
            label=provider.label,
            model=provider.model,
            ok=False,
            latency_ms=0,
            error=_clean_error(exc),
        )


def ping_all(timeout: float = 15.0) -> list[ProviderAttempt]:
    return [ping_provider(p.name, timeout=timeout) for p in PROVIDERS]
