// Тимчасова сторінка розділу, який з'явиться в наступних частинах кроку 12.
export default function PlaceholderPage({ route }) {
  return (
    <>
      <h1>{route.label}</h1>
      <section className="card">
        <p>{route.description ?? "Розділ у розробці."}</p>
        <p className="muted">Цей розділ буде реалізовано в частині {route.part} кроку 12.</p>
      </section>
    </>
  );
}
