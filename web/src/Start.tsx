import { type DragEvent, useRef, useState } from "react";
import { api } from "./api";

export function Start({ onUploaded }: { onUploaded: (id: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [error, setError] = useState("");

  async function send(getFile: () => Promise<File>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      onUploaded((await api.upload(await getFile())).id);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  const choose = (file?: File | null) => file && send(async () => file);
  const sample = () =>
    send(async () => new File([await (await fetch("/sample.csv")).blob()], "sample.csv", { type: "text/csv" }));

  function drop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    choose(e.dataTransfer.files[0]);
  }

  return (
    <div className="start">
      <div>
        <h1>One row for each person, and nothing lost</h1>
        <p className="lead">
          DataRescue tidies a messy contact list and joins rows that are the same person. It asks you when it isn't sure,
          and you can undo any merge.
        </p>
        <div
          className={over ? "drop over" : "drop"}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={drop}
        >
          <p>Drop a CSV or Excel file here</p>
          <button className="main" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? "Opening…" : "Choose a file"}
          </button>
          <button className="plain" disabled={busy} onClick={sample}>
            Try the sample list
          </button>
          <input
            ref={input}
            type="file"
            accept=".csv,.xlsx"
            aria-label="Contact list file"
            hidden
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </div>
        {error && (
          <p className="problem" role="alert">
            {error}
          </p>
        )}
      </div>
      <div className="stack" aria-hidden="true">
        <div className="slip pink">
          <b>A. Menon</b>
          <span>098765 43210</span>
          <span>No. 12, MG Rd</span>
        </div>
        <div className="slip">
          <b>Ananya Menon</b>
          <span>98765 43210</span>
          <span>12 MG Road</span>
        </div>
      </div>
    </div>
  );
}
