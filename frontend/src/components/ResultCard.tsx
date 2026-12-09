import { useEffect, useState } from "react";
import type { QuestionResponse, StepReport, Value } from "../api";
import { formatSeconds, formatValue, label } from "../format";

export type ItemState = "waiting" | "running" | "done" | "error";

export interface QueueItem {
  id: string;
  file: File;
  state: ItemState;
  startedAt?: number;
  finishedAt?: number;
  result?: QuestionResponse;
  error?: string;
}

/** The rows of the answer table, in this order; the reply and the lists have their own blocks. */
const ROWS = ["customer", "email", "policy_number", "product", "question", "covered", "clauses", "deductible", "currency"];
const COVERED: Record<string, string> = { yes: "Covered", partly: "Partly covered", no: "Not covered", unclear: "Unclear" };

function useElapsed(item: QueueItem): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (item.state !== "running") return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [item.state]);
  if (!item.startedAt) return null;
  return ((item.finishedAt ?? now) - item.startedAt) / 1000;
}

export function StatusBadge({ text }: { text: string }) {
  return <span className={`badge badge-${text}`}>{text}</span>;
}

/** The verdict: green covered, amber partly, red not covered, grey unclear. */
export function CoveredBadge({ covered }: { covered: Value | undefined }) {
  const key = typeof covered === "string" && covered in COVERED ? covered : "unclear";
  return <span className={`badge covered-${key}`}>{COVERED[key]}</span>;
}

/** Green: the answer only cites the customer's own clauses (the check step); red: something to check. */
export function CompleteLamp({ complete }: { complete: Value | undefined }) {
  if (complete !== true && complete !== false) return null;
  const text = complete ? "The answer rests on the customer's own policy" : "Check the answer before sending";
  return (
    <p className={`lamp-row ${complete ? "lamp-ok" : "lamp-bad"}`} role="status" aria-label={text}>
      <span className={`lamp ${complete ? "lamp-on-green" : "lamp-on-red"}`} aria-hidden="true" />
      {text}
    </p>
  );
}

/** A small lamp for lists (the runs page). */
export function SmallLamp({ complete }: { complete: Value | undefined }) {
  if (complete !== true && complete !== false) return <span className="muted">—</span>;
  return (
    <span
      className={`lamp lamp-small ${complete ? "lamp-on-green" : "lamp-on-red"}`}
      role="img"
      aria-label={complete ? "Clear" : "Check"}
      title={complete ? "The answer rests on the customer's own policy" : "Check the answer before sending"}
    />
  );
}

export function StepsTable({ steps }: { steps: Record<string, StepReport> }) {
  const names = Object.keys(steps);
  return (
    <details className="steps">
      <summary>Steps ({names.length})</summary>
      <table>
        <thead>
          <tr>
            <th>Step</th>
            <th>Status</th>
            <th>Cache</th>
            <th>Time</th>
            <th>Tokens in / out</th>
            <th>Error</th>
          </tr>
        </thead>
        <tbody>
          {names.map((name) => {
            const step = steps[name];
            return (
              <tr key={name}>
                <td>{label(name)}</td>
                <td>
                  <StatusBadge text={step.status} />
                </td>
                <td>{step.cache ?? "—"}</td>
                <td>{formatSeconds(step.seconds)}</td>
                <td>
                  {step.input_tokens ?? 0} / {step.output_tokens ?? 0}
                </td>
                <td className="error-text">{step.error ?? ""}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </details>
  );
}

/** What the pipeline answered: the verdict, the clauses, the issues, the steps; the draft
 * reply unless the page shows it in an editor. Shared by the upload page and the run page. */
export function AnswerDetails({
  result,
  readValues,
  problems,
  showReply = true,
}: {
  result: QuestionResponse;
  readValues?: Record<string, Value> | null; // corrected fields -> what the pipeline wrote
  problems?: string[]; // instead of the read's problems (corrected values are checked again)
  showReply?: boolean;
}) {
  const values = result.question.values;
  const shownProblems = problems ?? result.problems;
  const issues = Array.isArray(values.issues) ? values.issues : [];
  const policyClauses = Array.isArray(values.policy_clauses) ? values.policy_clauses : [];
  return (
    <>
      <p className="verdict">
        <CoveredBadge covered={values.covered} />
      </p>
      <CompleteLamp complete={values.complete} />
      <table className="values">
        <tbody>
          {ROWS.filter((key) => key in values).map((key) => (
            <tr key={key} className={readValues && key in readValues ? "corrected" : undefined}>
              <th scope="row">{label(key)}</th>
              <td>
                {key === "covered" ? COVERED[String(values[key])] ?? formatValue(values[key]) : formatValue(values[key])}
                {readValues && key in readValues && (
                  <span className="corrected-note"> corrected · was: {formatValue(readValues[key])}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {issues.length > 0 && (
        <section aria-label="Issues">
          <h3 className="small">To check before sending</h3>
          <ul className="problems" aria-label="Issues">
            {issues.map((issue, i) => (
              <li key={i}>{formatValue(issue)}</li>
            ))}
          </ul>
        </section>
      )}

      {shownProblems.length > 0 && (
        <ul className="problems" aria-label="Problems">
          {shownProblems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}

      {showReply && typeof values.reply === "string" && (
        <section aria-label="Draft reply">
          <h3 className="small">Draft reply</h3>
          <pre className="reply-text">{values.reply}</pre>
        </section>
      )}

      {policyClauses.length > 0 && (
        <details className="steps">
          <summary>The policy's clauses ({policyClauses.length})</summary>
          <ul className="value-list">
            {policyClauses.map((clause, i) => (
              <li key={i}>{formatValue(clause)}</li>
            ))}
          </ul>
        </details>
      )}

      <StepsTable steps={result.steps} />
    </>
  );
}

/** One uploaded question: waiting, running (with elapsed time), its answer, or its error. */
export function ResultCard({ item }: { item: QueueItem }) {
  const elapsed = useElapsed(item);
  const result = item.result;

  return (
    <article className="card" aria-label={`Result for ${item.file.name}`}>
      <header className="card-header">
        <h2>{item.file.name}</h2>
        {item.state === "waiting" && <span className="muted">Waiting…</span>}
        {item.state === "running" && (
          <span className="muted">
            <span className="spinner" aria-hidden="true" /> Answering… {elapsed !== null ? formatSeconds(elapsed) : ""}
          </span>
        )}
        {item.state === "done" && result && <StatusBadge text={result.status} />}
        {item.state === "error" && <StatusBadge text="error" />}
      </header>

      {item.state === "error" && <p className="error-text" role="alert">{item.error}</p>}

      {result && (
        <>
          <AnswerDetails result={result} />
          {elapsed !== null && <p className="muted small">Done in {formatSeconds(elapsed)}</p>}
        </>
      )}
    </article>
  );
}
