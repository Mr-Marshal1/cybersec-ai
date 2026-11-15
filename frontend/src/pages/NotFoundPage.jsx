import { Link } from "../router/Router.jsx";

export default function NotFoundPage() {
  return (
    <section className="card">
      <h1>Сторінку не знайдено</h1>
      <p>Такої адреси в застосунку немає.</p>
      <Link to="/" className="btn btn-primary">
        На головну
      </Link>
    </section>
  );
}
