// Єдина таблиця маршрутів: з неї будуються меню, перевірка ролей і сторінки.
// roles: null — будь-який авторизований користувач; інакше перелік дозволених ролей.
import { ROLES, STAFF, hasRole } from "./auth/roles.js";
import { matchPath, normalizePath } from "./router/match.js";

export const ROUTES = [
  { id: "home", path: "/", label: "Огляд", roles: null, nav: true },
  {
    id: "check",
    path: "/check",
    label: "Перевірка URL / листа",
    description: "Перевірити посилання або текст листа на ознаки фішингу",
    roles: null,
    nav: true,
    part: "12.2",
  },
  {
    id: "alerts",
    path: "/alerts",
    label: "Сповіщення",
    description: "Черга сповіщень та рішення аналітика",
    roles: STAFF,
    nav: true,
    part: "12.3",
  },
  { id: "alert", path: "/alerts/:id", label: "Сповіщення", roles: STAFF, nav: false, part: "12.3" },
  {
    id: "metrics",
    path: "/metrics",
    label: "Метрики",
    description: "Автоматизація, зони рішень, якість системи",
    roles: STAFF,
    nav: true,
    part: "12.4",
  },
  {
    id: "traffic",
    path: "/traffic",
    label: "Аналіз трафіку",
    description: "Завантаження файлу з мережевим трафіком",
    roles: STAFF,
    nav: true,
    part: "12.5б",
  },
  {
    id: "thresholds",
    path: "/thresholds",
    label: "Пороги",
    description: "Пороги Decision Engine та їх вплив",
    roles: STAFF,
    nav: true,
    part: "12.5а",
  },
  {
    id: "audit",
    path: "/audit",
    label: "Журнал аудиту",
    description: "Хто і що змінював у системі",
    roles: [ROLES.ADMIN],
    nav: true,
    part: "12.5а",
  },
  {
    id: "users",
    path: "/users",
    label: "Користувачі",
    description: "Облікові записи та ролі",
    roles: [ROLES.ADMIN],
    nav: true,
    part: "12.5а",
  },
];

export function resolveRoute(pathname) {
  for (const route of ROUTES) {
    const params = matchPath(route.path, pathname);
    if (params) return { route, params };
  }
  return null;
}

export function canAccess(route, user) {
  if (!user) return false;
  return route.roles === null || hasRole(user, route.roles);
}

export function navItemsFor(user) {
  return ROUTES.filter((route) => route.nav && canAccess(route, user));
}

// Після входу повертаємо користувача лише на внутрішню адресу (захист від open redirect)
export function safeNext(value) {
  if (typeof value !== "string" || !value.startsWith("/")) return "/";
  if (value.startsWith("//") || value.startsWith("/\\")) return "/";
  if (normalizePath(value.split("?")[0]) === "/login") return "/";
  return value;
}

export function loginUrl(pathname, search = "") {
  const target = `${pathname}${search}`;
  if (target === "/" || target === "") return "/login";
  return `/login?next=${encodeURIComponent(target)}`;
}
