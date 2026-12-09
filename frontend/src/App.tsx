import { useCallback, useEffect, useState, type FormEvent } from "react";
import { answerQuestion, ApiError, defaultApiOptions, isHealthy, type ApiOptions } from "./api";
import { DropZone } from "./components/DropZone";
import { ResultCard, type QueueItem } from "./components/ResultCard";

export interface AppProps {
  api?: ApiOptions;
  brand?: string; // shown in the header bar
  maxUploadMb?: number; // the API refuses bodies above 1 MB
}

type Health = "checking" | "ok" | "down";

/** A question mail as the mail handler writes it: headers, a blank line, the customer's words. */
export function questionMail(from: string, subject: string, body: string): string {
  return `From: ${from.trim()}\nTo: questions@company.test\nSubject: ${subject.trim()}\n\n${body.trim()}\n`;
}

/** Try questions by hand: drop question mails (.txt) or write one, and see the answer. Nothing is stored. */
export function App({ api: apiProp, brand = "Howden", maxUploadMb = 1 }: AppProps) {
  const [api] = useState<ApiOptions>(() => apiProp ?? defaultApiOptions()); // created once
  const [items, setItems] = useState<QueueItem[]>([]);
  const [rejected, setRejected] = useState<string[]>([]);
  const [health, setHealth] = useState<Health>("checking");
  const [from, setFrom] = useState("Mette Larsen <mette.larsen@kunde.test>");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");

  useEffect(() => {
    let active = true;
    isHealthy(api).then((ok) => active && setHealth(ok ? "ok" : "down"));
    return () => {
      active = false;
    };
  }, [api]);

  const update = useCallback((id: string, patch: Partial<QueueItem>) => {
    setItems((current) => current.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  }, []);

  // One request at a time: the LLM rate limits are shared anyway.
  const running = items.some((item) => item.state === "running");
  const next = items.find((item) => item.state === "waiting");
  useEffect(() => {
    if (running || !next) return;
    update(next.id, { state: "running", startedAt: Date.now() });
    answerQuestion(next.file, api)
      .then((result) => update(next.id, { state: "done", result, finishedAt: Date.now() }))
      .catch((error: unknown) =>
        update(next.id, {
          state: "error",
          finishedAt: Date.now(),
          error: error instanceof ApiError ? error.message : "Something went wrong.",
        }),
      );
  }, [running, next, api, update]);

  function addFiles(files: File[]) {
    setRejected([]);
    const added = files.map((file) => ({ id: crypto.randomUUID(), file, state: "waiting" as const }));
    setItems((current) => [...added, ...current]);
  }

  function ask(event: FormEvent) {
    event.preventDefault();
    if (!body.trim()) return;
    const name = `${(subject.trim() || "question").slice(0, 60)}.txt`;
    addFiles([new File([questionMail(from, subject, body)], name, { type: "text/plain" })]);
    setBody("");
  }

  return (
    <>
      <header className="brand-bar">
        <div className="brand-inner">
          <span className="brand-name">{brand}</span>
          <span className="brand-divider" aria-hidden="true" />
          <h1 className="brand-app">Coverage questions</h1>
          <span className={`health health-${health}`}>
            {health === "checking" ? "Checking server…" : health === "ok" ? "Server ready" : "Server unreachable"}
          </span>
        </div>
      </header>

      <main className="page">
        <p className="intro">
          Try a customer's coverage question: HARE finds the customer's policy by the sender's address, says whether it is
          covered, cites the clauses and drafts a reply. Nothing is stored or sent. <a href="/runs">Questions from the mailbox →</a>
        </p>

        <form className="card letter" aria-label="Write a question" onSubmit={ask}>
          <h2>Write a question</h2>
          <div className="correction-grid">
            <label className="wide">
              <span>From</span>
              <input aria-label="From" value={from} onChange={(e) => setFrom(e.target.value)} />
            </label>
            <label className="wide">
              <span>Subject</span>
              <input aria-label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
            </label>
          </div>
          <label className="letter-field">
            <span>The customer's question</span>
            <textarea aria-label="The customer's question" rows={5} value={body} onChange={(e) => setBody(e.target.value)} />
          </label>
          <div className="run-actions">
            <button type="submit" className="primary" disabled={!body.trim()}>
              Answer
            </button>
          </div>
        </form>

        <DropZone maxBytes={maxUploadMb * 1024 * 1024} onFiles={addFiles} onRejected={setRejected} />

        {rejected.length > 0 && (
          <ul className="rejected" role="alert" aria-label="Rejected files">
            {rejected.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        )}

        <section className="results" aria-label="Results">
          {items.map((item) => (
            <ResultCard key={item.id} item={item} />
          ))}
        </section>
      </main>
    </>
  );
}
