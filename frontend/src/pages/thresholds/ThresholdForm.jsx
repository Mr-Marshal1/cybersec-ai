import { useEffect, useRef, useState } from "react";
import { describeError } from "../../api/describeError.js";
import { previewThresholds, updateThresholds } from "../../api/settings.js";
import { formatScore } from "../check/format.js";
import ZoneBar from "./ZoneBar.jsx";
import ZoneTable from "./ZoneTable.jsx";
import {
  COMMENT_MAX,
  HELP,
  compareZones,
  formatPair,
  thresholdsBody,
  toInputValue,
  validateComment,
  validateThresholds,
} from "./format.js";

// Форма зміни порогів одного модуля. Усі введені значення живуть тут; після збереження батьківський компонент
// перемонтовує форму (key), тому поля одразу показують збережені значення.
export default function ThresholdForm({ row, current, canEdit, onSaved }) {
  const [lowText, setLowText] = useState(toInputValue(row.low));
  const [highText, setHighText] = useState(toInputValue(row.high));
  const [comment, setComment] = useState("");
  const [preview, setPreview] = useState(null); // { loading } | { data } | { error }
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const request = useRef({ id: 0, controller: null });

  const check = validateThresholds(lowText, highText, row);
  const commentProblem = validateComment(comment);

  const cancelPreview = () => {
    request.current.id += 1;
    request.current.controller?.abort();
    request.current.controller = null;
    setPreview(null);
  };
  useEffect(() => () => request.current.controller?.abort(), []);

  // Будь-яка зміна введеного скасовує попередній розрахунок і підтвердження: вони стосувалися інших значень
  const edit = (setter) => (event) => {
    setter(event.target.value);
    cancelPreview();
    setConfirming(false);
    setError(null);
  };

  const runPreview = async () => {
    if (check.error) return;
    cancelPreview();
    const id = request.current.id;
    const controller = new AbortController();
    request.current.controller = controller;
    setPreview({ loading: true });
    try {
      const data = await previewThresholds(row.module, { low: check.low, high: check.high }, controller.signal);
      if (request.current.id === id) setPreview({ data });
    } catch (failure) {
      if (failure?.name === "AbortError" || request.current.id !== id) return;
      setPreview({ error: describeError(failure) });
    }
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const saved = await updateThresholds(row.module, thresholdsBody(check.low, check.high, comment));
      onSaved(saved);
    } catch (failure) {
      setConfirming(false);
      setError(describeError(failure));
    } finally {
      setBusy(false);
    }
  };

  const canSave = canEdit && !check.error && check.changed && !commentProblem;
  const draftZones = !check.error ? { low: check.low, high: check.high } : null;

  return (
    <div className="threshold-form">
      <h3>{canEdit ? "Змінити пороги" : "Оцінити інші значення"}</h3>
      {!canEdit && (
        <p className="muted small">Змінювати пороги може лише адміністратор. Ви можете подивитися, як змінився б розподіл за інших значень.</p>
      )}

      <div className="fields-row">
        <label className="field" htmlFor={`${row.module}-low`}>
          <span>Нижній поріг (low)</span>
          <input id={`${row.module}-low`} inputMode="decimal" autoComplete="off" value={lowText} onChange={edit(setLowText)} aria-describedby={`${row.module}-low-help`} />
          <span id={`${row.module}-low-help`} className="muted small">{HELP.low}</span>
        </label>
        <label className="field" htmlFor={`${row.module}-high`}>
          <span>Верхній поріг (high)</span>
          <input id={`${row.module}-high`} inputMode="decimal" autoComplete="off" value={highText} onChange={edit(setHighText)} aria-describedby={`${row.module}-high-help`} />
          <span id={`${row.module}-high-help`} className="muted small">{HELP.high}</span>
        </label>
      </div>

      {check.error ? (
        <p className="alert alert-bad" role="alert">{check.error}</p>
      ) : (
        <>
          <ZoneBar thresholds={draftZones} label="Зони за введеними порогами" />
          <p className="muted small">
            Введено: {formatPair(check.low, check.high)}
            {!check.changed && " (як зараз)"}
          </p>
        </>
      )}

      {canEdit && (
        <label className="field" htmlFor={`${row.module}-comment`}>
          <span>Причина зміни (потрапить у журнал аудиту, необов'язково)</span>
          <textarea
            id={`${row.module}-comment`}
            rows={2}
            maxLength={COMMENT_MAX}
            value={comment}
            onChange={(event) => {
              setComment(event.target.value);
              setConfirming(false);
            }}
          />
          {commentProblem && <span className="alert alert-bad">{commentProblem}</span>}
        </label>
      )}

      {error && (
        <p className="alert alert-bad" role="alert">
          {error}
        </p>
      )}

      <div className="actions">
        <button type="button" className="btn btn-outline" onClick={runPreview} disabled={Boolean(check.error) || preview?.loading}>
          {preview?.loading ? "Рахую…" : "Показати наслідки"}
        </button>
        {canEdit && (
          <button type="button" className="btn btn-primary" onClick={() => setConfirming(true)} disabled={!canSave || busy}>
            Зберегти
          </button>
        )}
      </div>

      {preview?.error && (
        <p className="alert alert-bad" role="alert">
          {preview.error}
        </p>
      )}
      {preview?.data && (
        <div className="preview" aria-label="Наслідки зміни порогів">
          <h3>Наслідки для збережених оцінок</h3>
          <ZoneTable cmp={compareZones(current, preview.data)} withAfter />
        </div>
      )}

      {confirming && (
        <div className="confirm" role="group" aria-label="Підтвердження зміни порогів">
          <p>
            Зберегти пороги <strong>{formatPair(check.low, check.high)}</strong> (було {formatScore(row.low)} / {formatScore(row.high)})?
            Нові значення діють одразу для нових оцінок. Уже створені сповіщення не змінюються.
          </p>
          <div className="actions">
            <button type="button" className="btn btn-primary" onClick={save} disabled={busy}>
              {busy ? "Зберігаю…" : "Так, зберегти"}
            </button>
            <button type="button" className="btn btn-outline" onClick={() => setConfirming(false)} disabled={busy}>
              Скасувати
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
