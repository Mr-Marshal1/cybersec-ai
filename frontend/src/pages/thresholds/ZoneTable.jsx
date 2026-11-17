import { formatScore } from "../check/format.js";
import { formatCount } from "../metrics/format.js";
import { formatDelta } from "./format.js";

// Розподіл збережених оцінок за зонами: «зараз» і, якщо є, «після зміни» з різницею. cmp — результат compareZones
export default function ZoneTable({ cmp, withAfter }) {
  const cell = (count, share) => (count == null ? "—" : `${formatCount(count)}${share != null ? ` (${formatScore(share)})` : ""}`);
  return (
    <div className="table-wrap">
      <table className="table zones">
        <thead>
          <tr>
            <th>Зона</th>
            <th className="num">Зараз</th>
            {withAfter && <th className="num">Після зміни</th>}
            {withAfter && <th className="num">Різниця</th>}
          </tr>
        </thead>
        <tbody>
          {cmp.rows.map((row) => (
            <tr key={row.zone}>
              <td>
                <i className={`swatch zone-${row.zone}`} aria-hidden="true" /> {row.label}
              </td>
              <td className="num">{cell(row.now, row.nowShare)}</td>
              {withAfter && <td className="num">{cell(row.after, row.afterShare)}</td>}
              {withAfter && <td className="num">{formatDelta(row.delta)}</td>}
            </tr>
          ))}
          <tr className="total">
            <td>Рівень автоматизації</td>
            <td className="num">{formatScore(cmp.automation.now)}</td>
            {withAfter && <td className="num">{formatScore(cmp.automation.after)}</td>}
            {withAfter && <td />}
          </tr>
        </tbody>
      </table>
      <p className="muted small">Враховано збережених оцінок: {formatCount(cmp.scored)}.</p>
    </div>
  );
}
