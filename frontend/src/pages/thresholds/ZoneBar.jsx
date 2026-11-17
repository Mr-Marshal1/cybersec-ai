import { ZONE_LABELS, formatScore, zoneSegments } from "../check/format.js";

// Шкала 0–100% із трьома зонами за порогами (без маркера оцінки): наочно показує, де проходять межі
export default function ZoneBar({ thresholds, label }) {
  const segments = zoneSegments(thresholds);
  if (!segments) return null;
  return (
    <div className="scorebar" role="img" aria-label={`${label}: автоматично до ${formatScore(thresholds.low)}, критично від ${formatScore(thresholds.high)}`}>
      <div className="scorebar-track">
        {segments.map((segment) => (
          <span
            key={segment.zone}
            className={`zone zone-${segment.zone}`}
            title={`${ZONE_LABELS[segment.zone]}: ${formatScore(segment.from)}–${formatScore(segment.to)}`}
            style={{ left: `${segment.from * 100}%`, width: `${(segment.to - segment.from) * 100}%` }}
          />
        ))}
      </div>
    </div>
  );
}
