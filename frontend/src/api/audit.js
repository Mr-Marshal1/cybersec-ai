// Журнал аудиту (лише адміністратор). query: { action, entity_type, entity_id, actor_id, limit, offset }
import { apiRequest } from "./client.js";

export function listAuditLog(query, signal) {
  return apiRequest("/audit-log", { query, signal });
}
