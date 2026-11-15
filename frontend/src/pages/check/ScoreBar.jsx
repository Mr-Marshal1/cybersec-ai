import { ZONE_LABELS, clamp01, formatScore, zoneOf, zoneSegments } from "./format.js";

// Шкала 0–100%: зелена / жовта / червона зони за порогами Decision Engine і маркер оцінки
export default function ScoreBar({ score, thresholds }) {
  const segments = zoneSegments(thresholds);
  if (!segments || typeof score !== "number") return null;
  const zone = zoneOf(score, thresholds);
  const position = `${clamp01(score) * 100}%`;

  return (
    <div className="scorebar" role="img" aria-label={`Оцінка ${formatScore(score)}: зона «${ZONE_LABELS[zone]}»`}>
      <div className="scorebar-track">
        {segments.map((segment) => (
          <span
            key={segment.zone}
            className={`zone zone-${segment.zone}`}
            style={{ left: `${segment.from * 100}%`, width: `${(segment.to - segment.from) * 100}%` }}
          />
        ))}
        <span className="scorebar-marker" style={{ left: position }} />
      </div>
      <div className="scorebar-legend">
        <span>
          <i className="swatch zone-auto" /> до {formatScore(thresholds.low)}: {ZONE_LABELS.auto}
        </span>
        <span>
          <i className="swatch zone-review" /> {ZONE_LABELS.review}
        </span>
        <span>
          <i className="swatch zone-critical" /> від {formatScore(thresholds.high)}: {ZONE_LABELS.critical}
        </span>
      </div>
    </div>
  );
}
