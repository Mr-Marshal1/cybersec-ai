// Зведені метрики автоматизації та роботи аналітиків (аналітик і адміністратор)
import { apiRequest } from "./client.js";

export function getMetricsSummary(signal) {
  return apiRequest("/metrics/summary", { signal });
}
