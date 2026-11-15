// Мінімальний маршрутизатор на History API: без зовнішніх залежностей.
// Логіка зіставлення шляхів лежить у match.js, тут лише зв'язок із React та браузером.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { isActivePath } from "./match.js";

const RouterContext = createContext(null);

function readLocation() {
  return { pathname: window.location.pathname, search: window.location.search };
}

export function Router({ children }) {
  const [location, setLocation] = useState(readLocation);

  useEffect(() => {
    const onPopState = () => setLocation(readLocation());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navigate = useCallback((to, { replace = false } = {}) => {
    const url = new URL(to, window.location.origin);
    const target = `${url.pathname}${url.search}${url.hash}`;
    if (replace) window.history.replaceState(null, "", target);
    else window.history.pushState(null, "", target);
    setLocation(readLocation());
  }, []);

  const value = useMemo(() => ({ location, navigate }), [location, navigate]);
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

function useRouter() {
  const context = useContext(RouterContext);
  if (!context) throw new Error("Компонент потрібно розміщувати всередині <Router>");
  return context;
}

export const useLocation = () => useRouter().location;
export const useNavigate = () => useRouter().navigate;

export function Link({ to, onClick, children, ...rest }) {
  const navigate = useNavigate();
  const handleClick = (event) => {
    onClick?.(event);
    const modified = event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
    if (event.defaultPrevented || event.button !== 0 || modified) return; // нова вкладка тощо: за браузером
    event.preventDefault();
    navigate(to);
  };
  return (
    <a href={to} onClick={handleClick} {...rest}>
      {children}
    </a>
  );
}

export function NavLink({ to, className = "", activeClassName = "active", ...rest }) {
  const { pathname } = useLocation();
  const active = isActivePath(to, pathname);
  return (
    <Link
      to={to}
      className={active ? `${className} ${activeClassName}`.trim() : className}
      aria-current={active ? "page" : undefined}
      {...rest}
    />
  );
}

export function Redirect({ to }) {
  const navigate = useNavigate();
  useEffect(() => {
    navigate(to, { replace: true });
  }, [navigate, to]);
  return null;
}
