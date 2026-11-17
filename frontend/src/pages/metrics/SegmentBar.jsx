import { formatScore } from "../check/format.js";
import { formatCount, segmentWidths } from "./format.js";

// Тонка секційна смуга «ціле з частин» з легендою під нею. Кожна частина: { key, label, value, tone }.
// Колір не єдиний носій змісту: назви, числа й частки продубльовано в легенді.
export default function SegmentBar({ parts, ariaLabel }) {
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  const segments = segmentWidths(parts);

  return (
    <div className="seg-wrap">
      <div className={`seg ${segments.length === 0 ? "seg-empty" : ""}`} role="img" aria-label={ariaLabel}>
        {segments.map((segment) => (
          <span
            key={segment.key}
            className={`seg-part seg-${segment.tone}`}
            style={{ flexGrow: segment.percent }}
            title={`${segment.label}: ${formatCount(segment.value)} (${formatScore(segment.value / total)})`}
          />
        ))}
      </div>
      <ul className="seg-legend">
        {parts.map((part) => (
          <li key={part.key}>
            <i className={`swatch seg-${part.tone}`} aria-hidden="true" />
            {part.label}: <strong>{formatCount(part.value)}</strong>
            {total > 0 && <span className="muted"> ({formatScore(part.value / total)})</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
