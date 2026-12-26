import { type ReactNode, useCallback, useEffect, useState } from "react";
import { api, FIELD_LABELS, FIELDS, type Merge, type Person, type SourceRow } from "./api";
import { Reasons, Slips } from "./Slips";

const PAGE = 50;

function usePages<T>(fetchPage: (limit: number, offset: number) => Promise<T[]>) {
  const [items, setItems] = useState<T[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(
    async (offset: number) => {
      try {
        const got = await fetchPage(PAGE + 1, offset); // one extra row says whether there is another page
        setMore(got.length > PAGE);
        setItems((old) => [...(offset ? (old ?? []) : []), ...got.slice(0, PAGE)]);
        setError("");
      } catch (e) {
        setError((e as Error).message);
      }
    },
    [fetchPage],
  );
  useEffect(() => void load(0), [load]);
  return { items, setItems, more, error, setError, loadMore: () => load(items?.length ?? 0) };
}

function Page<T>({ list, empty, children }: { list: ReturnType<typeof usePages<T>>; empty: string; children: ReactNode }) {
  return (
    <>
      {list.error && (
        <p className="problem" role="alert">
          {list.error}
        </p>
      )}
      {!list.items ? !list.error && <p role="status">Loading…</p> : list.items.length ? children : <p className="empty">{empty}</p>}
      {list.more && <button onClick={list.loadMore}>Show more</button>}
    </>
  );
}

export function Merged({ id, onChange }: { id: string; onChange: () => Promise<void> }) {
  const list = usePages<Merge>(useCallback((l, o) => api.merges(id, l, o), [id]));
  const [busy, setBusy] = useState(0);
  async function undo(m: Merge) {
    setBusy(m.id);
    try {
      await api.undo(id, m.id);
      list.setItems((old) => old && old.map((x) => (x.id === m.id ? { ...x, undone: true } : x)));
      list.setError("");
      await onChange();
    } catch (e) {
      list.setError((e as Error).message);
    }
    setBusy(0);
  }
  return (
    <section>
      <p className="lead">The least certain merges come first, so check the top of the list.</p>
      <Page list={list} empty="No rows were merged.">
        <ul className="merges">
          {list.items?.map((m) => (
            <li key={m.id} className={m.undone ? "undone" : ""}>
              <details>
                <summary>
                  <b>{m.first.name || "No name"}</b> and <b>{m.second.name || "No name"}</b>
                  <span className="quiet">
                    rows {m.first.row} and {m.second.row}
                    {m.source === "person" && ", merged by you"}
                  </span>
                </summary>
                <Slips pair={m} />
                <Reasons reasons={m.reasons} />
              </details>
              {m.undone ? (
                <span className="quiet">Undone</span>
              ) : (
                <button
                  disabled={busy === m.id}
                  onClick={() => undo(m)}
                  aria-label={`Undo merge of rows ${m.first.row} and ${m.second.row}`}
                >
                  Undo
                </button>
              )}
            </li>
          ))}
        </ul>
      </Page>
    </section>
  );
}

export function Issues({ id }: { id: string }) {
  const list = usePages<SourceRow>(useCallback((l, o) => api.issues(id, l, o), [id]));
  return (
    <section>
      <p className="lead">These cells couldn't be cleaned. Fix them in your own file; the row numbers are the ones Excel shows.</p>
      <Page list={list} empty="Every cell could be read.">
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Row</th>
                <th scope="col">Name</th>
                <th scope="col">What is wrong</th>
              </tr>
            </thead>
            <tbody>
              {list.items?.map((r) => (
                <tr key={r.row}>
                  <td>{r.row}</td>
                  <td>{r.clean.name || <span className="blank">Blank</span>}</td>
                  <td>
                    {r.issues.map((i) => (
                      <div key={i.field} className="issue">
                        <b>{FIELD_LABELS[i.field]}:</b> {i.message}
                      </div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Page>
    </section>
  );
}

export function People({ id }: { id: string }) {
  const list = usePages<Person>(useCallback((l, o) => api.people(id, l, o), [id]));
  const fields = FIELDS.filter((f) => list.items?.[0] && f in list.items[0]);
  return (
    <section>
      <p className="lead">This is what you'll download. Pink rows were joined from more than one row.</p>
      <Page list={list} empty="There are no people in this list.">
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {fields.map((f) => (
                  <th key={f} scope="col">
                    {FIELD_LABELS[f]}
                  </th>
                ))}
                <th scope="col">From rows</th>
              </tr>
            </thead>
            <tbody>
              {list.items?.map((p) => (
                <tr key={p.source_rows[0]} className={p.source_rows.length > 1 ? "joined" : ""}>
                  {fields.map((f) => (
                    <td key={f}>{p[f] || <span className="blank">Blank</span>}</td>
                  ))}
                  <td>{p.source_rows.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Page>
    </section>
  );
}
