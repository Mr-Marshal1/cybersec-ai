import { useEffect, useState } from "react";

// Перша перевірка зв'язку frontend ↔ backend ↔ БД через контракт API (GET /api/v1/health)
export default function App() {
  const [state, setState] = useState({ loading: true });

  useEffect(() => {
    fetch("/api/v1/health")
      .then(async (res) => ({ httpStatus: res.status, body: await res.json() }))
      .then(({ httpStatus, body }) => setState({ loading: false, httpStatus, body }))
      .catch((error) => setState({ loading: false, error: String(error) }));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", maxWidth: 640, margin: "3rem auto" }}>
      <h1>Cybersecurity AI Platform</h1>
      <p>Крок 3: перевірка каркаса системи.</p>
      {state.loading && <p>Перевіряю з'єднання з backend…</p>}
      {state.error && <p style={{ color: "crimson" }}>Помилка: {state.error}</p>}
      {state.body && (
        <ul>
          <li>HTTP-статус API: {state.httpStatus}</li>
          <li>Backend: {state.body.status}</li>
          <li>База даних: {state.body.database}</li>
        </ul>
      )}
    </main>
  );
}
