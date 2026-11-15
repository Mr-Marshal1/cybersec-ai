import { verdictInfo } from "./format.js";

export default function VerdictBadge({ verdict }) {
  const info = verdictInfo(verdict);
  return <span className={`verdict verdict-${info.tone}`}>{info.short}</span>;
}
