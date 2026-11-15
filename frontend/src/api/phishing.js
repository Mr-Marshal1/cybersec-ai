// Ендпоінти перевірки фішингу (контракт: POST/GET /api/v1/phishing/checks)
import { apiRequest } from "./client.js";

// input: { url } або { email_text }: рівно одне поле
export function createCheck(input) {
  return apiRequest("/phishing/checks", { method: "POST", body: input });
}

// Повертає { total, items }. Користувач бачить свої перевірки, аналітик і адмін усі (визначає backend)
export function listChecks({ verdict, limit = 10, offset = 0, signal } = {}) {
  return apiRequest("/phishing/checks", { query: { verdict, limit, offset }, signal });
}
