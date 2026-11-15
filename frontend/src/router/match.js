// Чиста логіка маршрутизації (без React), тому перевіряється звичайними тестами.
export function normalizePath(path) {
  if (!path) return "/";
  const trimmed = path.length > 1 ? path.replace(/\/+$/, "") : path;
  return trimmed || "/";
}

// matchPath("/alerts/:id", "/alerts/42") → { id: "42" }; якщо шлях не підходить → null
export function matchPath(pattern, pathname) {
  const patternParts = normalizePath(pattern).split("/");
  const pathParts = normalizePath(pathname).split("/");
  if (patternParts.length !== pathParts.length) return null;

  const params = {};
  for (let i = 0; i < patternParts.length; i += 1) {
    if (patternParts[i].startsWith(":")) {
      let value;
      try {
        value = decodeURIComponent(pathParts[i]);
      } catch {
        return null;
      }
      if (!value) return null;
      params[patternParts[i].slice(1)] = value;
    } else if (patternParts[i] !== pathParts[i]) {
      return null;
    }
  }
  return params;
}

// Чи підсвічувати пункт меню: "/" лише точно, інші також для вкладених сторінок (/alerts/42)
export function isActivePath(to, pathname) {
  const target = normalizePath(to);
  const current = normalizePath(pathname);
  if (target === "/") return current === "/";
  return current === target || current.startsWith(`${target}/`);
}
