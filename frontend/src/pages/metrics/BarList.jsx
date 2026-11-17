import { formatScore } from "../check/format.js";
import { formatCount } from "./format.js";

// Горизонтальні стовпчики одного кольору: назва, стовпчик, кількість і частка. Рядки подано готовими (barRows)
export default function BarList({ rows, caption }) {
  return (
    <ul className="barlist" aria-label={caption}>
      {rows.map((row) => (
        <li key={row.key} className="barrow" title={`${row.label}: ${formatCount(row.value)}${row.share != null ? ` (${formatScore(row.share)})` : ""}`}>
          <span className="barrow-name">{row.label}</span>
          <span className="bartrack" aria-hidden="true">
            {row.value > 0 && <span className="barfill" style={{ width: `${Math.max(row.width * 100, 1.5)}%` }} />}
          </span>
          <span className="barrow-value">
            <strong>{formatCount(row.value)}</strong>
            <span className="muted small"> {row.share != null ? formatScore(row.share) : ""}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
