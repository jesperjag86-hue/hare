import { useEffect, useState } from "react";
import { ApiError, type ApiOptions, type Value } from "../api";
import { editorName } from "../editor";
import { formatValue, formatWhen, label } from "../format";
import { correctRun, storeRun, type Correction, type Run } from "../runs";

const COVERED = ["yes", "partly", "no", "unclear"];

function asText(value: Value | undefined): string {
  if (value === null || value === undefined) return "";
  if (Array.isArray(value)) return value.map((v) => String(v)).join("\n");
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function message(e: unknown): string {
  return e instanceof ApiError ? e.message : "Something went wrong.";
}

/** The draft reply in an editor, and "Send the reply": an edited reply is saved first (as a
 * correction, with the name at the top of the page), then the reply is stored as sent. */
export function ReplyEditor({
  run,
  reply,
  api,
  onSaved,
}: {
  run: Run;
  reply: string;
  api: ApiOptions;
  onSaved: (run: Run) => void;
}) {
  const [draft, setDraft] = useState(reply);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setDraft(reply), [reply]);
  const edited = draft.trim() !== reply.trim();

  async function saveEdit(): Promise<Run | null> {
    if (!edited) return run;
    if (!editorName()) {
      setError("Type your name at the top of the page first.");
      return null;
    }
    return correctRun(run.id, [{ field: "reply", value: draft }], editorName(), api);
  }

  async function go(send: boolean) {
    setBusy(true);
    setError(null);
    try {
      const saved = await saveEdit();
      if (saved) onSaved(send ? await storeRun(run.id, api, editorName()) : saved);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="letter" aria-label="Reply">
      <label className="letter-field">
        <span>Reply to the customer (edit before sending)</span>
        <textarea aria-label="Reply to the customer" rows={12} value={draft} onChange={(e) => setDraft(e.target.value)} />
      </label>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <div className="run-actions">
        <button type="button" className="primary" onClick={() => go(true)} disabled={busy || !draft.trim()}>
          Send the reply
        </button>
        <button type="button" className="secondary" onClick={() => go(false)} disabled={busy || !edited}>
          Save the draft
        </button>
        {edited && <span className="muted small">Edited, not saved yet</span>}
      </div>
    </section>
  );
}

/** "Correct the answer": the verdict, the clauses and the deductible; Save sends what changed. */
export function CorrectionForm({
  run,
  values,
  api,
  onSaved,
}: {
  run: Run;
  values: Record<string, Value>;
  api: ApiOptions;
  onSaved: (run: Run) => void;
}) {
  const current = (): Record<string, string> => ({
    covered: asText(values.covered),
    clauses: asText(values.clauses),
    deductible: asText(values.deductible),
  });
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>(current);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function start() {
    setDraft(current());
    setError(null);
    setOpen(true);
  }

  async function save() {
    const before = current();
    const changes = Object.entries(draft)
      .filter(([field, value]) => value.trim() !== before[field].trim())
      .map(([field, value]) => ({ field, value }));
    if (changes.length === 0) return setOpen(false);
    if (!editorName()) return setError("Type your name at the top of the page first.");
    setBusy(true);
    setError(null);
    try {
      onSaved(await correctRun(run.id, changes, editorName(), api));
      setOpen(false);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button type="button" className="secondary" onClick={start}>
        Correct the answer
      </button>
    );
  }
  const set = (field: string) => (e: { target: { value: string } }) => setDraft({ ...draft, [field]: e.target.value });
  return (
    <section className="correction-form" aria-label="Correct the answer">
      <h2>Correct the answer</h2>
      <p className="muted small">
        Change what the pipeline got wrong. Its answer is kept as it was; your corrections are stored with your name, and
        the answer is checked again against the policy. Clauses one per line, as "§4.2 Water damage".
      </p>
      <div className="correction-grid">
        <label>
          <span>Covered</span>
          <select aria-label="Covered" value={draft.covered} onChange={set("covered")}>
            {COVERED.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Deductible</span>
          <input aria-label="Deductible" value={draft.deductible} onChange={set("deductible")} />
        </label>
        <label className="wide">
          <span>Clauses</span>
          <textarea aria-label="Clauses" value={draft.clauses} onChange={set("clauses")} />
        </label>
      </div>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <div className="run-actions">
        <button type="button" className="primary" onClick={save} disabled={busy}>
          Save corrections
        </button>
        <button type="button" className="secondary" onClick={() => setOpen(false)} disabled={busy}>
          Cancel
        </button>
      </div>
    </section>
  );
}

/** Every correction of the latest read: what it was, what it became, who, when. */
export function CorrectionsList({ corrections }: { corrections: Correction[] }) {
  if (corrections.length === 0) return null;
  return (
    <section className="card same-mail" aria-label="Corrections">
      <h2>Corrections ({corrections.length})</h2>
      <table className="values">
        <thead>
          <tr>
            <th>Value</th>
            <th>Was</th>
            <th>Corrected to</th>
            <th>By</th>
          </tr>
        </thead>
        <tbody>
          {corrections.map((c, i) => (
            <tr key={i}>
              <td>{label(c.field)}</td>
              <td className="pre-wrap">{formatValue(c.read_value)}</td>
              <td className="pre-wrap">{formatValue(c.new_value)}</td>
              <td className="small">
                {c.corrected_by ?? "—"}, {formatWhen(c.corrected_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
