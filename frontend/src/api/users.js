// Керування користувачами (лише адміністратор)
import { apiRequest } from "./client.js";

export function listUsers(signal) {
  return apiRequest("/users", { signal });
}

// body: { email, full_name, password, role }
export function createUser(body) {
  return apiRequest("/users", { method: "POST", body });
}

// patch: { role? , is_active? }
export function updateUser(id, patch) {
  return apiRequest(`/users/${id}`, { method: "PATCH", body: patch });
}
