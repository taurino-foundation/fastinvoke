import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { cases, connect, run } from "./lab.js";
const json = (v) => JSON.stringify(v, null, 2);
const groups = [...new Set(cases.map((s) => s.group))];
function App() {
  const [link, setLink] = useState(null),
    [status, setStatus] = useState("Verbinde …"),
    [spec, select] = useState(cases[0]);
  const [results, setResults] = useState({}),
    [busy, setBusy] = useState(null),
    [file, setFile] = useState(null),
    [args, edit] = useState(json(spec.args));
  const [tab, setTab] = useState("Antwort"),
    [log, record] = useState([]),
    [filter, setFilter] = useState("");
  useEffect(() => {
    const ws = connect((l, s) => {
      setLink(l);
      setStatus(s);
    });
    return () => ws?.close();
  }, []);
  const host = link?.host,
    result = results[spec.id],
    rows = result?.rows || [],
    done = Object.values(results),
    passed = done.filter((r) => r.pass).length;
  const choose = (s) => {
    select(s);
    edit(json(s.args));
    setFile(null);
    setTab("Antwort");
  };
  async function start(all) {
    if (!link || busy) return;
    if (all) {
      setResults({});
      setFile(null);
      record([]);
      setFilter("");
    }
    for (const s of all ? cases : [spec]) {
      if (all) choose(s);
      setBusy(s);
      setTab("Antwort");
      let r;
      try {
        r = await run(link, s, all ? s.args : JSON.parse(args), all ? null : file);
      } catch (e) {
        r = { pass: false, problem: e.message };
      }
      setResults((prev) => ({ ...prev, [s.id]: r }));
      record((prev) => [{ s, r, at: new Date().toLocaleTimeString("de-DE") }, ...prev].slice(0, 60));
      if (link.ws.readyState !== 1) break;
    }
    setBusy(null);
  }
  const visible = cases.filter((s) => (s.title + " " + s.method).toLowerCase().includes(filter.toLowerCase()));
  return (
    <>
      <header>
        <div className="brand">
          <svg width="31" height="31" viewBox="0 0 32 32" aria-hidden="true">
            <path fill="#adf49a" d="M16 0 Q17 14 32 16 Q18 18 16 32 Q14 18 0 16 Q14 14 16 0" />
            <circle cx="25" cy="6" r="2" fill="white" />
          </svg>
          FastInvoke
        </div>
        <span className="sub">WebSocket · Prüfstand</span>
        <button className="state" onClick={() => location.reload()} title="Verbindung neu aufbauen">
          <i className={link ? "online" : ""} />
          {status}
        </button>
      </header>
      <div className="layout">
        <aside>
          <div className="sticky">
            <div className="row">
              <b>Testfälle</b>
              <span>{cases.length}</span>
            </div>
            <input
              type="search"
              value={filter}
              placeholder="Test oder Methode suchen"
              aria-label="Suchen"
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <nav>
            {groups.map((g) => {
              const list = visible.filter((s) => s.group === g);
              return list.length ? (
                <section key={g}>
                  <h3>{g}</h3>
                  {list.map((s) => {
                    const p = results[s.id]?.pass;
                    return (
                      <button key={s.id} data-pass={p} aria-current={spec === s} onClick={() => choose(s)}>
                        <span className="mark">{busy === s ? "…" : p === undefined ? "○" : p ? "✓" : "×"}</span>
                        {s.title}
                      </button>
                    );
                  })}
                </section>
              ) : null;
            })}
            {!visible.length && "Keine Treffer"}
          </nav>
        </aside>
        <main>
          <div className="row summary">
            <div>
              <output data-finished={!busy && done.length === cases.length}>
                {passed} / {cases.length} bestanden
              </output>
              {done.length > passed && <strong className="red"> · {done.length - passed} fehlgeschlagen</strong>}
              <div className="meter">
                {cases.map((s) => (
                  <i key={s.id} className={results[s.id]?.pass ? "ok" : results[s.id] ? "fail" : ""} />
                ))}
              </div>
            </div>
            <button className="primary" disabled={!link || !!busy} onClick={() => start(true)}>
              {busy ? "Prüfung läuft …" : "Alle testen"}
            </button>
          </div>
          {!link && (
            <div className="notice">
              Starte <code>uv run --with websockets==15.0.1 python examples/websocket/server.py</code> im
              Projektordner. Verwende den neu geöffneten Tab mit Sitzungsschlüssel.
            </div>
          )}
          <div className="meta">
            {host
              ? `Python ${host.python}   /   Pydantic ${host.pydantic}   /   PID ${host.pid}   /   ${link.ws.url}`
              : "Lokale Datei · kein HTTP-Server"}
          </div>
          <article>
            <div className="row">
              <h1>{spec.title}</h1>
              <code>{spec.method}()</code>
            </div>
            <p>{spec.hint}</p>
            <div className="panes">
              <div className="pane">
                <div className="row bar">
                  <label htmlFor="args">Argumente · JSON</label>
                  <button onClick={() => choose(spec)}>Zurücksetzen</button>
                </div>
                <textarea
                  id="args"
                  spellCheck="false"
                  value={args}
                  onChange={(e) => edit(e.target.value)}
                  disabled={!!busy}
                />
                {spec.upload && (
                  <input
                    type="file"
                    disabled={!!busy}
                    aria-label="Datei auswählen"
                    onChange={(e) => setFile(e.target.files[0])}
                  />
                )}
                <div className="actions">
                  <button className="run" disabled={!link || !!busy} onClick={() => start(false)}>
                    ▶ Ausführen
                  </button>
                  <small>{typeof spec.check === "string" ? `Erwartet: ${spec.check}` : "Erwartet: Erfolg"}</small>
                </div>
              </div>
              <div className="pane">
                <div className="tabs">
                  {["Antwort", "Request", "Schema"].map((t) => (
                    <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
                      {t}
                    </button>
                  ))}
                </div>
                <pre aria-live="polite">
                  {tab === "Schema"
                    ? json(host?.schema[spec.method] ?? "Kein Schema vorhanden")
                    : busy === spec
                      ? "Warte auf Python …"
                      : (result?.problem ??
                        (rows.length
                          ? rows.map((r) => json(tab === "Antwort" ? r.data : r.request)).join("\n\n")
                          : "Noch kein Aufruf.\nStarte einen Test oder die ganze Serie."))}
                </pre>
                <div className="footer">
                  {result ? (
                    <>
                      <b className={result.pass ? "green" : "red"}>{result.pass ? "✓ Bestanden" : "× Abweichung"}</b>{" "}
                      {rows.map((r) => `${r.ms.toFixed(1)} ms · ${r.wire}`).join(" / ")}
                    </>
                  ) : (
                    "Keine Messung"
                  )}
                </div>
              </div>
            </div>
            {rows.map((row) => (
              <div key={row.request.result_id} className="trace">
                #{row.request.result_id}　{row.trace.join(" → ")}
              </div>
            ))}
            {spec.race && result?.order && <p>Reihenfolge: {result.order.join(" → ")}</p>}
          </article>
          <div className="row journal">
            <h2>Protokoll</h2>
            <button
              disabled={!!busy}
              onClick={() => {
                record([]);
                setResults({});
              }}
            >
              Leeren
            </button>
          </div>
          {!log.length && <p>Hier erscheinen die Ergebnisse der aktuellen Sitzung.</p>}
          {log.map(({ s, r, at }, i) => (
            <button className="entry" key={i} onClick={() => choose(s)}>
              <time>{at}</time>
              <b className={r.pass ? "green" : "red"}>{r.pass ? "✓" : "×"}</b>
              <span>{s.title}</span>
              <code>{r.rows?.[0]?.error?.code || r.rows?.[0]?.wire || "Eingabe"}</code>
            </button>
          ))}
        </main>
      </div>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);