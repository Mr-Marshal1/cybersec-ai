// Ролі системи (збігаються з backend: admin / analyst / user) і перевірка доступу.
export const ROLES = { ADMIN: "admin", ANALYST: "analyst", USER: "user" };

export const ROLE_LABELS = {
  admin: "Адміністратор",
  analyst: "Аналітик безпеки",
  user: "Користувач",
};

export const STAFF = [ROLES.ANALYST, ROLES.ADMIN];

export function hasRole(user, roles) {
  return Boolean(user) && roles.includes(user.role);
}

export function roleLabel(role) {
  return ROLE_LABELS[role] ?? role;
}
