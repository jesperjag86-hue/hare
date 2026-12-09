import { useCallback, useEffect, useState } from "react";
import { ApiError, defaultApiOptions, type ApiOptions } from "../api";
import { editorName } from "../editor";
import { formatWhen } from "../format";
import { cardUrl, getInfo, getMail, getRun, listRuns, readAgain, runPath, storeRun, type Run } from "../runs";
import { BrandBar } from "./BrandBar";
import { AnswerDetails } from "./ResultCard";
import { CorrectionForm, CorrectionsList, ReplyEditor } from "./Review";

export interface RunPageProps {
  id: string; // the run id from the URL: /runs/<id>
  api?: ApiOptions;
  brand?: string;
  pollMs?: number; // how often a run still being answered is checked
}

export function RunStatusBadge({ run }: { run: Run }) {
  return <span className={`badge badge-run-${run.status.toLowerCase()}`}>{run.status_label}</span>;
}

/** One run: the customer's question one card on Horizon's board stands for. */
export function RunPage({ id, api: apiProp, brand = "Howden", pollMs = 3000 }: RunPageProps) {
  const [api] = useState<ApiOptions>(() => apiProp ?? defaultApiOptions());
  const [horizonUrl, setHorizonUrl] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [mail, setMail] = useState<string | null>(null);
  const [sameMail, setSameMail] = useState<Run[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const fail = useCallback((e: unknown) => {
    setError(e instanceof ApiError ? e.message : "Something went wrong.");
  }, []);

  useEffect(() => {
    let active = true;
    getRun(id, api).then((found) => active && setRun(found), (e) => active && fail(e));
    getInfo(api).then((info) => active && setHorizonUrl(info.horizon_url), () => undefined);
    return () => {
      active = false;
    };
  }, [api, id, fail]);

  // Waiting or being answered: check again until the answer is there.
  useEffect(() => {
    if (run?.status !== "RUNNING" && run?.status !== "STAGED") return;
    const timer = setTimeout(() => getRun(id, api).then(setRun, fail), pollMs);
    return () => clearTimeout(timer);
  }, [run, id, api, pollMs, fail]);

  // The customer's mail, as they wrote it (fetched once per run).
  const runId = run?.id;
  useEffect(() => {
    if (!runId) return;
    let active = true;
    getMail(runId, api).then((text) => active && setMail(text), () => undefined);
    return () => {
      active = false;
    };
  }, [runId, api]);

  // Every time this same mail text arrived: its other runs.
  const sha = run?.mail_sha256;
  useEffect(() => {
    if (!sha) return;
    let active = true;
    listRuns({ sha }, api).then(
      (runs) => active && setSameMail(runs.filter((r) => r.id !== id)),
      () => undefined, // only a convenience
    );
    return () => {
      active = false;
    };
  }, [sha, id, api]);

  async function act(action: (id: string, api: ApiOptions) => Promise<Run>) {
    if (!run) return;
    setBusy(true);
    setError(null);
    try {
      setRun(await action(run.id, api));
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  }

  const reading = run?.status === "RUNNING" || run?.status === "STAGED";
  // What the employee sees: the pipeline's answer, or with their corrections on top.
  const shown =
    run?.answer && run.corrected
      ? { ...run.answer, question: { ...run.answer.question, values: run.corrected.values } }
      : run?.answer;
  const reply = typeof shown?.question.values.reply === "string" ? shown.question.values.reply : "";
  const ready = run?.status === "READY" && !run.error;

  return (
    <>
      <BrandBar brand={brand} horizonUrl={horizonUrl} />
      <main className="page">
        <p className="small">
          <a href="/runs">← All questions</a>
        </p>

        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        {!run && !error && <p className="muted">Loading…</p>}

        {run && (
          <article className="card" aria-label={`Run ${run.title}`}>
            <header className="card-header">
              <h1 className="run-title">{run.title}</h1>
              <RunStatusBadge run={run} />
            </header>
            <p className="muted small">
              {run.task_short_id && (
                <>
                  {cardUrl(run, horizonUrl) ? (
                    <a href={cardUrl(run, horizonUrl)!}>Card #{run.task_short_id} ↗</a>
                  ) : (
                    <>Card #{run.task_short_id}</>
                  )}
                  {" · "}
                </>
              )}
              Run <code>{run.id}</code> · received {formatWhen(run.created_at)}
              {run.reads > 1 && <> · answered {run.reads} times</>}
            </p>
            {run.source && (
              <p className="small">
                ✉ Received by mail from {run.source.from ?? "an unknown sender"}
                {run.source.url && (
                  <>
                    {" · "}
                    <a href={run.source.url} target="_blank" rel="noreferrer">
                      open the mail
                    </a>
                  </>
                )}
              </p>
            )}
            {mail && (
              <details className="steps" open={reading || !ready}>
                <summary>The customer's mail</summary>
                <pre className="mail-text">{mail}</pre>
              </details>
            )}

            {reading && (
              <p className="muted">
                <span className="spinner" aria-hidden="true" />{" "}
                {run.status === "STAGED" ? "Waiting to be answered…" : "Answering from the customer's policy…"} This page
                updates by itself.
              </p>
            )}
            {!reading && run.error && (
              <p className="error-text" role="alert">
                Could not answer the question: {run.error}. Needs a manual check.
              </p>
            )}
            {!reading && !run.error && run.result && <p className="run-result">{run.card_line ?? run.result.summary}</p>}

            {!reading && shown && (
              <AnswerDetails
                result={shown}
                readValues={run.corrected?.read_values}
                problems={run.corrected ? run.corrected.problems : undefined}
                showReply={!ready}
              />
            )}

            {ready && shown && <ReplyEditor run={run} reply={reply} api={api} onSaved={setRun} />}

            <div className="run-actions">
              {run.status === "READY" && (
                <>
                  {run.error && (
                    <button type="button" className="primary" onClick={() => act((runId, options) => storeRun(runId, options, editorName()))} disabled={busy}>
                      Mark as handled
                    </button>
                  )}
                  <button type="button" className="secondary" onClick={() => act(readAgain)} disabled={busy}>
                    Answer again
                  </button>
                  {ready && shown && <CorrectionForm run={run} values={shown.question.values} api={api} onSaved={setRun} />}
                </>
              )}
              {run.status === "STORED" && (
                <p className="stored" role="status">
                  ✓ {run.error ? "Marked as handled" : "The reply is sent to the customer"}
                  {run.stored_by ? ` by ${run.stored_by}` : ""}, {formatWhen(run.stored_at)}. The card in Horizon is
                  completed.
                </p>
              )}
            </div>
          </article>
        )}

        {run && run.corrections && <CorrectionsList corrections={run.corrections} />}

        {run && run.history.length > 0 && (
          <section className="card same-mail" aria-label="Answers">
            <h2>Answers ({run.history.length})</h2>
            <table className="values reads">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Answered</th>
                  <th>Settings</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {[...run.history].reverse().map((read) => (
                  <tr key={read.number}>
                    <td>{read.number}</td>
                    <td>{read.finished_at ? formatWhen(read.finished_at) : "answering…"}</td>
                    <td>
                      <code>{read.settings_hash ?? "—"}</code>
                    </td>
                    <td className={read.error ? "error-text" : undefined}>{read.error ?? read.result?.summary ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted small">
              Mail fingerprint (SHA-256) <code>{run.mail_sha256.slice(0, 16)}…</code> · settings: a hash of
              hyperparams.py, the same settings give the same hash.
            </p>
          </section>
        )}

        {sameMail.length > 0 && (
          <section className="card same-mail" aria-label="The same mail in other runs">
            <h2>The same mail in other runs ({sameMail.length})</h2>
            <ul>
              {sameMail.map((other) => (
                <li key={other.id}>
                  <a href={runPath(other.id)}>{other.title}</a> · {formatWhen(other.created_at)}{" "}
                  <RunStatusBadge run={other} />
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </>
  );
}
