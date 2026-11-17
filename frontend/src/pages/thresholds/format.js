// Чиста логіка сторінки «Пороги»: розбір і перевірка введених значень, порівняння розподілу за зонами до й після зміни.
import { formatDateTime, formatScore, ZONE_LABELS } from "../check/format.js";

export const MODULE_ORDER = ["traffic", "phishing"];
export const COMMENT_MAX = 500;
export const MAX_DECIMALS = 4;

// Підказка для користувача: що означає кожен поріг
export const HELP = {
  low: "Оцінки нижче цього порога завершуються автоматично, сповіщення не створюється.",
  high: "Від цього порога сповіщення критичне: дію підтверджує лише людина.",
};

// "0,215" або "0.215" → 0.215; порожнє або не число → NaN
export function parseThreshold(text) {
  const normalized = String(text ?? "").trim().replace(",", ".");
  if (!/^\d*\.?\d+$|^\d+\.$/.test(normalized)) return Number.NaN;
  return Number(normalized);
}

// 0.215 → "0,215": у полі вводу українська кома
export function toInputValue(value) {
  return typeof value === "number" ? String(value).replace(".", ",") : "";
}

function decimals(text) {
  const normalized = String(text).trim().replace(",", ".");
  const fraction = normalized.split(".")[1] ?? "";
  return fraction.length;
}

/**
 * Перевірка введених порогів. Правила ті самі, що на backend: 0 ≤ low < high ≤ 1.
 * Повертає { low, high, error, changed }: error — текст або null, changed — чи відрізняються від поточних.
 */
export function validateThresholds(lowText, highText, current) {
  const low = parseThreshold(lowText);
  const high = parseThreshold(highText);
  const base = { low, high, changed: false };
  if (String(lowText ?? "").trim() === "" || String(highText ?? "").trim() === "") {
    return { ...base, error: "Вкажіть обидва пороги." };
  }
  if (Number.isNaN(low) || Number.isNaN(high)) {
    return { ...base, error: "Пороги мають бути числами від 0 до 1, наприклад 0,25." };
  }
  if (low < 0 || low > 1 || high < 0 || high > 1) {
    return { ...base, error: "Кожен поріг має бути в межах від 0 до 1." };
  }
  if (decimals(lowText) > MAX_DECIMALS || decimals(highText) > MAX_DECIMALS) {
    return { ...base, error: `Не більше ${MAX_DECIMALS} знаків після коми.` };
  }
  if (!(low < high)) {
    return { ...base, error: "Нижній поріг має бути меншим за верхній." };
  }
  const changed = !current || low !== current.low || high !== current.high;
  return { low, high, changed, error: null };
}

export function validateComment(comment) {
  if ((comment ?? "").trim().length > COMMENT_MAX) return `Причина задовга: максимум ${COMMENT_MAX} символів.`;
  return null;
}

// Тіло PUT: порожня причина не надсилається
export function thresholdsBody(low, high, comment) {
  const text = (comment ?? "").trim();
  return text ? { low, high, comment: text } : { low, high };
}

// Коли й ким змінено пороги востаннє
export function describeUpdated(row) {
  if (!row.updated_at) return "Не змінювалися вручну";
  const who = row.updated_by != null ? `, користувач №${row.updated_by}` : "";
  return `${formatDateTime(row.updated_at)}${who}`;
}

// +12 / −5 / 0 (справжній мінус, не дефіс)
export function formatDelta(value) {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  if (value > 0) return `+${value}`;
  if (value < 0) return `−${Math.abs(value)}`;
  return "0";
}

const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * Порівняння розподілу збережених оцінок за зонами «зараз» і «після зміни».
 * now / after — відповіді preview ({scored, auto, review, critical, automation_rate}); after може бути null.
 */
export function compareZones(now, after) {
  const zones = ["auto", "review", "critical"];
  const rows = zones.map((zone) => ({
    zone,
    label: capitalize(ZONE_LABELS[zone]),
    now: now?.[zone] ?? null,
    nowShare: now && now.scored ? now[zone] / now.scored : null,
    after: after?.[zone] ?? null,
    afterShare: after && after.scored ? after[zone] / after.scored : null,
    delta: now && after ? after[zone] - now[zone] : null,
  }));
  return {
    rows,
    scored: now?.scored ?? after?.scored ?? 0,
    automation: { now: now?.automation_rate ?? null, after: after?.automation_rate ?? null },
  };
}

// Підпис пари порогів: «19,3% / 38,6%»
export function formatPair(low, high) {
  return `${formatScore(low)} / ${formatScore(high)}`;
}
