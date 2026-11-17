import { useMemo } from "react";
import { listAuditLog } from "../../api/audit.js";
import { useQuery } from "../../hooks/useQuery.js";
import { Link, useLocation, useNavigate } from "../../router/Router.jsx";
import { formatDateTime, pageInfo } from "../check/format.js";
import {
  ACTION_OPTIONS,
  ENTITY_OPTIONS,
  PAGE_SIZE,
  actionLabel,
  actorLabel,
  auditFiltersToSearch,
  auditQuery,
  describeEntry,
  detailsJson,
  entityRef,
  parseAuditFilters,
} from "./format.js";

function Select({ label, value, options, onChange }) {
  return (
    <label className="inline-field">
      <span className="muted small">{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)} aria-label={label}>
        {options.map(([optionValue, optionLabel]) => (
          <option key={optionValue} value={optionValue}>
            {optionLabel}
          </option>
        ))}
      </select>
    </label>
  );
}

function Row({ entry }) {
  const summary = describeEntry(entry);
  const json = detailsJson(entry);
  return (
    <tr>
      <td className="nowrap num">{entry.id}</td>
      <td className="nowrap">{formatDateTime(entry.created_at)}</td>
      <td className="break">{actorLabel(entry)}</td>
      <td>
        {actionLabel(entry.action)}
        <br />
        <code className="small muted">{entry.action}</code>
      </td>
      <td>{entityRef(entry)}</td>
      <td className="break">
        {summary && <span>{summary}</span>}
        {json && (
          <details className="raw">
            <summary>Деталі (JSON)</summary>
            <pre>{json}</pre>
          </details>
        )}
        {!summary && !json && <span className="muted">—</span>}
      </td>
    </tr>
  );
}

// Журнал аудиту (лише адміністратор): хто, що й коли зробив. Фільтри й сторінка живуть в адресі
export default function AuditPage() {
  const { search } = useLocation();
  const navigate = useNavigate();
  const filters = useMemo(() => parseAuditFilters(search), [search]);

  const { data, loading, error } = useQuery(
    async (signal) => {
      const query = auditQuery(filters);
      const page = await listAuditLog(query, signal);
      return { ...page, offset: query.offset }; // зсув зберігаємо разом із даними, щоб підпис пагінації відповідав таблиці
    },
    [filters.action, filters.entity_type, filters.page],
  );

  const go = (patch) => navigate(`/audit${auditFiltersToSearch({ ...filters, page: 1, ...patch })}`);
  const info = data ? pageInfo(data.total, data.offset, PAGE_SIZE) : null;
  const beyondEnd = data && data.items.length === 0 && data.total > 0;

  return (
    <>
      <h1>Журнал аудиту</h1>
      <p className="muted">Хто, що й коли зробив у системі. Спершу найновіші записи. Журнал доступний лише адміністратору.</p>

      <section className="card">
        <div className="filters">
          <Select label="Дія" value={filters.action} options={ACTION_OPTIONS} onChange={(value) => go({ action: value })} />
          <Select label="Об'єкт" value={filters.entity_type} options={ENTITY_OPTIONS} onChange={(value) => go({ entity_type: value })} />
          {search && (
            <Link to="/audit" className="small">
              Скинути фільтри
            </Link>
          )}
        </div>

        {error && <p className="alert alert-bad">{error.message}</p>}
        {loading && !data && !error && <p className="muted">Завантаження…</p>}
        {data && data.total === 0 && <p className="muted">За цими фільтрами записів немає.</p>}
        {beyondEnd && (
          <p className="alert alert-info">
            Сторінки з таким номером немає. <Link to={`/audit${auditFiltersToSearch({ ...filters, page: 1 })}`}>На першу сторінку</Link>
          </p>
        )}

        {data && data.items.length > 0 && (
          <div className="table-wrap" aria-busy={loading}>
            <table className={`table ${loading ? "loading" : ""}`}>
              <thead>
                <tr>
                  <th className="num">№</th>
                  <th>Час</th>
                  <th>Хто</th>
                  <th>Дія</th>
                  <th>Об'єкт</th>
                  <th>Опис</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((entry) => (
                  <Row key={entry.id} entry={entry} />
                ))}
              </tbody>
            </table>
          </div>
        )}

        {info && data.total > 0 && (
          <div className="pager">
            <span className="muted small">
              {info.from}–{info.to} з {data.total}
            </span>
            <button type="button" className="btn btn-outline" disabled={loading || !info.hasPrev} onClick={() => go({ page: filters.page - 1 })}>
              Назад
            </button>
            <button type="button" className="btn btn-outline" disabled={loading || !info.hasNext} onClick={() => go({ page: filters.page + 1 })}>
              Далі
            </button>
          </div>
        )}
      </section>
    </>
  );
}
