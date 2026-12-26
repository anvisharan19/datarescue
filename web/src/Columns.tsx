import { useState } from "react";
import { api, FIELD_LABELS, FIELDS, type Field, type Import, type Mapping } from "./api";

export function Columns({ data, onStarted }: { data: Import; onStarted: () => Promise<void> }) {
  const [mapping, setMapping] = useState<Mapping>(
    () =>
      data.mapping ??
      (Object.fromEntries(Object.entries(data.suggested).map(([f, s]) => [f, s.column])) as Mapping),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(data.error ?? "");
  const fieldOf = (column: string) => FIELDS.find((f) => mapping[f] === column);
  const named = mapping.name || mapping.first_name;

  function set(column: string, field: Field | "") {
    const next = Object.fromEntries(Object.entries(mapping).filter(([, c]) => c !== column)) as Mapping;
    if (field) next[field] = column; // a field moves here if another column had it
    setMapping(next);
  }
  async function start() {
    setBusy(true);
    setError("");
    try {
      await api.start(data.id, mapping);
      await onStarted();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <section>
      <h1>Check what each column holds</h1>
      <p className="lead">These are guesses from the titles and values in {data.filename}. Change any that are wrong.</p>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      <div className="scroll">
        <table className="columns">
          <thead>
            <tr>
              <th scope="col">Column in your file</th>
              <th scope="col">First values</th>
              <th scope="col">Holds</th>
            </tr>
          </thead>
          <tbody>
            {data.headers.map((column, n) => {
              const field = fieldOf(column);
              const guess = field && data.suggested[field];
              const unsure = guess?.column === column && guess.confidence < 0.8;
              return (
                <tr key={column}>
                  <th scope="row">{column}</th>
                  <td className="quiet">
                    {data.preview.map((r) => r[n]).filter(Boolean).slice(0, 2).join(", ") || "Blank"}
                  </td>
                  <td>
                    <select
                      aria-label={`What ${column} holds`}
                      value={field ?? ""}
                      onChange={(e) => set(column, e.target.value as Field | "")}
                    >
                      <option value="">Leave out</option>
                      {FIELDS.map((f) => (
                        <option key={f} value={f}>
                          {FIELD_LABELS[f]}
                        </option>
                      ))}
                    </select>
                    {unsure && <span className="unsure">Not sure, please check</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="actions">
        <button className="main" disabled={busy || !named} onClick={start}>
          {busy ? "Starting…" : "Clean this list"}
        </button>
        {!named && <span>Choose which column holds the name first.</span>}
      </div>
    </section>
  );
}
