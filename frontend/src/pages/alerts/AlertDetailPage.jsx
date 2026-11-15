import { getAlert } from "../../api/alerts.js";
import { getThresholds } from "../../api/settings.js";
import { useQuery } from "../../hooks/useQuery.js";
import { Link } from "../../router/Router.jsx";
import { Explanation } from "../check/CheckResult.jsx";
import ScoreBar from "../check/ScoreBar.jsx";
import { formatDateTime, formatScore } from "../check/format.js";
import { ModuleBadge, SeverityBadge, StatusBadge } from "./Badges.jsx";
import DecisionPanel from "./DecisionPanel.jsx";
import TrafficDetails from "./TrafficDetails.jsx";
import WorkflowSteps from "./WorkflowSteps.jsx";
import { filtersToSearch, parseAlertFilters, phishingView, recallListSearch, thresholdsFor } from "./format.js";

function BackToQueue() {
  // Повертаємо на ті самі фільтри, з якими аналітик відкрив сповіщення
  const search = filtersToSearch(parseAlertFilters(recallListSearch()));
  return (
    <Link to={`/alerts${search}`} className="back">
      ← До черги сповіщень
    </Link>
  );
}

function NotFound({ message }) {
  return (
    <>
      <BackToQueue />
      <section className="card">
        <h1>Сповіщення не знайдено</h1>
        <p>{message}</p>
      </section>
    </>
  );
}

export default function AlertDetailPage({ params }) {
  const id = params.id;
  const validId = /^\d+$/.test(id);

  const { data, loading, error, reload, mutate } = useQuery(
    (signal) => (validId ? getAlert(id, signal) : Promise.reject(Object.assign(new Error("bad id"), { status: 404 }))),
    [id],
  );
  const alert = data && String(data.id) === id ? data : null;

  // Пороги трафіку в сповіщенні не зберігаються: показуємо зони за поточними порогами модуля
  const { data: trafficThresholds } = useQuery(
    async (signal) => {
      if (alert?.module !== "traffic") return null;
      const all = await getThresholds(signal);
      return all.find((item) => item.module === "traffic") ?? null;
    },
    [alert?.module],
  );

  if (!validId || error?.status === 404) {
    return <NotFound message="Сповіщення з таким номером немає." />;
  }
  if (!alert) {
    return (
      <>
        <BackToQueue />
        {error ? (
          <section className="card">
            <p className="alert alert-bad">{error.message}</p>
            <button type="button" className="btn btn-primary" onClick={reload}>
              Спробувати ще раз
            </button>
          </section>
        ) : (
          <p className="muted">Завантаження…</p>
        )}
      </>
    );
  }

  const thresholds = thresholdsFor(alert, trafficThresholds);

  return (
    <>
      <BackToQueue />
      <div className="title-row">
        <h1>Сповіщення №{alert.id}</h1>
        <StatusBadge status={alert.status} />
        <SeverityBadge severity={alert.severity} />
        <ModuleBadge module={alert.module} />
        {alert.requires_approval && <span className="chip" title="Дію дозволяє лише людина">потрібне схвалення людини</span>}
      </div>

      <WorkflowSteps status={alert.status} />

      <section className="card result" aria-busy={loading}>
        <div className="result-head">
          <div>
            <p className="lead">{alert.summary}</p>
            {alert.recommended_action && <p className="alert alert-info">{alert.recommended_action}</p>}
          </div>
          <div className="result-score">
            <span className="muted small">Оцінка моделі</span>
            <strong>{formatScore(alert.score)}</strong>
          </div>
        </div>

        <ScoreBar score={alert.score} thresholds={thresholds} />
        {alert.module === "traffic" && thresholds && (
          <p className="muted small">Зони показано за поточними порогами модуля (див. розділ «Пороги»).</p>
        )}

        {alert.module === "traffic" && <TrafficDetails alert={alert} />}
        {alert.module === "phishing" &&
          (alert.check_details || alert.url || alert.email_excerpt ? (
            <Explanation check={phishingView(alert)} />
          ) : (
            <p className="muted">Дані джерела недоступні.</p>
          ))}

        <p className="muted small">Створено {formatDateTime(alert.created_at)}.</p>
      </section>

      <DecisionPanel alert={alert} onUpdated={mutate} onStale={reload} />
    </>
  );
}
