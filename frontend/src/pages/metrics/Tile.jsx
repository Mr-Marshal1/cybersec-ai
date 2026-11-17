// Одна ключова цифра: назва, значення, пояснення. «—» означає, що показник ще неможливо обчислити
export default function Tile({ label, value, hint }) {
  return (
    <div className="tile">
      <span className="tile-label">{label}</span>
      <strong className="tile-value">{value}</strong>
      <span className="tile-hint muted small">{hint}</span>
    </div>
  );
}
