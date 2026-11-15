import { featureRows } from "./format.js";

// Дані мережевого потоку, на основі яких модель дала оцінку
export default function TrafficDetails({ alert }) {
  const rows = featureRows(alert.features);
  return (
    <>
      <h3>Мережевий потік</h3>
      <dl className="parts">
        <div>
          <dt>Джерело</dt>
          <dd>{alert.src_ip ?? "—"}</dd>
        </div>
        <div>
          <dt>Призначення</dt>
          <dd>{alert.dst_ip ?? "—"}</dd>
        </div>
        <div>
          <dt>Протокол</dt>
          <dd>{alert.protocol ?? "—"}</dd>
        </div>
      </dl>

      {rows.length > 0 ? (
        <details className="urlblock">
          <summary>Ознаки потоку ({rows.length})</summary>
          <table className="table kv">
            <tbody>
              {rows.map(([name, value]) => (
                <tr key={name}>
                  <th scope="row">
                    <code>{name}</code>
                  </th>
                  <td className="num">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ) : (
        <p className="muted">Ознаки потоку не збережено.</p>
      )}
    </>
  );
}
