// Пороги Decision Engine (читання доступне аналітику й адміністратору)
import { apiRequest } from "./client.js";

export function getThresholds(signal) {
  return apiRequest("/settings/thresholds", { signal });
}
