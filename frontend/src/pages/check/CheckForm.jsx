import { useState } from "react";
import { createCheck } from "../../api/phishing.js";
import { EMAIL_MAX, MODES, URL_MAX, buildCheckPayload, validateCheckInput } from "./format.js";

export default function CheckForm({ onChecked }) {
  const [mode, setMode] = useState("url");
  const [values, setValues] = useState({ url: "", email: "" });
  const [error, setError] = useState(null);
  const [pending, setPending] = useState(false);

  const value = values[mode];
  const setValue = (next) => setValues((current) => ({ ...current, [mode]: next }));

  const switchMode = (next) => {
    setMode(next);
    setError(null);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    const problem = validateCheckInput(mode, value);
    if (problem) {
      setError(problem);
      return;
    }
    setError(null);
    setPending(true);
    try {
      const check = await createCheck(buildCheckPayload(mode, value));
      onChecked(check);
    } catch (err) {
      setError(err.status === 422 ? "Сервер не прийняв ці дані. Перевірте текст і спробуйте ще раз." : err.message);
    } finally {
      setPending(false);
    }
  };

  return (
    <form className="card" onSubmit={handleSubmit} noValidate>
      <div className="tabs" role="tablist" aria-label="Що перевіряємо">
        {Object.entries(MODES).map(([key, item]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`tab-${key}`}
            aria-selected={mode === key}
            className={`tab ${mode === key ? "active" : ""}`}
            onClick={() => switchMode(key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {mode === "url" ? (
        <label className="field">
          <span>Підозріле посилання (схема http/https необов'язкова)</span>
          <input
            type="text"
            name="url"
            inputMode="url"
            autoComplete="off"
            spellCheck={false}
            placeholder="https://example.com/login"
            value={value}
            maxLength={URL_MAX}
            onChange={(event) => setValue(event.target.value)}
          />
        </label>
      ) : (
        <label className="field">
          <span>Текст листа (оцінюються посилання в ньому та ознаки тиску чи обману)</span>
          <textarea
            name="email_text"
            rows={8}
            placeholder="Вставте сюди текст підозрілого листа"
            value={value}
            maxLength={EMAIL_MAX}
            onChange={(event) => setValue(event.target.value)}
          />
          <span className="muted small counter">
            {value.length.toLocaleString("uk-UA")} / {EMAIL_MAX.toLocaleString("uk-UA")}
          </span>
        </label>
      )}

      {error && (
        <p className="alert alert-bad" role="alert">
          {error}
        </p>
      )}

      <button type="submit" className="btn btn-primary" disabled={pending}>
        {pending ? "Перевіряю…" : "Перевірити"}
      </button>
      <p className="muted small">Сторінку за посиланням система не відкриває: оцінюється лише текст, тож перевірка безпечна.</p>
    </form>
  );
}
