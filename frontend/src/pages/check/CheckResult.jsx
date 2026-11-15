import { Link } from "../../router/Router.jsx";
import ScoreBar from "./ScoreBar.jsx";
import { formatDateTime, formatScore, formatWeight, verdictInfo } from "./format.js";

function Signals({ signals }) {
  return (
    <ul className="signals">
      {signals.map((signal) => (
        <li key={signal.name}>
          <span>{signal.description}</span>
          <span className="chip" title="Вага правила: наскільки воно підвищує оцінку">
            вага {formatWeight(signal.weight)}
          </span>
        </li>
      ))}
    </ul>
  );
}

function Parts({ items }) {
  return (
    <dl className="parts">
      {items.map(([label, value, hint]) => (
        <div key={label} title={hint}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// Три числа оцінки одного посилання: модель, правила та їх поєднання
function UrlParts({ item }) {
  return (
    <Parts
      items={[
        ["Модель", formatScore(item.ml_score), "Ймовірність фішингу за ознаками рядка посилання"],
        ["Правила", formatScore(item.rule_score), "Підозра за відомими прийомами; 0, якщо жодне не спрацювало"],
        ["Разом", formatScore(item.score), "1 − (1 − модель) × (1 − правила)"],
      ]}
    />
  );
}

function UrlBlock({ item, open }) {
  return (
    <details className="urlblock" open={open}>
      <summary>
        <code className="break inline">{item.url}</code>
        <span className="muted"> · оцінка {formatScore(item.score)}</span>
      </summary>
      <UrlParts item={item} />
      {item.signals.length > 0 ? <Signals signals={item.signals} /> : <p className="muted small">Жодне правило не спрацювало.</p>}
    </details>
  );
}

// Пояснення «чому така оцінка»: що перевірено, оцінки моделі й правил, спрацьовані правила, посилання з листа.
// Використовується і в результаті перевірки, і на сторінці сповіщення. check: { input_type, url, email_excerpt,
// urls, text_signals, text_score }
export function Explanation({ check }) {
  const isEmail = check.input_type === "email_text";
  const urls = [...check.urls].sort((a, b) => b.score - a.score);
  const single = !isEmail ? urls[0] : null;

  return (
    <>
      <h3>Що перевірено</h3>
      {isEmail ? (
        <blockquote className="excerpt">{check.email_excerpt}</blockquote>
      ) : (
        <code className="break">{check.url}</code>
      )}

      {!isEmail && !single && <p className="muted">Докладного пояснення для цього запису немає.</p>}

      {single && (
        <>
          <h3>Як отримано оцінку</h3>
          <UrlParts item={single} />
          <h3>Які правила спрацювали</h3>
          {single.signals.length > 0 ? (
            <Signals signals={single.signals} />
          ) : (
            <p className="muted">Жодне правило не спрацювало: оцінку дала лише модель.</p>
          )}
        </>
      )}

      {isEmail && (
        <>
          <h3>Ознаки соціальної інженерії в тексті</h3>
          {check.text_signals.length > 0 ? (
            <Signals signals={check.text_signals} />
          ) : (
            <p className="muted">Типових ознак тиску чи обману в тексті не знайдено.</p>
          )}
          <p className="muted small">
            Оцінка тексту: {formatScore(check.text_score)}. Правила для тексту листа є евристиками й окремо на реальних листах не
            вимірювалися.
          </p>

          <h3>Посилання в листі ({urls.length})</h3>
          {urls.length === 0 ? (
            <p className="muted">У тексті не знайдено жодного посилання.</p>
          ) : (
            urls.map((item, index) => <UrlBlock key={item.url} item={item} open={index === 0} />)
          )}
        </>
      )}
    </>
  );
}

// Вердикт, оцінка та пояснення «чому так». Дані повністю беруться з відповіді API (PhishingCheckOut)
export default function CheckResult({ check, canOpenAlerts }) {
  const info = verdictInfo(check.verdict);

  return (
    <section className="card result" aria-live="polite" aria-label="Результат перевірки">
      <div className="result-head">
        <h2 className={`result-verdict tone-${info.tone}`}>{info.label}</h2>
        <div className="result-score">
          <span className="muted small">Оцінка ризику</span>
          <strong>{formatScore(check.phishing_score)}</strong>
        </div>
      </div>

      <ScoreBar score={check.phishing_score} thresholds={check.thresholds} />

      {check.advice && <p className={`alert alert-${info.tone}`}>{check.advice}</p>}

      <Explanation check={check} />

      {check.alert_id != null ? (
        <p className="note">
          Створено сповіщення для аналітика{" "}
          {canOpenAlerts ? <Link to={`/alerts/${check.alert_id}`}>№{check.alert_id}</Link> : <strong>№{check.alert_id}</strong>}.
        </p>
      ) : (
        <p className="note muted">Сповіщення не створювалось: ознак фішингу не виявлено.</p>
      )}

      <p className="muted small">
        Перевірка №{check.id} · {formatDateTime(check.created_at)}
        {check.thresholds && ` · пороги ${formatScore(check.thresholds.low)} / ${formatScore(check.thresholds.high)}`}
        . Сторінку за посиланням система не відкриває.
      </p>
    </section>
  );
}
