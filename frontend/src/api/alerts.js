// Ендпоінти сповіщень (доступні аналітику й адміністратору)
import { apiRequest } from "./client.js";

// query: { status, module, severity, limit, offset }; повертає { total, items }
export function listAlerts(query, signal) {
  return apiRequest("/alerts", { query, signal });
}

export function getAlert(id, signal) {
  return apiRequest(`/alerts/${id}`, { signal });
}

// body: { decision: "confirmed" | "false_positive", comment? }
export function decideAlert(id, body) {
  return apiRequest(`/alerts/${id}/decision`, { method: "POST", body });
}

// body: { comment? } або {}
export function resolveAlert(id, body = {}) {
  return apiRequest(`/alerts/${id}/resolve`, { method: "POST", body });
}
