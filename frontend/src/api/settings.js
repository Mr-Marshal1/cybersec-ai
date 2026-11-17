// Пороги Decision Engine (читання доступне аналітику й адміністратору)
import { apiRequest } from "./client.js";

export function getThresholds(signal) {
  return apiRequest("/settings/thresholds", { signal });
}

// Як збережені оцінки модуля розподілилися б за зонами. Без low/high береться поточний стан
export function previewThresholds(module, thresholds, signal) {
  return apiRequest(`/settings/thresholds/${module}/preview`, { query: thresholds, signal });
}

// Лише адміністратор. body: { low, high, comment? }
export function updateThresholds(module, body) {
  return apiRequest(`/settings/thresholds/${module}`, { method: "PUT", body });
}
