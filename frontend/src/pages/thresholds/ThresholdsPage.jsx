import { useState } from "react";
import { getThresholds, previewThresholds } from "../../api/settings.js";
import { useAuth } from "../../auth/AuthContext.jsx";
import { ROLES, hasRole } from "../../auth/roles.js";
import { useQuery } from "../../hooks/useQuery.js";
import { moduleLabel } from "../alerts/format.js";
import ZoneBar from "./ZoneBar.jsx";
import ZoneTable from "./ZoneTable.jsx";
import ThresholdForm from "./ThresholdForm.jsx";
import { MODULE_ORDER, compareZones, describeUpdated, formatPair, toInputValue } from "./format.js";

function ModuleCard({ row, canEdit, onSaved }) {
  const [notice, setNotice] = useState(null);
  // Поточний розподіл збережених оцінок за чинними порогами; оновлюється, коли пороги змінилися
  const { data: current, loading, error, reload } = useQuery(
    (signal) => previewThresholds(row.module, {}, signal),
    [row.module, row.low, row.high],
  );

  return (
    <section className="card" aria-label={`Пороги: ${moduleLabel(row.module)}`}>
      <h2>{moduleLabel(row.module)}</h2>
      {notice && (
        <p className="alert alert-ok" role="status">
          {notice}
        </p>
      )}
      <p>
        Поточні пороги: <strong>{formatPair(row.low, row.high)}</strong>{" "}
        <span className="muted small">
          (low {toInputValue(row.low)}, high {toInputValue(row.high)})
        </span>
      </p>
      <ZoneBar thresholds={row} label="Зони за поточними порогами" />
      <p className="muted small">Востаннє змінено: {describeUpdated(row)}</p>

      <h3>Розподіл збережених оцінок за поточними порогами</h3>
      {error && (
        <p className="alert alert-bad">
          {error.message}{" "}
          <button type="button" className="btn btn-outline" onClick={reload}>
            Спробувати ще раз
          </button>
        </p>
      )}
      {!current && loading && <p className="muted">Завантаження…</p>}
      {current && <ZoneTable cmp={compareZones(current, null)} withAfter={false} />}

      <ThresholdForm
        key={`${row.module}:${row.low}:${row.high}`}
        row={row}
        current={current}
        canEdit={canEdit}
        onSaved={(saved) => {
          setNotice(`Пороги збережено: ${formatPair(saved.low, saved.high)}. Діють одразу для нових оцінок.`);
          onSaved(saved);
        }}
      />
    </section>
  );
}

export default function ThresholdsPage() {
  const { user } = useAuth();
  const canEdit = hasRole(user, [ROLES.ADMIN]);
  const { data, loading, error, reload, mutate } = useQuery((signal) => getThresholds(signal), []);

  const onSaved = (saved) => mutate(data.map((row) => (row.module === saved.module ? saved : row)));
  const rows = data ? MODULE_ORDER.map((module) => data.find((row) => row.module === module)).filter(Boolean) : [];

  return (
    <>
      <h1>Пороги Decision Engine</h1>
      <p className="muted">
        Пороги визначають, що система завершує автоматично, а що передає людині. Оцінка нижче <em>low</em> завершується без
        сповіщення, від <em>high</em> дає критичне сповіщення, між ними потрапляє в чергу аналітика. Зміна діє одразу для нових оцінок, уже створені
        сповіщення не перераховуються.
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
      {data && rows.length === 0 && <p className="muted">Пороги ще не задано.</p>}
      {rows.map((row) => (
        <ModuleCard key={row.module} row={row} canEdit={canEdit} onSaved={onSaved} />
      ))}
    </>
  );
}
