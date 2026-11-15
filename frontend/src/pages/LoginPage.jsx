import { useState } from "react";
import { useAuth } from "../auth/AuthContext.jsx";

export default function LoginPage() {
  const { login, notice } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [pending, setPending] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      await login(email, password);
      // Перехід далі виконує App: після входу він бачить користувача на сторінці /login
    } catch (err) {
      setError(err.status === 422 ? "Перевірте введені дані." : err.message);
      setPending(false);
    }
  };

  return (
    <div className="login-page">
      <form className="card login-card" onSubmit={handleSubmit} noValidate>
        <h1>Вхід до системи</h1>
        <p className="muted">ІС кібербезпеки з AI: аномалії в трафіку та фішинг</p>

        {notice && !error && (
          <p className="alert alert-info" role="status">
            {notice}
          </p>
        )}
        {error && (
          <p className="alert alert-error" role="alert">
            {error}
          </p>
        )}

        <label className="field">
          <span>Email</span>
          <input
            type="email"
            name="email"
            autoComplete="username"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            autoFocus
          />
        </label>
        <label className="field">
          <span>Пароль</span>
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>

        <button type="submit" className="btn btn-primary" disabled={pending || !email || !password}>
          {pending ? "Вхід…" : "Увійти"}
        </button>
        <p className="muted small">Облікові записи створює адміністратор: публічної реєстрації немає.</p>
      </form>
    </div>
  );
}
