import { useEffect, useMemo } from "react";
import { listAlerts } from "../../api/alerts.js";
import { useQuery } from "../../hooks/useQuery.js";
import { Link, useLocation, useNavigate } from "../../router/Router.jsx";
import { formatDateTime, formatScore, pageInfo, truncate } from "../check/format.js";
import { ModuleBadge, SeverityBadge, StatusBadge } from "./Badges.jsx";
import {
  MODULE_OPTIONS,
  PAGE_SIZE,
  SEVERITY_OPTIONS,
  STATUS_OPTIONS,
  alertsQuery,
  filtersToSearch,
  parseAlertFilters,
  rememberListSearch,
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

// Черга сповіщень. Фільтри й номер сторінки живуть в адресі (?status=…&module=…&page=…):
// посилання на відфільтрований список можна надіслати колезі, а «Назад» повертає на попередні фільтри
export default function AlertsPage() {
  const { search } = useLocation();
  const navigate = useNavigate();
  const filters = useMemo(() => parseAlertFilters(search), [search]);

  useEffect(() => rememberListSearch(filtersToSearch(filters)), [filters]);

  const { data, loading, error } = useQuery(
    async (signal) => {
      const query = alertsQuery(filters);
      const page = await listAlerts(query, signal);
      return { ...page, offset: query.offset }; // зсув зберігаємо разом із даними: підпис пагінації не випереджає таблицю
    },
    [filters.status, filters.module, filters.severity, filters.page],
  );

  const go = (patch) => navigate(`/alerts${filtersToSearch({ ...filters, ...patch })}`);
  const setFilter = (name) => (value) => go({ [name]: value, page: 1 });

  const info = data ? pageInfo(data.total, data.offset, PAGE_SIZE) : null;
  const beyondEnd = data && data.items.length === 0 && data.total > 0;

  return (
    <>
      <h1>Сповіщення</h1>
      <p className="muted">
        Черга випадків, які потребують рішення людини. Спершу найвища оцінка моделі. Відкрийте сповіщення, щоб побачити
        пояснення й ухвалити рішення.
      </p>

      <section className="card">
        <div className="filters">
          <Select label="Статус" value={filters.status} options={STATUS_OPTIONS} onChange={setFilter("status")} />
          <Select label="Модуль" value={filters.module} options={MODULE_OPTIONS} onChange={setFilter("module")} />
          <Select label="Важливість" value={filters.severity} options={SEVERITY_OPTIONS} onChange={setFilter("severity")} />
          {search && (
            <Link to="/alerts" className="small">
              Скинути фільтри
            </Link>
          )}
        </div>

        {error && <p className="alert alert-bad">{error.message}</p>}
        {loading && !data && !error && <p className="muted">Завантаження…</p>}

        {data && data.total === 0 && <p className="muted">За цими фільтрами сповіщень немає.</p>}
        {beyondEnd && (
          <p className="alert alert-info">
            Сторінки з таким номером немає. <Link to={`/alerts${filtersToSearch({ ...filters, page: 1 })}`}>На першу сторінку</Link>
          </p>
        )}

        {data && data.items.length > 0 && (
          <div className="table-wrap" aria-busy={loading}>
            <table className={`table ${loading ? "loading" : ""}`}>
              <thead>
                <tr>
                  <th>№</th>
                  <th>Важливість</th>
                  <th>Модуль</th>
                  <th>Опис</th>
                  <th className="num">Оцінка</th>
                  <th>Статус</th>
                  <th>Створено</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((alert) => (
                  <tr key={alert.id}>
                    <td className="nowrap">
                      <Link to={`/alerts/${alert.id}`}>№{alert.id}</Link>
                    </td>
                    <td>
                      <SeverityBadge severity={alert.severity} />
                    </td>
                    <td>
                      <ModuleBadge module={alert.module} />
                    </td>
                    <td className="break">
                      <Link to={`/alerts/${alert.id}`} className="plain">
                        {truncate(alert.summary, 90)}
                      </Link>
                    </td>
                    <td className="num">{formatScore(alert.score)}</td>
                    <td>
                      <StatusBadge status={alert.status} />
                    </td>
                    <td className="nowrap">{formatDateTime(alert.created_at)}</td>
                  </tr>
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
            <button
              type="button"
              className="btn btn-outline"
              disabled={loading || !info.hasPrev}
              onClick={() => go({ page: filters.page - 1 })}
            >
              Назад
            </button>
            <button
              type="button"
              className="btn btn-outline"
              disabled={loading || !info.hasNext}
              onClick={() => go({ page: filters.page + 1 })}
            >
              Далі
            </button>
          </div>
        )}
      </section>
    </>
  );
}
