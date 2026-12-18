import { useEffect, useState } from "react";
import { ArrowRight, BookOpenCheck, Cpu, FlaskConical, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { api, type ShowcaseStory } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { VerifySourceDrawer } from "@/components/VerifySourceDrawer";
import { cn } from "@/lib/utils";

type Props = {
  variant?: "cards" | "strip";
};

const BADGE: Record<ShowcaseStory["badge"], { label: string; tone: "safe" | "amber" | "accent" }> = {
  live: { label: "Live · Rust", tone: "safe" },
  cached: { label: "Cached showcase", tone: "amber" },
  "python-fallback": { label: "Python fallback", tone: "amber" },
};

export function DiscoveryStories({ variant = "cards" }: Props) {
  const [stories, setStories] = useState<ShowcaseStory[]>([]);
  const [failed, setFailed] = useState(false);
  const [active, setActive] = useState<ShowcaseStory | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .showcaseStories()
      .then((value) => {
        if (alive) setStories(value.stories);
      })
      .catch(() => {
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
    };
  }, []);

  if (variant === "strip") {
    if (failed || stories.length === 0) return null;
    return (
      <>
        <div data-testid="studio-story-strip" className="border-b border-hairline bg-elevated/30">
          <div className="flex items-center gap-2 overflow-x-auto px-3 py-1.5 sm:px-4 lg:px-6">
            <span className="hidden shrink-0 items-center gap-1.5 text-[9px] font-semibold uppercase tracking-[0.12em] text-muted sm:flex">
              <BookOpenCheck className="h-3 w-3 text-accent-strong" /> Discovery replay
            </span>
            {stories.map((story) => (
              <div key={story.id} className="flex shrink-0 items-center rounded-lg border border-hairline bg-panel">
                <Link to={story.href} className="group flex items-center gap-2 px-2.5 py-1.5 text-[10px] font-medium text-ink">
                  <span className={cn("h-1.5 w-1.5 rounded-full", story.badge === "live" ? "bg-safe" : "bg-amber")} />
                  {story.title}
                  <ArrowRight className="h-3 w-3 text-muted transition-colors group-hover:text-accent-strong" />
                </Link>
                <button
                  type="button"
                  data-testid={"story-verify-" + story.id}
                  aria-label={"Verify source for " + story.title}
                  title="Verify source"
                  onClick={() => setActive(story)}
                  className="grid h-7 w-7 place-items-center border-l border-hairline text-muted hover:text-accent-strong"
                >
                  <ShieldCheck className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        </div>
        <VerifySourceDrawer open={Boolean(active)} onClose={() => setActive(null)} story={active} title={active?.title} />
      </>
    );
  }

  return (
    <section id="stories" data-testid="discovery-stories" className="mx-auto max-w-[1280px] px-5 py-14 lg:px-8 lg:py-16">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">
            <BookOpenCheck className="h-3.5 w-3.5 text-accent-strong" /> One-click discovery replay
          </div>
          <h2 className="mt-2 text-3xl font-semibold tracking-[-0.03em] md:text-4xl">Zero to insight, in one click.</h2>
          <p className="mt-2 max-w-[540px] text-xs leading-6 text-muted">
            Replay a resistance mutation, a de novo binder, or a clinical CYP450 conflict. Every card carries
            a verifiable SHA-256 receipt and names its compute engine.
          </p>
        </div>
        <Badge tone="accent"><Cpu className="mr-1 h-3 w-3" /> Rust · PyO3 native</Badge>
      </div>

      <div className="mt-8 grid gap-4 lg:grid-cols-3">
        {stories.length === 0
          ? [0, 1, 2].map((index) => (
              <div key={index} className="h-[280px] animate-pulse rounded-xl border border-hairline bg-elevated/40" />
            ))
          : stories.map((story, index) => {
              const badge = BADGE[story.badge] ?? BADGE.live;
              return (
                <article
                  key={story.id}
                  data-testid={"story-card-" + story.id}
                  className="bf-reveal flex flex-col rounded-xl border border-hairline bg-panel p-5 shadow-panel"
                  style={{ "--bf-delay": index * 70 + "ms" } as React.CSSProperties}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-elevated text-ink">
                      <FlaskConical className="h-[18px] w-[18px]" strokeWidth={1.5} />
                    </span>
                    <Badge tone={badge.tone}>{badge.label}</Badge>
                  </div>
                  <h3 className="mt-4 text-base font-semibold tracking-tight">{story.title}</h3>
                  <p className="mt-1 text-[11px] leading-5 text-muted">{story.subtitle}</p>

                  <div className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-hairline bg-hairline">
                    {story.metrics.slice(0, 4).map((metric) => (
                      <div key={metric.label} className="bg-panel px-3 py-2.5">
                        <div className="text-[9px] font-medium uppercase tracking-[0.06em] text-muted">{metric.label}</div>
                        <div className="mono-num mt-1 text-[12px] font-semibold text-ink">{metric.value}</div>
                      </div>
                    ))}
                  </div>

                  <div className="mt-3 flex items-center gap-2 text-[9px] text-muted">
                    <Cpu className="h-3 w-3" /> {story.engine_label}
                    <span className="mono-num ml-auto">{story.compute_ms.toFixed(2)} ms</span>
                  </div>

                  <div className="mt-auto flex items-center gap-2 pt-4">
                    <Link
                      to={story.href}
                      className="inline-flex h-8 flex-1 items-center justify-center gap-1.5 rounded-md bg-ink px-3 text-[11px] font-semibold text-canvas transition-opacity hover:opacity-90"
                    >
                      Run replay <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                    <button
                      type="button"
                      data-testid={"story-verify-" + story.id}
                      onClick={() => setActive(story)}
                      className="inline-flex h-8 items-center gap-1.5 rounded-md border border-hairline bg-panel px-2.5 text-[10px] font-medium text-muted transition-colors hover:text-ink"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" /> Verify source
                    </button>
                  </div>
                </article>
              );
            })}
      </div>

      {failed ? (
        <p className="mt-4 text-[10px] text-amber">
          Live showcase API unavailable. Cached story payloads remain bundled under data/showcase_cache/.
        </p>
      ) : null}

      <VerifySourceDrawer open={Boolean(active)} onClose={() => setActive(null)} story={active} title={active?.title} />
    </section>
  );
}
