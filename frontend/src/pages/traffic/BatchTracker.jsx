import { useEffect, useRef, useState } from "react";
import { describeError } from "../../api/describeError.js";
import { getBatch } from "../../api/traffic.js";
import { Link } from "../../router/Router.jsx";
import { formatDateTime } from "../check/format.js";
import { severityInfo } from "../alerts/format.js";
import BarList from "../metrics/BarList.jsx";
import Tile from "../metrics/Tile.jsx";
import { SEVERITY_ORDER, barRows, formatCount } from "../metrics/format.js";
import { formatScore } from "../check/format.js";
import { batchDurationLabel, batchStatusLabel, batchStatusTone, batchSteps, batchSummary, isTerminal, pollDelay } from "./format.js";

const MAX_FAILURES = 3;

// Стежить за одним завданням: опитує сервер, поки воно не завершиться, і показує підсумок
export default function BatchTracker({ id, duplicate, onUpdate }) {
  const [batch, setBatch] = useState(null);
  const [failure, setFailure] = useState(null); // { message, final }
  const [attempt, setAttempt] = useState(0); // збільшується вручну кнопкою «Спробувати ще раз»
  const onUpdateRef = useRef(onUpdate);
  onUpdateRef.current = onUpdate;

  useEffect(() => {
    let stopped = false;
    let timer = null;
    const controller = new AbortController();
    setFailure(null);

    const run = async (tick, failures) => {
      try {
        const next = await getBatch(id, controller.signal);
        if (stopped) return;
        setBatch(next);
        setFailure(null);
        onUpdateRef.current?.(next);
        if (!isTerminal(next.status)) timer = setTimeout(() => run(tick + 1, 0), pollDelay(tick));
      } catch (error) {
        if (stopped || error?.name === "AbortError") return;
        if (error?.status === 404) return setFailure({ message: "Завдання не знайдено. Можливо, його створено іншим акаунтом або номер указано неправильно.", final: true });
        if (failures + 1 >= MAX_FAILURES) return setFailure({ message: `Не вдається отримати стан завдання: ${describeError(error)}`, final: true });
        timer = setTimeout(() => run(tick + 1, failures + 1), pollDelay(tick));
      }
    };

    setBatch((current) => (current?.id === Number(id) ? current : null));
    run(0, 0);
    return () => {
      stopped = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [id, attempt]);

  const current = batch && String(batch.id) === String(id) ? batch : null;
  const steps = current ? batchSteps(current.status) : null;
  const summary = current ? batchSummary(current) : null;

  return (
    <section className="card" aria-live="polite">
      <h2>Завдання №{id}</h2>
      {duplicate && (
        <p className="alert alert-info">Цей файл уже було завантажено: показано наявне завдання, дубль не створено.</p>
      )}
      {failure && (
        <p className="alert alert-bad" role="alert">
          {failure.message}{" "}
          {!failure.message.startsWith("Завдання не знайдено") && (
            <button type="button" className="btn btn-outline" onClick={() => setAttempt((value) => value + 1)}>
              Спробувати ще раз
            </button>
          )}
        </p>
      )}
      {!current && !failure && <p className="muted">Завантаження стану…</p>}
      {current && (
        <>
          <p className="muted break">
            <strong>{current.filename}</strong> · створено {formatDateTime(current.created_at)} ·{" "}
            <span className={`verdict verdict-${batchStatusTone(current.status)}`}>{batchStatusLabel(current.status)}</span>
          </p>
          {steps && (
            <ol className="steps" aria-label="Етапи обробки файлу">
              {steps.map((step) => (
                <li key={step.label} className={`step step-${step.state}`} aria-current={step.state === "current" ? "step" : undefined}>
                  <span className="step-dot" aria-hidden="true">
                    {step.state === "done" ? "✓" : step.state === "failed" ? "!" : ""}
                  </span>
                  {step.label}
                </li>
              ))}
            </ol>
          )}
          {current.status === "failed" && (
            <p className="alert alert-bad" role="alert">
              Обробку не завершено: {current.error_message ?? "причина не вказана"}. Жодних потоків і сповіщень не збережено; виправте файл і завантажте його знову.
            </p>
          )}
          {summary && (
            <>
              <div className="tiles">
                <Tile label="Потоків у файлі" value={formatCount(summary.total)} hint={`нормальних ${formatCount(summary.normal)}`} />
                <Tile label="Аномалій" value={formatCount(summary.anomalies)} hint="модель виявила підозрілі потоки" />
                <Tile label="Автоматично" value={formatScore(summary.automationRate)} hint="потоків без участі аналітика" />
                <Tile label="Час обробки" value={batchDurationLabel(current)} hint={`сповіщень створено: ${formatCount(summary.alerts)}`} />
              </div>
              {summary.alerts > 0 ? (
                <>
                  <h3>Сповіщення за важливістю</h3>
                  <BarList rows={barRows(current.alerts_by_severity, SEVERITY_ORDER, (key) => severityInfo(key).label)} caption="Сповіщення цього файлу за важливістю" />
                  <p className="muted small">
                    Сповіщення створюються для потоків, які модель позначила як підозрілі; рішення по них ухвалює аналітик у черзі.
                  </p>
                  <Link to="/alerts?module=traffic" className="btn btn-outline">
                    Перейти до сповіщень трафіку
                  </Link>
                </>
              ) : (
                <p className="muted">Для цього файлу сповіщень не створено: підозрілих потоків не знайдено.</p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
