import { useEffect, useRef, useState } from "react";
import { listBatches } from "../../api/traffic.js";
import { useQuery } from "../../hooks/useQuery.js";
import { useLocation, useNavigate } from "../../router/Router.jsx";
import BatchTracker from "./BatchTracker.jsx";
import HistoryTable from "./HistoryTable.jsx";
import UploadCard from "./UploadCard.jsx";
import { HISTORY_LIMIT, hasActive, mergeBatch, parseBatchParam } from "./format.js";

const REFRESH_MS = 3000;

// Аналіз трафіку (аналітик і адміністратор): завантаження CSV, стан завдання, історія. Поточне завдання зберігається в адресі ?batch=ID
export default function TrafficPage() {
  const { search } = useLocation();
  const navigate = useNavigate();
  const batchId = parseBatchParam(search);
  const [duplicate, setDuplicate] = useState(null); // id завдання, яке сервер повернув як повтор

  const history = useQuery((signal) => listBatches(HISTORY_LIMIT, signal), []);
  const dataRef = useRef(history.data);
  dataRef.current = history.data;
  const { data, error, loading, reload, mutate } = history;

  const merge = (batch) => (dataRef.current ? mutate(mergeBatch(dataRef.current, batch)) : reload());

  const accepted = (batch, isDuplicate) => {
    setDuplicate(isDuplicate ? batch.id : null);
    merge(batch);
    navigate(`/traffic?batch=${batch.id}`);
  };

  // Поки в історії є незавершені завдання, список оновлюється сам
  useEffect(() => {
    if (!data || !hasActive(data)) return undefined;
    const timer = setTimeout(reload, REFRESH_MS);
    return () => clearTimeout(timer);
  }, [data, reload]);

  return (
    <>
      <h1>Аналіз трафіку</h1>
      <p className="muted">
        Завантажте файл із мережевими потоками: система оцінить кожен потік, автоматично закриє безпечні, а підозрілі передасть аналітикам як
        сповіщення. Обробка йде у фоні, сторінку можна не закривати.
      </p>

      <UploadCard onAccepted={accepted} />

      {batchId && (
        <BatchTracker key={batchId} id={batchId} duplicate={duplicate !== null && String(duplicate) === batchId} onUpdate={merge} />
      )}

      <section className="card">
        <h2>Історія завантажень</h2>
        {error && (
          <p className="alert alert-bad">
            Не вдалося оновити історію: {error.message}{" "}
            <button type="button" className="btn btn-outline" onClick={reload}>
              Спробувати ще раз
            </button>
          </p>
        )}
        {loading && !data && !error && <p className="muted">Завантаження…</p>}
        {data && (
          <>
            <HistoryTable batches={data} selectedId={batchId} onSelect={(id) => { setDuplicate(null); navigate(`/traffic?batch=${id}`); }} />
            <p className="muted small">Показано до {HISTORY_LIMIT} останніх завдань. Незавершені оновлюються автоматично.</p>
          </>
        )}
      </section>
    </>
  );
}
