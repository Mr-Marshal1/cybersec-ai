// Чиста логіка сторінок сповіщень (без React): фільтри в адресі, підписи, валідація рішення, стани.
// Покрита тестами node --test.

export const PAGE_SIZE = 20;
export const COMMENT_MAX = 1000;
export const DEFAULT_STATUS = "needs_review";

export const STATUS_OPTIONS = [
  ["needs_review", "Очікують рішення"],
  ["all", "Усі"],
  ["confirmed", "Підтверджені"],
  ["false_positive", "Хибні тривоги"],
  ["resolved", "Закриті"],
];
export const MODULE_OPTIONS = [
  ["", "Усі модулі"],
  ["traffic", "Трафік"],
  ["phishing", "Фішинг"],
];
export const SEVERITY_OPTIONS = [
  ["", "Будь-яка"],
  ["critical", "Критична"],
  ["high", "Висока"],
  ["medium", "Середня"],
  ["low", "Низька"],
];

const STATUSES = {
  new: { label: "Нове", tone: "muted" },
  scored: { label: "Оцінено", tone: "muted" },
  auto_logged: { label: "Записано автоматично", tone: "muted" },
  needs_review: { label: "Очікує рішення", tone: "warn" },
  confirmed: { label: "Підтверджено", tone: "bad" },
  false_positive: { label: "Хибна тривога", tone: "ok" },
  resolved: { label: "Закрито", tone: "muted" },
};
const SEVERITIES = {
  low: { label: "Низька", tone: "muted" },
  medium: { label: "Середня", tone: "info" },
  high: { label: "Висока", tone: "warn" },
  critical: { label: "Критична", tone: "bad" },
};
const MODULES = { traffic: "Трафік", phishing: "Фішинг" };
const DECISIONS = { confirmed: "Атаку підтверджено", false_positive: "Хибна тривога" };

export const statusInfo = (status) => STATUSES[status] ?? { label: status ?? "—", tone: "muted" };
export const severityInfo = (severity) => SEVERITIES[severity] ?? { label: severity ?? "—", tone: "muted" };
export const moduleLabel = (module) => MODULES[module] ?? module ?? "—";
export const decisionLabel = (decision) => DECISIONS[decision] ?? decision ?? "—";

// ---- Фільтри черги в адресі: /alerts?status=all&module=phishing&severity=critical&page=2 ----

function pick(params, name, options, fallback) {
  const value = params.get(name);
  return options.some(([allowed]) => allowed === value) ? value : fallback;
}

// Невідомі або зіпсовані значення замінюються типовими: адресу можна безпечно редагувати вручну
export function parseAlertFilters(search) {
  const params = new URLSearchParams(search);
  const rawPage = params.get("page") ?? "1";
  const page = /^\d+$/.test(rawPage) ? Number(rawPage) : 1;
  return {
    status: pick(params, "status", STATUS_OPTIONS, DEFAULT_STATUS),
    module: pick(params, "module", MODULE_OPTIONS, ""),
    severity: pick(params, "severity", SEVERITY_OPTIONS, ""),
    page: Math.max(1, page),
  };
}

// У адресу потрапляє лише те, що відрізняється від типового значення
export function filtersToSearch(filters) {
  const params = new URLSearchParams();
  if (filters.status !== DEFAULT_STATUS) params.set("status", filters.status);
  if (filters.module) params.set("module", filters.module);
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.page > 1) params.set("page", String(filters.page));
  const text = params.toString();
  return text ? `?${text}` : "";
}

// Параметри запиту до API: «Усі» (status=all) означає відсутність фільтра за статусом
export function alertsQuery(filters) {
  return {
    status: filters.status === "all" ? undefined : filters.status,
    module: filters.module || undefined,
    severity: filters.severity || undefined,
    limit: PAGE_SIZE,
    offset: (filters.page - 1) * PAGE_SIZE,
  };
}

// ---- Рішення аналітика ----

// Для критичного сповіщення (requires_approval) коментар обов'язковий: так само, як на backend
export function validateDecision(alert, comment) {
  const text = (comment ?? "").trim();
  if (alert.requires_approval && !text) return "Для критичного сповіщення потрібен коментар із обґрунтуванням рішення.";
  if (text.length > COMMENT_MAX) return `Коментар задовгий: максимум ${COMMENT_MAX} символів.`;
  return null;
}

export function decisionBody(decision, comment) {
  const text = (comment ?? "").trim();
  return text ? { decision, comment: text } : { decision };
}

export function resolveBody(comment) {
  const text = (comment ?? "").trim();
  return text ? { comment: text } : {};
}

export function validateResolveComment(comment) {
  return (comment ?? "").trim().length > COMMENT_MAX ? `Коментар задовгий: максимум ${COMMENT_MAX} символів.` : null;
}

// Етапи життєвого циклу для відображення (повний автомат стану описано на backend, workflow.py)
export function workflowSteps(status) {
  let index;
  if (status === "needs_review") index = 0;
  else if (status === "confirmed" || status === "false_positive") index = 1;
  else if (status === "resolved") index = 2;
  else return null; // new / scored / auto_logged: рішення людини не передбачене
  const labels = ["Очікує рішення", "Рішення ухвалено", "Закрито"];
  return labels.map((label, i) => ({
    label,
    state: status === "resolved" || i < index ? "done" : i === index ? "current" : "todo",
  }));
}

// ---- Дані джерела ----

export function formatFeatureValue(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "так" : "ні";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(4))).replace(".", ",");
  return String(value);
}

export function featureRows(features) {
  return Object.entries(features ?? {})
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([name, value]) => [name, formatFeatureValue(value)]);
}

// Пояснення фішингового сповіщення має ту саму форму, що й результат перевірки (check/CheckResult)
export function phishingView(alert) {
  const details = alert.check_details ?? {};
  const isEmail = alert.url == null && alert.email_excerpt != null;
  return {
    input_type: isEmail ? "email_text" : "url",
    url: alert.url,
    email_excerpt: alert.email_excerpt,
    urls: details.urls ?? [],
    text_signals: details.text_signals ?? [],
    text_score: details.text_score ?? null,
  };
}

export function thresholdsFor(alert, traffic) {
  if (alert.module === "phishing") return alert.check_details?.thresholds ?? null;
  return traffic ?? null;
}

// ---- Пам'ять про фільтри: «До черги» повертає на ті самі фільтри ----
let memorySearch = "";

export function rememberListSearch(search) {
  memorySearch = search;
  try {
    globalThis.sessionStorage?.setItem("cybersec.alerts.search", search);
  } catch {
    /* лишається лише в пам'яті сторінки */
  }
}

export function recallListSearch() {
  try {
    return globalThis.sessionStorage?.getItem("cybersec.alerts.search") ?? memorySearch;
  } catch {
    return memorySearch;
  }
}
