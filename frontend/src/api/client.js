// Клієнт REST API: єдине місце, де фронтенд звертається до backend (контракт описано в /docs).
import { loadToken } from "../auth/storage.js";

export const API_BASE = "/api/v1";

// Помилка у форматі, який повертає backend: { code, message, details }
export class ApiError extends Error {
  constructor({ status, code, message, details = null }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let unauthorizedHandler = null;

// Викликається, коли захищений запит повернув 401 (токен прострочений або недійсний)
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function buildUrl(path, query) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    const values = Array.isArray(value) ? value : [value];
    for (const item of values) {
      if (item === undefined || item === null || item === "") continue;
      params.append(key, String(item));
    }
  }
  const qs = params.toString();
  return `${API_BASE}${path}${qs ? `?${qs}` : ""}`;
}

async function readJson(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function toApiError(status, data) {
  if (data && typeof data.code === "string" && typeof data.message === "string") {
    return new ApiError({ status, code: data.code, message: data.message, details: data.details ?? null });
  }
  const message = [502, 503, 504].includes(status)
    ? "Сервер тимчасово недоступний. Спробуйте пізніше."
    : `Помилка сервера (HTTP ${status})`;
  return new ApiError({ status, code: `http_${status}`, message });
}

/**
 * Запит до API з підсумком { data, status }. Опції: method, body (JSON), form (application/x-www-form-urlencoded),
 * multipart (FormData: заголовок Content-Type виставляє браузер разом із межею частин), headers (додаткові заголовки),
 * query, auth (за замовчуванням true), signal.
 */
export async function apiRequestFull(
  path,
  { method = "GET", body, form, multipart, headers: extraHeaders, query, auth = true, signal } = {},
) {
  const headers = { Accept: "application/json", ...extraHeaders };
  let payload;
  if (multipart) {
    payload = multipart;
  } else if (form) {
    headers["Content-Type"] = "application/x-www-form-urlencoded";
    payload = new URLSearchParams(form).toString();
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (auth) {
    const token = loadToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(buildUrl(path, query), { method, headers, body: payload, signal });
  } catch (error) {
    if (error?.name === "AbortError") throw error;
    throw new ApiError({
      status: 0,
      code: "network_error",
      message: "Немає зв'язку із сервером. Перевірте, що backend запущено.",
    });
  }

  const data = await readJson(response);
  if (response.ok) return { data, status: response.status };

  const error = toApiError(response.status, data);
  if (response.status === 401 && auth && unauthorizedHandler) unauthorizedHandler(error);
  throw error;
}

// Те саме, але повертає лише розібране JSON-тіло (або null для порожньої відповіді)
export async function apiRequest(path, options) {
  return (await apiRequestFull(path, options)).data;
}
