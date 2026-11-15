import { Link } from "../router/Router.jsx";

export default function ForbiddenPage() {
  return (
    <section className="card">
      <h1>Недостатньо прав</h1>
      <p>Ваша роль не має доступу до цього розділу.</p>
      <Link to="/" className="btn btn-primary">
        На головну
      </Link>
    </section>
  );
}
