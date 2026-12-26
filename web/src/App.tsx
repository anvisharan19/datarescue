import { useCallback, useEffect, useState } from "react";
import { api, type Import } from "./api";
import { Columns } from "./Columns";
import { Results } from "./Results";
import { Start } from "./Start";

const idFromAddress = () => /^#\/import\/([0-9a-f-]{36})$/.exec(location.hash)?.[1] ?? null;

export function App() {
  const [id, setId] = useState(idFromAddress);
  useEffect(() => {
    const follow = () => setId(idFromAddress());
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          <img src="/icon.svg" alt="" width="28" height="28" />
          DataRescue
        </a>
        {id && <a href="#/">Clean another file</a>}
      </header>
      <main>
        {id ? <Open key={id} id={id} /> : <Start onUploaded={(made) => (location.hash = `/import/${made}`)} />}
      </main>
    </>
  );
}

function Open({ id }: { id: string }) {
  const [data, setData] = useState<Import | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    try {
      setData(await api.get(id));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => void reload(), [reload]);
  const working = data?.status === "queued" || data?.status === "processing";
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(reload, 1000);
    return () => clearInterval(timer);
  }, [working, reload]);

  const problem = error && (
    <p className="problem" role="alert">
      {error} <button onClick={reload}>Try again</button>
    </p>
  );
  if (!data) return problem || <p role="status">Opening your file…</p>;
  return (
    <>
      {problem}
      {working ? (
        <section role="status" className="working">
          <h1>Reading {data.filename}</h1>
          <p>Cleaning each row and comparing people. You can close this page and come back to it.</p>
          <div className="bar" />
        </section>
      ) : data.status === "uploaded" || data.status === "failed" ? (
        <Columns data={data} onStarted={reload} />
      ) : (
        <Results data={data} reload={reload} />
      )}
    </>
  );
}
