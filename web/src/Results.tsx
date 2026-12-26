import { type KeyboardEvent, useRef, useState } from "react";
import { api, type Import } from "./api";
import { Issues, Merged, People } from "./Lists";
import { Review } from "./Review";

const TABS = ["review", "merged", "issues", "people"] as const;
type Tab = (typeof TABS)[number];
export const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

export function Results({ data, reload }: { data: Import; reload: () => Promise<void> }) {
  const c = data.counts!;
  const [tab, setTab] = useState<Tab>(c.reviews ? "review" : "people");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const tabs = useRef<HTMLDivElement>(null);
  const approved = data.status === "approved";
  const labels: Record<Tab, [string, number]> = {
    review: ["Unclear pairs", c.reviews],
    merged: ["Merged", c.merges],
    issues: ["Rows to fix", c.rows_with_issues],
    people: ["Final list", c.people],
  };

  async function approve() {
    setBusy(true);
    setError("");
    try {
      await api.approve(data.id);
      await reload();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }
  function move(e: KeyboardEvent) {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    const next = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length]!;
    setTab(next);
    tabs.current?.querySelector<HTMLElement>(`#tab-${next}`)?.focus();
  }

  return (
    <>
      <section className="summary">
        <div>
          <h1>
            {plural(c.rows, "row")}, {plural(c.people, "person", "people")}
          </h1>
          <p className="quiet">{data.filename}</p>
        </div>
        <div className="finish">
          {approved ? (
            <a className="button main" href={api.exportUrl(data.id)} download>
              Download the clean list
            </a>
          ) : (
            <button className="main" disabled={busy} onClick={approve}>
              Approve this list
            </button>
          )}
          <p className="quiet">
            {approved
              ? "Approved. Changes you make now are included in the next download."
              : c.reviews
                ? `${plural(c.reviews, "unclear pair")} will stay separate unless you answer.`
                : "Approve it to download the clean list."}
          </p>
        </div>
      </section>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      {data.report?.date_order && !data.report.date_order.certain && (
        <p className="note">
          The dates don't show whether the day or the month comes first. They were read as{" "}
          {data.report.date_order.day_first ? "day/month/year" : "month/day/year"}.
        </p>
      )}
      <div className="tabs" role="tablist" aria-label="Results" ref={tabs} onKeyDown={move}>
        {TABS.map((t) => (
          <button
            key={t}
            id={`tab-${t}`}
            role="tab"
            aria-selected={tab === t}
            aria-controls="panel"
            tabIndex={tab === t ? 0 : -1}
            onClick={() => setTab(t)}
          >
            {labels[t][0]} <span className="count">{labels[t][1].toLocaleString("en-IN")}</span>
          </button>
        ))}
      </div>
      <div id="panel" role="tabpanel" aria-labelledby={`tab-${tab}`}>
        {tab === "review" && <Review id={data.id} left={c.reviews} onChange={reload} />}
        {tab === "merged" && <Merged id={data.id} onChange={reload} />}
        {tab === "issues" && <Issues id={data.id} />}
        {tab === "people" && <People id={data.id} />}
      </div>
    </>
  );
}
