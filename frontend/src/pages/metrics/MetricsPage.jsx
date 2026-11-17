import { useEffect, useState } from "react";
import { getMetricsSummary } from "../../api/metrics.js";
import { useQuery } from "../../hooks/useQuery.js";
import { Link } from "../../router/Router.jsx";
import { moduleLabel, severityInfo, statusInfo } from "../alerts/format.js";
import { formatDateTime, formatScore, verdictInfo } from "../check/format.js";
import BarList from "./BarList.jsx";
import SegmentBar from "./SegmentBar.jsx";
import Tile from "./Tile.jsx";
import {
  BATCH_LABELS,
  BATCH_ORDER,
  SEVERITY_ORDER,
  STATUS_ORDER,
  VERDICT_ORDER,
  barRows,
  formatCount,
  isEmptySummary,
  kpiTiles,
  severityRows,
} from "./format.js";

function Automation({ summary }) {
  const { flows, checks } = summary;
  return (
    <section className="card">
      <h2>Автоматизація: що система завершує без людини</h2>
      <p className="muted small">
        Потік або перевірка з оцінкою нижче порогу <em>low</em> завершується автоматично, решта потрапляє до черги аналітика.
      </p>

      <h3>{moduleLabel("traffic")}: мережеві потоки</h3>
      <SegmentBar
        ariaLabel={`Потоки: ${formatScore(flows.automation_rate)} завершено автоматично`}
        parts={[
          { key: "auto", label: "Автоматично", value: flows.auto_completed, tone: "a" },
          { key: "flagged", label: "До аналітика", value: flows.flagged, tone: "b" },
        ]}
      />

      <h3>{moduleLabel("phishing")}: перевірки URL і листів</h3>
      <SegmentBar
        ariaLabel={`Перевірки: ${formatScore(checks.automation_rate)} завершено автоматично`}
        parts={[
          { key: "auto", label: "Автоматично", value: checks.auto_completed, tone: "a" },
          { key: "flagged", label: "До аналітика", value: checks.flagged, tone: "b" },
        ]}
      />
    </section>
  );
}

function Verdicts({ summary }) {
  const rows = barRows(summary.checks.by_verdict, VERDICT_ORDER, (key) => verdictInfo(key).short);
  return (
    <section className="card">
      <h2>Перевірки фішингу за вердиктом</h2>
      <BarList rows={rows} caption="Перевірки за вердиктом" />
      <p className="muted small">Усього перевірок: {formatCount(summary.checks.total)}.</p>
    </section>
  );
}

function Alerts({ summary }) {
  const { alerts } = summary;
  const byStatus = barRows(alerts.by_status, STATUS_ORDER, (key) => statusInfo(key).label);
  const bySeverity = barRows(alerts.by_severity, SEVERITY_ORDER, (key) => severityInfo(key).label);
  return (
    <section className="card">
      <h2>Сповіщення</h2>
      <p className="muted small">
        Усього: {formatCount(alerts.total)}. Станам відповідає життєвий цикл: нове → оцінене → автоматично записане або
        на перегляді → підтверджене чи хибна тривога → закрите.
      </p>
      <div className="two-cols">
        <div>
          <h3>За статусом</h3>
          <BarList rows={byStatus} caption="Сповіщення за статусом" />
        </div>
        <div>
          <h3>За важливістю</h3>
          <BarList rows={bySeverity} caption="Сповіщення за важливістю" />
        </div>
      </div>
    </section>
  );
}

function Review({ summary }) {
  const { review, override_by_severity: bySeverity } = summary;
  const rows = severityRows(bySeverity, (key) => severityInfo(key).label);
  return (
    <section className="card">
      <h2>Рішення аналітиків</h2>
      {review.decided === 0 ? (
        <p className="muted">Рішень ще немає: показники з'являться, коли аналітик опрацює перші сповіщення.</p>
      ) : (
        <>
          <SegmentBar
            ariaLabel={`Рішень: ${review.decided}; хибних тривог ${formatScore(review.override_rate)}`}
            parts={[
              { key: "confirmed", label: "Підтверджено", value: review.confirmed, tone: "a" },
              { key: "false_positive", label: "Хибна тривога", value: review.false_positive, tone: "c" },
            ]}
          />
          <p className="muted small">
            Частка відхилень (override rate) показує, як часто аналітик не погоджується з висновком AI: хибних тривог серед усіх
            рішень. Підтверджених: {formatScore(review.confirmation_rate)}.
          </p>
          <h3>Відхилення за важливістю</h3>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Важливість</th>
                  <th className="num">Рішень</th>
                  <th className="num">Хибних тривог</th>
                  <th className="num">Частка відхилень</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.key}>
                    <td>{row.label}</td>
                    <td className="num">{formatCount(row.decided)}</td>
                    <td className="num">{formatCount(row.falsePositive)}</td>
                    <td className="num">{formatScore(row.overrideRate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function Batches({ summary }) {
  return (
    <section className="card">
      <h2>Завдання обробки трафіку</h2>
      <dl className="parts">
        {BATCH_ORDER.map((key) => (
          <div key={key}>
            <dt>{BATCH_LABELS[key]}</dt>
            <dd>{formatCount(summary.batches?.[key] ?? 0)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function MetricsPage() {
  const { data, loading, error, reload } = useQuery((signal) => getMetricsSummary(signal), []);
  const [updatedAt, setUpdatedAt] = useState(null);
  useEffect(() => {
    if (data) setUpdatedAt(new Date().toISOString());
  }, [data]);

  return (
    <>
      <div className="title-row">
        <h1>Метрики</h1>
        <button type="button" className="btn btn-outline refresh" onClick={reload} disabled={loading}>
          {loading ? "Оновлюю…" : "Оновити"}
        </button>
        {updatedAt && <span className="muted small">Оновлено {formatDateTime(updatedAt)}</span>}
      </div>
      <p className="muted">
        Показники ефективності автоматизації та якості рішень. Рахуються за весь час за даними в базі, а не за вибіркою.
      </p>

      {error && (
        <section className="card">
          <p className="alert alert-bad">{error.message}</p>
          <button type="button" className="btn btn-primary" onClick={reload}>
            Спробувати ще раз
          </button>
        </section>
      )}
      {loading && !data && !error && <p className="muted">Завантаження…</p>}

      {data && isEmptySummary(data) && (
        <section className="card">
          <h2>Даних ще немає</h2>
          <p>
            Метрики з'являться після першої оцінки трафіку або перевірки. Почніть із <Link to="/check">перевірки URL / листа</Link>.
          </p>
        </section>
      )}

      {data && !isEmptySummary(data) && (
        <div aria-busy={loading}>
          <div className="tiles">
            {kpiTiles(data).map((tile) => (
              <Tile key={tile.id} label={tile.label} value={tile.value} hint={tile.hint} />
            ))}
          </div>
          <Automation summary={data} />
          <Verdicts summary={data} />
          <Alerts summary={data} />
          <Review summary={data} />
          <Batches summary={data} />
          <p className="muted small">
            Формули: <em>automation rate</em> = завершені автоматично / усі оцінені; <em>override rate</em> = хибні тривоги / усі
            рішення аналітиків.
          </p>
        </div>
      )}
    </>
  );
}
