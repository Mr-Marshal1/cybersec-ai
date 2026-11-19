import { formatDateTime, formatScore } from "../check/format.js";
import { formatCount } from "../metrics/format.js";
import { batchStatusLabel, batchStatusTone } from "./format.js";

// Останні завдання: рядок обирає завдання для перегляду
export default function HistoryTable({ batches, selectedId, onSelect }) {
  if (batches.length === 0) return <p className="muted">Файлів ще не завантажували.</p>;
  return (
    <div className="table-wrap">
      <table className="table batches">
        <thead>
          <tr>
            <th className="num">№</th>
            <th>Файл</th>
            <th>Статус</th>
            <th className="num">Потоків</th>
            <th className="num">Аномалій</th>
            <th className="num">Автоматизація</th>
            <th>Створено</th>
            <th>Завершено</th>
          </tr>
        </thead>
        <tbody>
          {batches.map((batch) => (
            <tr key={batch.id} className={String(batch.id) === String(selectedId) ? "selected" : ""}>
              <td className="num">
                <button type="button" className="link-btn" onClick={() => onSelect(batch.id)} aria-label={`Відкрити завдання ${batch.id}`}>
                  {batch.id}
                </button>
              </td>
              <td className="break">{batch.filename}</td>
              <td>
                <span className={`verdict verdict-${batchStatusTone(batch.status)}`}>{batchStatusLabel(batch.status)}</span>
              </td>
              <td className="num">{formatCount(batch.total_records)}</td>
              <td className="num">{batch.status === "done" ? formatCount(batch.anomalies_count) : "—"}</td>
              <td className="num">{batch.status === "done" ? formatScore(batch.automation_rate) : "—"}</td>
              <td>{formatDateTime(batch.created_at)}</td>
              <td>{batch.finished_at ? formatDateTime(batch.finished_at) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
