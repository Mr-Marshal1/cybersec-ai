// Чиста логіка сторінки «Журнал аудиту»: підписи дій, фільтри в адресі, короткий опис запису.
import { roleLabel } from "../../auth/roles.js";
import { decisionLabel, moduleLabel, statusInfo } from "../alerts/format.js";
import { formatScore, verdictInfo } from "../check/format.js";

export const PAGE_SIZE = 25;

// Дії, які пише backend (services/*, api/*): код → підпис
const ACTIONS = {
  "auth.login": "Вхід у систему",
  "auth.login_failed": "Невдалий вхід",
  "alert.decision": "Рішення за сповіщенням",
  "alert.resolve": "Закриття сповіщення",
  "phishing.check": "Перевірка на фішинг",
  "traffic.batch_create": "Завантажено файл трафіку",
  "traffic.batch_done": "Обробку трафіку завершено",
  "traffic.batch_failed": "Обробка трафіку не вдалася",
  "threshold.update": "Зміна порогів",
  "user.create": "Створення користувача",
  "user.update": "Зміна користувача",
  "model.register": "Реєстрація моделі",
};

const ENTITIES = {
  alert: "Сповіщення",
  user: "Користувач",
  traffic_batch: "Завдання обробки трафіку",
  phishing_check: "Перевірка фішингу",
  detection_threshold: "Пороги",
  ml_model: "Модель",
};

export const ACTION_OPTIONS = [["", "Усі дії"], ...Object.entries(ACTIONS)];
export const ENTITY_OPTIONS = [["", "Усі об'єкти"], ...Object.entries(ENTITIES)];

export const actionLabel = (code) => ACTIONS[code] ?? code ?? "—";
export const entityLabel = (code) => ENTITIES[code] ?? code ?? "—";

// ---- Фільтри в адресі: /audit?action=threshold.update&entity_type=detection_threshold&page=2 ----

function pick(params, name, options) {
  const value = params.get(name);
  return options.some(([allowed]) => allowed === value) ? value : "";
}

export function parseAuditFilters(search) {
  const params = new URLSearchParams(search);
  const rawPage = params.get("page") ?? "1";
  const page = /^\d+$/.test(rawPage) ? Number(rawPage) : 1;
  return {
    action: pick(params, "action", ACTION_OPTIONS),
    entity_type: pick(params, "entity_type", ENTITY_OPTIONS),
    page: Math.max(1, page),
  };
}

export function auditFiltersToSearch(filters) {
  const params = new URLSearchParams();
  if (filters.action) params.set("action", filters.action);
  if (filters.entity_type) params.set("entity_type", filters.entity_type);
  if (filters.page > 1) params.set("page", String(filters.page));
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function auditQuery(filters) {
  return {
    action: filters.action || undefined,
    entity_type: filters.entity_type || undefined,
    limit: PAGE_SIZE,
    offset: (filters.page - 1) * PAGE_SIZE,
  };
}

// ---- Показ запису ----

// Хто виконав: email, номер користувача (якщо email уже невідомий) або система
export function actorLabel(entry) {
  if (entry.actor_email) return entry.actor_email;
  if (entry.actor_id != null) return `користувач №${entry.actor_id}`;
  return "Система або невідомий користувач";
}

export function entityRef(entry) {
  const name = entityLabel(entry.entity_type);
  return entry.entity_id != null ? `${name} №${entry.entity_id}` : name;
}

const pair = (value) => (value ? `${formatScore(value.low)} / ${formatScore(value.high)}` : "—");

const text = (value) => (value == null || value === "" ? null : String(value));

/**
 * Короткий опис запису людською мовою за його деталями. Незнайома дія або порожні деталі дають порожній рядок
 * (повний JSON завжди доступний окремо). Ніколи не показує пароль: backend його в деталі не пише.
 */
export function describeEntry(entry) {
  const d = entry.details ?? {};
  const parts = [];
  switch (entry.action) {
    case "threshold.update":
      if (d.module && d.new) parts.push(`${moduleLabel(d.module)}: ${pair(d.previous)} → ${pair(d.new)}`);
      if (text(d.comment)) parts.push(`причина: «${d.comment}»`);
      break;
    case "alert.decision":
      if (d.decision) parts.push(decisionLabel(d.decision));
      if (d.previous_status) parts.push(`було: ${statusInfo(d.previous_status).label}`);
      if (typeof d.score === "number") parts.push(`оцінка ${formatScore(d.score)}`);
      if (d.has_comment) parts.push("з коментарем");
      break;
    case "alert.resolve":
      parts.push("Закрито");
      if (d.previous_status) parts.push(`було: ${statusInfo(d.previous_status).label}`);
      if (text(d.comment)) parts.push(`коментар: «${d.comment}»`);
      break;
    case "phishing.check":
      if (d.verdict) parts.push(verdictInfo(d.verdict).short);
      if (typeof d.score === "number") parts.push(`оцінка ${formatScore(d.score)}`);
      if (d.alert_id != null) parts.push(`сповіщення №${d.alert_id}`);
      break;
    case "traffic.batch_create":
      if (text(d.filename)) parts.push(`файл ${d.filename}`);
      break;
    case "traffic.batch_done":
      if (d.total != null) parts.push(`оцінено потоків: ${d.total}`);
      if (d.alerts != null) parts.push(`сповіщень: ${d.alerts}`);
      break;
    case "traffic.batch_failed":
      if (text(d.error)) parts.push(d.error);
      break;
    case "user.create":
      if (text(d.email)) parts.push(d.email);
      if (d.role) parts.push(`роль: ${roleLabel(d.role)}`);
      break;
    case "user.update":
      if (d.role) parts.push(`роль: ${roleLabel(d.role)}`);
      if (typeof d.is_active === "boolean") parts.push(d.is_active ? "акаунт активовано" : "акаунт деактивовано");
      break;
    case "auth.login_failed":
      if (text(d.email)) parts.push(`email: ${d.email}`);
      break;
    case "model.register":
      if (d.module) parts.push(moduleLabel(d.module));
      if (text(d.version)) parts.push(`версія ${d.version}`);
      break;
    default:
      break;
  }
  return parts.join(" · ");
}

// Повні деталі як форматований JSON; null, якщо їх немає
export function detailsJson(entry) {
  if (!entry.details || Object.keys(entry.details).length === 0) return null;
  return JSON.stringify(entry.details, null, 2);
}
