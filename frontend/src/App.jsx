import { useEffect } from "react";
import { useAuth } from "./auth/AuthContext.jsx";
import Layout from "./components/Layout.jsx";
import ForbiddenPage from "./pages/ForbiddenPage.jsx";
import { PAGES } from "./pages/index.js";
import LoginPage from "./pages/LoginPage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";
import { normalizePath } from "./router/match.js";
import { Redirect, useLocation } from "./router/Router.jsx";
import { canAccess, loginUrl, resolveRoute, safeNext } from "./routes.js";

const APP_TITLE = "Cybersecurity AI";

function useDocumentTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · ${APP_TITLE}` : APP_TITLE;
  }, [title]);
}

export default function App() {
  const { status, user } = useAuth();
  const { pathname, search } = useLocation();

  const onLoginPage = normalizePath(pathname) === "/login";
  const match = user && !onLoginPage ? resolveRoute(pathname) : null;
  useDocumentTitle(onLoginPage || !user ? "Вхід" : (match?.route.label ?? "Не знайдено"));

  if (status === "loading") return <p className="splash">Завантаження…</p>;

  if (onLoginPage) {
    if (user) return <Redirect to={safeNext(new URLSearchParams(search).get("next"))} />;
    return <LoginPage />;
  }
  if (!user) return <Redirect to={loginUrl(pathname, search)} />;

  let content;
  if (!match) {
    content = <NotFoundPage />;
  } else if (!canAccess(match.route, user)) {
    content = <ForbiddenPage />;
  } else {
    const Page = PAGES[match.route.id];
    content = <Page route={match.route} params={match.params} />;
  }
  return <Layout>{content}</Layout>;
}
