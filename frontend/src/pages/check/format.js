// Чиста логіка сторінки перевірки (без React): валідація, формати, зони. Покрита тестами node --test.

// Обмеження збігаються з backend (app/schemas/phishing.py)
export const URL_MAX = 2048;
export const EMAIL_MAX = 20000;

export const MODES = {
  url: { label: "Посилання (URL)" },
  email: { label: "Текст листа" },
};

export const VERDICTS = {
  legitimate: { label: "Ознак фішингу не виявлено", short: "Легітимне", tone: "ok" },
  suspicious: { label: "Підозріло: потрібна перевірка аналітика", short: "Підозріле", tone: "warn" },
  phishing: { label: "Високий ризик фішингу", short: "Фішинг", tone: "bad" },
};

export function verdictInfo(verdict) {
  return VERDICTS[verdict] ?? { label: "Вердикт невідомий", short: "Невідомо", tone: "muted" };
}

// Перевірка до надсилання: ті самі правила, що й на backend, але з поясненням українською
export function validateCheckInput(mode, value) {
  const text = (value ?? "").trim();
  if (mode === "url") {
    if (!text) return "Введіть посилання.";
    if (/\s/.test(text)) return "Посилання не може містити пробілів.";
    if (text.length > URL_MAX) return `Посилання задовге: максимум ${URL_MAX} символів.`;
    return null;
  }
  if (!text) return "Вставте текст листа.";
  if (text.length > EMAIL_MAX) return `Текст листа задовгий: максимум ${EMAIL_MAX.toLocaleString("uk-UA")} символів.`;
  return null;
}

export function buildCheckPayload(mode, value) {
  const text = value.trim();
  return mode === "url" ? { url: text } : { email_text: text };
}

// 0.2424 → "24,2%"
export function formatScore(score) {
  if (typeof score !== "number" || Number.isNaN(score)) return "—";
  return `${(score * 100).toFixed(1).replace(".", ",")}%`;
}

// Вага правила 0.6 → "60%"
export function formatWeight(weight) {
  return `${Math.round(weight * 100)}%`;
}

export function formatDateTime(iso, timeZone) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("uk-UA", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone,
  }).format(date);
}

export function truncate(text, max) {
  if (!text || text.length <= max) return text ?? "";
  return `${text.slice(0, max - 1).trimEnd()}…`;
}

// Що показати в історії як «предмет» перевірки
export function historySubject(item, max = 70) {
  if (item.input_type === "email_text") return `Лист: ${truncate((item.email_excerpt ?? "").replace(/\s+/g, " "), max)}`;
  return truncate(item.url ?? "", max);
}

// Позиції на шкалі: зелена зона [0, low), жовта [low, high), червона [high, 1]
export function zoneSegments(thresholds) {
  if (!thresholds) return null;
  const low = clamp01(thresholds.low);
  const high = Math.max(low, clamp01(thresholds.high));
  return [
    { zone: "auto", from: 0, to: low },
    { zone: "review", from: low, to: high },
    { zone: "critical", from: high, to: 1 },
  ];
}

export function clamp01(value) {
  if (typeof value !== "number" || Number.isNaN(value)) return 0;
  return Math.min(1, Math.max(0, value));
}

export const ZONE_LABELS = {
  auto: "автоматично",
  review: "на перевірку аналітика",
  critical: "критично",
};

export function zoneOf(score, thresholds) {
  if (!thresholds || typeof score !== "number") return null;
  if (score < thresholds.low) return "auto";
  if (score < thresholds.high) return "review";
  return "critical";
}

// Пагінація історії: 1–10 з 23
export function pageInfo(total, offset, limit) {
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + limit, total);
  return {
    from,
    to,
    hasPrev: offset > 0,
    hasNext: offset + limit < total,
    prevOffset: Math.max(0, offset - limit),
    nextOffset: offset + limit,
  };
}
