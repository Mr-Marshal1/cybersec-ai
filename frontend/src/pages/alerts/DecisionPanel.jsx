import { useState } from "react";
import { decideAlert, resolveAlert } from "../../api/alerts.js";
import { formatDateTime } from "../check/format.js";
import {
  COMMENT_MAX,
  decisionBody,
  decisionLabel,
  resolveBody,
  validateDecision,
  validateResolveComment,
} from "./format.js";

function CommentField({ id, label, value, onChange, required }) {
  return (
    <label className="field" htmlFor={id}>
      <span>
        {label}
        {required && <strong className="req"> (обов'язково для критичного сповіщення)</strong>}
      </span>
      <textarea id={id} rows={3} maxLength={COMMENT_MAX} value={value} onChange={(event) => onChange(event.target.value)} />
      <span className="muted small counter">
        {value.length} / {COMMENT_MAX}
      </span>
    </label>
  );
}

function DecisionRecord({ decision }) {
  return (
    <div className="record">
      <p>
        <strong>{decisionLabel(decision.decision)}</strong>
        <span className="muted">
          {" "}
          · користувач №{decision.analyst_id} · {formatDateTime(decision.created_at)}
        </span>
      </p>
      {decision.comment ? <blockquote className="excerpt">{decision.comment}</blockquote> : <p className="muted small">Коментаря немає.</p>}
    </div>
  );
}

// Рішення ухвалюється один раз і не скасовується, тому перед надсиланням просимо підтвердження
function DecisionForm({ alert, onUpdated, onError, onStale }) {
  const [comment, setComment] = useState("");
  const [chosen, setChosen] = useState(null);
  const [busy, setBusy] = useState(false);

  const choose = (decision) => {
    const problem = validateDecision(alert, comment);
    if (problem) {
      setChosen(null);
      onError(problem);
      return;
    }
    onError(null);
    setChosen(decision);
  };

  const submit = async () => {
    setBusy(true);
    onError(null);
    try {
      onUpdated(await decideAlert(alert.id, decisionBody(chosen, comment)));
    } catch (error) {
      setChosen(null);
      onError(error.message);
      // 409/404: стан змінився (наприклад, інший аналітик устиг раніше): показуємо актуальний
      if (error.status === 409 || error.status === 404) onStale();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <CommentField
        id="decision-comment"
        label="Коментар до рішення"
        required={alert.requires_approval}
        value={comment}
        onChange={(value) => {
          setComment(value);
          setChosen(null);
        }}
      />
      <div className="actions">
        <button type="button" className="btn btn-danger" onClick={() => choose("confirmed")} disabled={busy}>
          Підтвердити атаку
        </button>
        <button type="button" className="btn btn-outline" onClick={() => choose("false_positive")} disabled={busy}>
          Хибна тривога
        </button>
      </div>

      {chosen && (
        <div className="confirm" role="group" aria-label="Підтвердження рішення">
          <p>
            Зберегти рішення <strong>«{decisionLabel(chosen)}»</strong>? Змінити його після збереження буде неможливо.
          </p>
          <div className="actions">
            <button type="button" className="btn btn-primary" onClick={submit} disabled={busy}>
              {busy ? "Зберігаю…" : "Так, зберегти"}
            </button>
            <button type="button" className="btn btn-outline" onClick={() => setChosen(null)} disabled={busy}>
              Скасувати
            </button>
          </div>
        </div>
      )}
    </>
  );
}

function ResolveForm({ alert, onUpdated, onError, onStale }) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const problem = validateResolveComment(comment);
    if (problem) {
      onError(problem);
      return;
    }
    setBusy(true);
    onError(null);
    try {
      onUpdated(await resolveAlert(alert.id, resolveBody(comment)));
    } catch (error) {
      onError(error.message);
      if (error.status === 409 || error.status === 404) onStale();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h3>Закриття</h3>
      <p className="muted small">Після реагування (блокування, ескалація тощо) закрийте сповіщення.</p>
      <CommentField id="resolve-comment" label="Що було зроблено (необов'язково)" value={comment} onChange={setComment} />
      <button type="button" className="btn btn-primary" onClick={submit} disabled={busy}>
        {busy ? "Закриваю…" : "Закрити сповіщення"}
      </button>
    </>
  );
}

export default function DecisionPanel({ alert, onUpdated, onStale }) {
  const [error, setError] = useState(null);
  const status = alert.status;

  const handleUpdated = (next) => {
    setError(null);
    onUpdated(next);
  };

  return (
    <section className="card">
      <h2>Рішення аналітика</h2>

      {error && (
        <p className="alert alert-bad" role="alert">
          {error}
        </p>
      )}

      {alert.decision && <DecisionRecord decision={alert.decision} />}

      {status === "needs_review" && (
        <>
          <p className="muted">
            {alert.requires_approval
              ? "Критичне сповіщення: система лише рекомендує дію, дозвіл на неї дає людина. Коментар обов'язковий."
              : "Перегляньте дані вище й ухваліть рішення."}
          </p>
          <DecisionForm alert={alert} onUpdated={handleUpdated} onError={setError} onStale={onStale} />
        </>
      )}

      {(status === "confirmed" || status === "false_positive") && (
        <ResolveForm alert={alert} onUpdated={handleUpdated} onError={setError} onStale={onStale} />
      )}

      {status === "resolved" && <p className="muted">Сповіщення закрито. Подальші дії не потрібні.</p>}

      {!["needs_review", "confirmed", "false_positive", "resolved"].includes(status) && (
        <p className="muted">Для цього сповіщення рішення людини не передбачене.</p>
      )}
    </section>
  );
}
