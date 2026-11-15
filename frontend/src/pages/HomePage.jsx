import { useEffect, useState } from "react";
import { apiRequest } from "../api/client.js";
import { useAuth } from "../auth/AuthContext.jsx";
import { roleLabel } from "../auth/roles.js";
import { Link } from "../router/Router.jsx";
import { navItemsFor } from "../routes.js";

function SystemStatus() {
  const [state, setState] = useState({ loading: true });

  useEffect(() => {
    let cancelled = false;
    apiRequest("/health", { auth: false })
      .then((body) => !cancelled && setState({ body }))
      .catch((error) => !cancelled && setState({ error }));
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.loading) return <p className="muted">Перевіряю стан системи…</p>;
  if (state.error) return <p className="alert alert-error">{state.error.message}</p>;
  const ok = state.body.status === "ok" && state.body.database === "ok";
  return (
    <ul className="status-list">
      <li>
        Backend: <strong>{state.body.status}</strong>
      </li>
      <li>
        База даних: <strong>{state.body.database}</strong>
      </li>
      <li>
        <span className={`dot ${ok ? "dot-ok" : "dot-bad"}`} aria-hidden="true" />
        {ok ? "Система працює" : "Є проблеми зі зв'язком"}
      </li>
    </ul>
  );
}

export default function HomePage() {
  const { user } = useAuth();
  const shortcuts = navItemsFor(user).filter((item) => item.description);

  return (
    <>
      <h1>Вітаємо, {user.full_name}</h1>
      <p className="muted">
        Ваша роль: <strong>{roleLabel(user.role)}</strong>
      </p>

      <section className="card">
        <h2>Стан системи</h2>
        <SystemStatus />
      </section>

      <section>
        <h2>Доступні розділи</h2>
        <div className="grid">
          {shortcuts.map((item) => (
            <Link key={item.id} to={item.path} className="card card-link">
              <strong>{item.label}</strong>
              <span className="muted">{item.description}</span>
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
