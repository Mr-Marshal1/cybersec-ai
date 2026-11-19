// Чиста логіка сторінки «Аналіз трафіку»: перевірка файлу перед завантаженням, стани завдання, опитування, історія.
import { BATCH_LABELS, formatDuration } from "../metrics/format.js";

// Межі збігаються з налаштуваннями backend (upload_max_bytes, traffic_batch_max_rows); остаточну перевірку робить сервер
export const UPLOAD_MAX_BYTES = 25 * 1024 * 1024;
export const MAX_ROWS = 100000;
export const HISTORY_LIMIT = 20;

const ACTIVE = ["queued", "processing"];
const TONES = { queued: "muted", processing: "info", done: "ok", failed: "bad" };

export const isActive = (status) => ACTIVE.includes(status);
export const isTerminal = (status) => status === "done" || status === "failed";
export const batchStatusLabel = (status) => BATCH_LABELS[status] ?? status ?? "—";
export const batchStatusTone = (status) => TONES[status] ?? "muted";

// 1536 → "1,5 КБ"; 5 242 880 → "5,0 МБ"
export function formatBytes(bytes) {
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${bytes} Б`;
  const decimal = (value) => value.toFixed(1).replace(".", ",");
  if (bytes < 1024 * 1024) return `${decimal(bytes / 1024)} КБ`;
  return `${decimal(bytes / (1024 * 1024))} МБ`;
}

// Перевірка файлу до надсилання: текст помилки або null
export function validateFile(file) {
  if (!file) return "Оберіть CSV-файл із мережевими потоками.";
  if (!/\.csv$/i.test(file.name ?? "")) return "Підтримуються лише файли у форматі .csv.";
  if (file.size === 0) return "Файл порожній.";
  if (file.size > UPLOAD_MAX_BYTES) {
    return `Файл завеликий: ${formatBytes(file.size)} (максимум ${formatBytes(UPLOAD_MAX_BYTES)}).`;
  }
  return null;
}

/**
 * Ключ ідемпотентності: один на вибраний файл. Повторне надсилання того самого файлу (наприклад, після втрати відповіді)
 * не створює дубль завдання. randomUUID є лише в безпечному контексті (HTTPS або localhost), тому є запасний варіант.
 */
export function newIdempotencyKey(cryptoObject = globalThis.crypto) {
  if (cryptoObject && typeof cryptoObject.randomUUID === "function") return cryptoObject.randomUUID();
  const part = () => Math.random().toString(36).slice(2, 10);
  return `${Date.now().toString(36)}-${part()}-${part()}`;
}

// Пауза перед наступним запитом статусу: 1 с, потім повільніше, але не рідше ніж раз на 3 с
export function pollDelay(attempt) {
  return Math.min(3000, 1000 + 500 * Math.max(0, attempt));
}

// ?batch=12 → "12"; будь-що інше → null
export function parseBatchParam(search) {
  const value = new URLSearchParams(search).get("batch");
  return value && /^\d{1,9}$/.test(value) ? value : null;
}

/**
 * Етапи завдання для індикатора: прийнято → обробка → завершено. Для помилки третій етап — «Помилка».
 * state: done | current | pending | failed
 */
export function batchSteps(status) {
  const labels = ["Прийнято", "Обробляється", status === "failed" ? "Помилка" : "Завершено"];
  const states = {
    queued: ["current", "pending", "pending"],
    processing: ["done", "current", "pending"],
    done: ["done", "done", "done"],
    failed: ["done", "done", "failed"],
  }[status];
  if (!states) return null;
  return labels.map((label, index) => ({ label, state: states[index] }));
}

// Підсумок завершеного завдання для показу
export function batchSummary(batch) {
  if (batch.status !== "done") return null;
  const alerts = Object.values(batch.alerts_by_severity ?? {}).reduce((sum, count) => sum + count, 0);
  return {
    total: batch.total_records,
    anomalies: batch.anomalies_count,
    normal: batch.total_records - batch.anomalies_count,
    alerts,
    automationRate: batch.automation_rate,
  };
}

// Скільки тривала обробка, у секундах; null, поки не завершено
export function batchDurationSeconds(batch) {
  if (!batch.finished_at) return null;
  const seconds = (Date.parse(batch.finished_at) - Date.parse(batch.created_at)) / 1000;
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : null;
}

export const batchDurationLabel = (batch) => formatDuration(batchDurationSeconds(batch));

// Оновлює завдання в історії за id або додає нове; найновіші зверху, довжина обмежена
export function mergeBatch(list, batch) {
  const rest = list.filter((item) => item.id !== batch.id);
  return [batch, ...rest].sort((a, b) => b.id - a.id).slice(0, HISTORY_LIMIT);
}

// Чи є в історії завдання, які ще виконуються (тоді список оновлюється сам)
export const hasActive = (list) => list.some((batch) => isActive(batch.status));
