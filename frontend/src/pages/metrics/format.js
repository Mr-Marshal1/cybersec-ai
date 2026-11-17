// Чиста логіка сторінки «Метрики»: підготовка даних GET /metrics/summary до показу. Без React, тому тестується через node --test.
import { formatScore } from "../check/format.js";

// Порядок рядків природний, а не за розміром: це етапи процесу / рівні важливості, їх читають згори вниз
export const STATUS_ORDER = ["new", "scored", "auto_logged", "needs_review", "confirmed", "false_positive", "resolved"];
export const SEVERITY_ORDER = ["critical", "high", "medium", "low"];
export const VERDICT_ORDER = ["legitimate", "suspicious", "phishing"];
export const BATCH_ORDER = ["queued", "processing", "done", "failed"];

export const BATCH_LABELS = {
  queued: "У черзі",
  processing: "Обробляється",
  done: "Завершено",
  failed: "З помилкою",
};

const NBSP = " ";

// 12345 → "12 345" (нерозривний пробіл; не залежить від локалі середовища)
export function formatCount(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return String(Math.round(value)).replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
}

// 125 → "2 хв 5 с", 7500 → "2 год 5 хв"; нульові розряди не показуємо
export function formatDuration(seconds) {
  if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return "—";
  const total = Math.round(seconds);
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const parts = days
    ? [[days, "д"], [hours, "год"]]
    : hours
      ? [[hours, "год"], [minutes, "хв"]]
      : minutes
        ? [[minutes, "хв"], [secs, "с"]]
        : [[secs, "с"]];
  const shown = parts.filter(([value], index) => value > 0 || index === 0);
  return shown.map(([value, unit]) => `${value} ${unit}`).join(" ");
}

// Частка частини в цілому; null, якщо цілого немає (показник неможливо обчислити)
export function shareOf(value, total) {
  if (!total) return null;
  return value / total;
}

/**
 * Рядки горизонтальної стовпчастої діаграми з об'єкта {ключ: кількість}.
 * share: частка від усіх (підпис), width: довжина стовпчика відносно найбільшого (0..1), щоб діаграма читалась і за малих значень.
 */
export function barRows(counts, order, labelOf) {
  const values = order.map((key) => Math.max(0, Number(counts?.[key]) || 0));
  const total = values.reduce((sum, value) => sum + value, 0);
  const max = Math.max(0, ...values);
  return order.map((key, index) => ({
    key,
    label: labelOf(key),
    value: values[index],
    share: shareOf(values[index], total),
    width: max ? values[index] / max : 0,
  }));
}

// Тонка секційна смуга «ціле з частин»: лише частини, що мають ненульову ширину, у вигляді відсотків
export function segmentWidths(parts) {
  const total = parts.reduce((sum, part) => sum + Math.max(0, part.value), 0);
  return parts
    .filter((part) => part.value > 0 && total > 0)
    .map((part) => ({ ...part, percent: (part.value / total) * 100 }));
}

const noData = "Даних ще немає";

/**
 * Показники-«плитки» для верхнього ряду. Кожна: { id, label, value, hint }.
 * value вже відформатоване; "—" означає, що показник ще неможливо обчислити (знаменник 0).
 */
export function kpiTiles(summary) {
  const { flows, checks, review } = summary;
  return [
    {
      id: "flows",
      label: "Автоматизація потоків",
      value: formatScore(flows.automation_rate),
      hint:
        flows.total > 0
          ? `${formatCount(flows.auto_completed)} із ${formatCount(flows.total)} потоків завершено без людини`
          : "Потоків ще не оцінено",
    },
    {
      id: "checks",
      label: "Автоматизація перевірок фішингу",
      value: formatScore(checks.automation_rate),
      hint:
        checks.total > 0
          ? `${formatCount(checks.auto_completed)} із ${formatCount(checks.total)} перевірок без сповіщення`
          : "Перевірок ще не було",
    },
    {
      id: "pending",
      label: "Очікують рішення",
      value: formatCount(review.pending),
      hint: "сповіщень у черзі аналітика",
    },
    {
      id: "override",
      label: "Частка відхилень (override rate)",
      value: formatScore(review.override_rate),
      hint:
        review.decided > 0
          ? `${formatCount(review.false_positive)} хибних із ${formatCount(review.decided)} рішень`
          : "Рішень ще немає",
    },
    {
      id: "mttd",
      label: "Середній час до рішення",
      value: formatDuration(review.mean_time_to_decision_seconds),
      hint: review.decided > 0 ? "від створення сповіщення до рішення" : "Рішень ще немає",
    },
  ];
}

// Для таблиці «відхилення за важливістю»: рядки з готовими підписами
export function severityRows(items, labelOf) {
  const byKey = new Map((items ?? []).map((item) => [item.severity, item]));
  return SEVERITY_ORDER.map((key) => {
    const item = byKey.get(key) ?? { decided: 0, false_positive: 0, override_rate: null };
    return {
      key,
      label: labelOf(key),
      decided: item.decided,
      falsePositive: item.false_positive,
      overrideRate: item.override_rate,
    };
  });
}

// Чи є в системі хоч якісь дані: інакше замість нулів показуємо пояснення
export function isEmptySummary(summary) {
  return summary.flows.total + summary.checks.total + summary.alerts.total === 0;
}

export const NO_DATA = noData;
