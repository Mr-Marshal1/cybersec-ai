import { moduleLabel, severityInfo, statusInfo } from "./format.js";

export function StatusBadge({ status }) {
  const info = statusInfo(status);
  return <span className={`verdict verdict-${info.tone}`}>{info.label}</span>;
}

export function SeverityBadge({ severity }) {
  const info = severityInfo(severity);
  return <span className={`verdict verdict-${info.tone}`}>{info.label}</span>;
}

export function ModuleBadge({ module }) {
  return <span className="chip">{moduleLabel(module)}</span>;
}
