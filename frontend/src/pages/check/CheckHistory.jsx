import { useEffect, useState } from "react";
import { listChecks } from "../../api/phishing.js";
import VerdictBadge from "./VerdictBadge.jsx";
import { formatDateTime, formatScore, historySubject, pageInfo } from "./format.js";

const PAGE_SIZE = 10;

// reloadKey змінюється після нової перевірки: список оновлюється з першої сторінки
export default function CheckHistory({ staff, reloadKey, selectedId, onSelect }) {
  const [verdict, setVerdict] = useState("");
  const [offset, setOffset] = useState(0);
  const [seenKey, setSeenKey] = useState(reloadKey);
  // pageOffset: зсув сторінки, яка зараз показана. Підпис і кнопки пагінації залежать від показаних даних,
  // а не від щойно натиснутої кнопки: інакше під час завантаження підпис випереджає рядки таблиці
  const [state, setState] = useState({ loading: true });

  // Нова перевірка: повертаємось на першу сторінку тим самим рендером, без зайвого запиту зі старим зсувом
  if (seenKey !== reloadKey) {
    setSeenKey(reloadKey);
    setOffset(0);
  }

  const changeVerdict = (next) => {
    setVerdict(next);
    setOffset(0);
  };

  useEffect(() => {
    const controller = new AbortController();
    setState((current) => ({ ...current, loading: true, error: null }));
    listChecks({ verdict, limit: PAGE_SIZE, offset, signal: controller.signal })
      .then((page) => setState({ page, pageOffset: offset, loading: false }))
      .catch((error) => {
        if (error.name !== "AbortError") setState((current) => ({ ...current, loading: false, error }));
      });
    return () => controller.abort();
  }, [verdict, offset, reloadKey]);

  const { page, pageOffset = 0, loading } = state;
  const info = page ? pageInfo(page.total, pageOffset, PAGE_SIZE) : null;

  return (
    <section className="card">
      <div className="history-head">
        <h2>{staff ? "Усі перевірки" : "Мої перевірки"}</h2>
        <label className="inline-field">
          <span className="muted small">Вердикт</span>
          <select value={verdict} onChange={(event) => changeVerdict(event.target.value)} aria-label="Фільтр за вердиктом">
            <option value="">Усі</option>
            <option value="legitimate">Легітимні</option>
            <option value="suspicious">Підозрілі</option>
            <option value="phishing">Фішинг</option>
          </select>
        </label>
      </div>

      {state.error && <p className="alert alert-bad">{state.error.message}</p>}
      {loading && !page && !state.error && <p className="muted">Завантаження…</p>}

      {page && page.items.length === 0 && (
        <p className="muted">{verdict ? "За цим фільтром перевірок немає." : "Перевірок ще немає. Виконайте першу вище."}</p>
      )}

      {page && page.items.length > 0 && (
        <div className="table-wrap" aria-busy={loading}>
          <table className={`table ${loading ? "loading" : ""}`}>
            <thead>
              <tr>
                <th>Час</th>
                <th>Що перевірено</th>
                <th>Вердикт</th>
                <th className="num">Оцінка</th>
                {staff && <th>Хто</th>}
              </tr>
            </thead>
            <tbody>
              {page.items.map((item) => (
                <tr key={item.id} className={item.id === selectedId ? "selected" : ""}>
                  <td className="nowrap">{formatDateTime(item.created_at)}</td>
                  <td className="break">
                    <button type="button" className="linklike" onClick={() => onSelect(item)}>
                      {historySubject(item)}
                    </button>
                  </td>
                  <td>
                    <VerdictBadge verdict={item.verdict} />
                  </td>
                  <td className="num">{formatScore(item.phishing_score)}</td>
                  {staff && <td className="nowrap">Користувач №{item.created_by}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {info && page.total > 0 && (
        <div className="pager">
          <span className="muted small">
            {info.from}–{info.to} з {page.total}
          </span>
          <button type="button" className="btn btn-outline" disabled={loading || !info.hasPrev} onClick={() => setOffset(info.prevOffset)}>
            Назад
          </button>
          <button type="button" className="btn btn-outline" disabled={loading || !info.hasNext} onClick={() => setOffset(info.nextOffset)}>
            Далі
          </button>
        </div>
      )}
    </section>
  );
}
