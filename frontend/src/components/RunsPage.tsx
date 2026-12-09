import { useEffect, useState } from "react";
import { ApiError, defaultApiOptions, type ApiOptions } from "../api";
import { formatValue, formatWhen, label } from "../format";
import { cardUrl, getAccuracy, getInfo, listRuns, runPath, type Accuracy, type Run } from "../runs";
import { BrandBar } from "./BrandBar";
import { CoveredBadge, SmallLamp } from "./ResultCard";
import { RunStatusBadge } from "./RunPage";

/** The latest runs (/runs): every question HARE got from Horizon's mailbox. */
export function RunsPage({ api: apiProp, brand = "Howden" }: { api?: ApiOptions; brand?: string }) {
  const [api] = useState<ApiOptions>(() => apiProp ?? defaultApiOptions());
  const [horizonUrl, setHorizonUrl] = useState<string | null>(null);
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [accuracy, setAccuracy] = useState<Accuracy | null>(null);

  useEffect(() => {
    let active = true;
    listRuns({}, api).then(
      (found) => active && setRuns(found),
      (e: unknown) => active && setError(e instanceof ApiError ? e.message : "Something went wrong."),
    );
    getInfo(api).then((info) => active && setHorizonUrl(info.horizon_url), () => undefined);
    getAccuracy(api).then((found) => active && setAccuracy(found), () => undefined);
    return () => {
      active = false;
    };
  }, [api]);

  return (
    <>
      <BrandBar brand={brand} horizonUrl={horizonUrl} />
      <main className="page">
        <div className="page-header">
          <h1>Questions</h1>
          <span className="page-links">
            <a href="/">Try a question by hand →</a>
          </span>
        </div>
        {error && (
          <p className="error-text" role="alert">
            {error}
          </p>
        )}
        {!runs && !error && <p className="muted">Loading…</p>}
        {runs && runs.length === 0 && (
          <p className="muted">No questions yet. Inside Horizon, customers' questions arrive through the mailbox.</p>
        )}
        {runs && runs.length > 0 && (
          <table className="values runs" aria-label="Runs">
            <thead>
              <tr>
                <th>Card</th>
                <th>Question</th>
                <th>Status</th>
                <th>Clear</th>
                <th>Customer</th>
                <th>Covered</th>
                <th>Received</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const values = run.result?.values ?? {};
                const card = cardUrl(run, horizonUrl);
                return (
                  <tr key={run.id}>
                    <td>{run.task_short_id ? card ? <a href={card}>#{run.task_short_id}</a> : `#${run.task_short_id}` : "—"}</td>
                    <td>
                      <a href={runPath(run.id)}>{run.title}</a>
                    </td>
                    <td>
                      <RunStatusBadge run={run} />
                    </td>
                    <td>
                      <SmallLamp complete={values.complete} />
                    </td>
                    <td>{formatValue(values.customer ?? values.sender ?? null)}</td>
                    <td>{values.covered ? <CoveredBadge covered={values.covered} /> : "—"}</td>
                    <td>{formatWhen(run.created_at)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {accuracy && accuracy.stored_runs > 0 && (
          <section className="card same-mail" aria-label="Accuracy">
            <h2>Accuracy: what employees changed before sending</h2>
            <p className="muted small">
              Of {accuracy.stored_runs} sent {accuracy.stored_runs === 1 ? "reply" : "replies"}, {accuracy.corrected_runs}{" "}
              needed a change first.
            </p>
            {accuracy.fields.length > 0 && (
              <table className="values" aria-label="Accuracy per field">
                <thead>
                  <tr>
                    <th>Value</th>
                    <th className="num">Changed</th>
                    <th className="num">Right as written</th>
                  </tr>
                </thead>
                <tbody>
                  {accuracy.fields.map((f) => (
                    <tr key={f.field}>
                      <td>{label(f.field)}</td>
                      <td className="num">{f.corrected_runs}</td>
                      <td className="num">{f.right_pct === null ? "—" : `${f.right_pct} %`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        )}
      </main>
    </>
  );
}
