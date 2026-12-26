import { useCallback, useEffect, useRef, useState } from "react";
import { type Answer, api, type Pair } from "./api";
import { plural } from "./Results";
import { Reasons, Slips } from "./Slips";

const JOIN_MS = 260;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

export function Review({ id, left, onChange }: { id: string; left: number; onChange: () => Promise<void> }) {
  const [skipped, setSkipped] = useState<ReadonlySet<number>>(new Set());
  const [pair, setPair] = useState<Pair | null | undefined>();
  const [joining, setJoining] = useState(0); // the pair sliding together, never the one after it
  const [last, setLast] = useState<{ pair: Pair; answer: Answer } | null>(null);
  const [error, setError] = useState("");
  const busy = useRef(false);
  const title = useRef<HTMLHeadingElement>(null);

  const next = useCallback(
    async (skip: ReadonlySet<number>) => {
      const found = await api.reviews(id, Math.min(500, skip.size + 1));
      setPair(found.find((p) => !skip.has(p.id)) ?? null);
    },
    [id],
  );
  /** Runs one action at a time, so a double click can't answer the next pair. */
  const once = useCallback(async (work: () => Promise<void>) => {
    if (busy.current) return;
    busy.current = true;
    setError("");
    try {
      await work();
    } catch (e) {
      setError((e as Error).message);
    }
    setJoining(0);
    busy.current = false;
  }, []);

  useEffect(() => {
    next(new Set()).catch((e: Error) => setError(e.message));
  }, [next]);

  const answer = useCallback(
    (a: Answer) =>
      once(async () => {
        if (!pair) return;
        await api.answer(id, pair.id, a);
        if (a === "same" && !calm()) {
          setJoining(pair.id);
          await new Promise((r) => setTimeout(r, JOIN_MS));
        }
        setLast({ pair, answer: a });
        await Promise.all([next(skipped), onChange()]);
        title.current?.focus();
      }),
    [id, next, once, onChange, pair, skipped],
  );
  const skip = useCallback(
    () =>
      once(async () => {
        if (!pair) return;
        const more = new Set(skipped).add(pair.id);
        await next(more);
        setSkipped(more);
        title.current?.focus();
      }),
    [next, once, pair, skipped],
  );
  const takeBack = () =>
    once(async () => {
      if (!last) return;
      await api.takeBack(id, last.pair.id);
      setPair(last.pair);
      setLast(null);
      await onChange();
      title.current?.focus();
    });

  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
      if ((e.target as HTMLElement).closest("input, select, textarea, [role=tablist]")) return;
      const key = e.key.toLowerCase();
      if (key === "s") answer("same");
      else if (key === "d") answer("different");
      else if (key === "k") skip();
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, [answer, skip]);

  const waiting = [...skipped].length;
  return (
    <section className="review">
      <div className="notice" role="status">
        {last && (
          <>
            Rows {last.pair.first.row} and {last.pair.second.row}{" "}
            {last.answer === "same" ? "merged." : "kept as different people."}{" "}
            <button className="plain" onClick={takeBack}>
              Take back
            </button>
          </>
        )}
      </div>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      {pair ? (
        <>
          <div className="question">
            <h2 ref={title} tabIndex={-1}>
              Are these the same person?
            </h2>
            <span className="quiet">{plural(left, "pair")} left</span>
          </div>
          <Slips key={pair.id} pair={pair} joining={joining === pair.id} />
          <Reasons reasons={pair.reasons} />
          <div className="actions">
            <button className="main" onClick={() => answer("same")}>
              Same person <kbd>S</kbd>
            </button>
            <button onClick={() => answer("different")}>
              Different people <kbd>D</kbd>
            </button>
            <button className="plain" onClick={skip}>
              Skip <kbd>K</kbd>
            </button>
          </div>
        </>
      ) : pair === null ? (
        <div className="empty">
          <h2 ref={title} tabIndex={-1}>
            {waiting && left ? `You skipped ${plural(left, "pair")}` : "Every pair is answered"}
          </h2>
          {waiting && left ? (
            <>
              <p>Skipped pairs stay separate unless you merge them.</p>
              <button
                onClick={() =>
                  once(async () => {
                    setSkipped(new Set());
                    await next(new Set());
                  })
                }
              >
                Go through them again
              </button>
            </>
          ) : (
            <p>Look over the final list, then approve it.</p>
          )}
        </div>
      ) : (
        !error && <p role="status">Loading pairs…</p>
      )}
    </section>
  );
}
