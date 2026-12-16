import { formatInt, formatPct, formatSigned } from "../format.js";
import { Highlights } from "./Highlights.jsx";
import { STAT_COLUMNS, StatTable } from "./StatTable.jsx";

export function ShotDataView({ payload }) {
  const zones = payload.zones.filter((zone) =>
    payload.by_type_zone.some((row) => row.zone === zone.id),
  );
  const lookup = new Map(payload.by_type_zone.map((row) => [`${row.shot_type}|${row.zone}`, row]));
  const freshCells = new Set(payload.type_highlight_keys || []);

  return (
    <>
    <Highlights items={payload.type_highlights} />
    <main className="layout">
      <section className="tables">
        <div className="panel-head">
          <h2>Shot type</h2>
          <p>Named types are sorted by shooting percentage. Faded rows have fewer than 50 shots, or no recorded type.</p>
        </div>
        <StatTable
          columns={[{ ...STAT_COLUMNS[0], label: "Type" }, ...STAT_COLUMNS.slice(1)]}
          rows={payload.by_type}
          rowClassName={(row) => (!row.qualified || row.key === "UNKNOWN" ? "thin" : "")}
        />
      </section>
      <section className="tables">
        <div className="panel-head">
          <h2>Location</h2>
          <p>Net front is within 15 feet. The slot is between the dots and inside 35 feet.</p>
        </div>
        <StatTable
          columns={[{ ...STAT_COLUMNS[0], label: "Zone" }, ...STAT_COLUMNS.slice(1)]}
          rows={payload.by_zone}
          rowClassName={(row) => (!row.qualified || row.key === "UNKNOWN" ? "thin" : "")}
        />
      </section>
      <section className="matrix-panel">
        <div className="panel-head">
          <h2>Shot Data</h2>
          <p>Each cell is the shooting percentage, with the number of shots underneath.</p>
        </div>
        <div className="table-scroll">
          <table id="matrix">
            <thead>
              <tr>
                <th>Type</th>
                {zones.map((zone) => <th key={zone.id}>{zone.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {payload.by_type.map((typeRow) => (
                <tr key={typeRow.key} className={!typeRow.qualified || typeRow.key === "UNKNOWN" ? "thin" : ""}>
                  <td>{typeRow.label}</td>
                  {zones.map((zone) => {
                    const found = lookup.get(`${typeRow.key}|${zone.id}`);
                    if (!found) return <td key={zone.id}>—</td>;
                    const title = found.mean_xg == null
                      ? ""
                      : `${formatPct(found.mean_xg)} expected, ${formatSigned(found.gax)} goals above expected`;
                    return (
                      <td key={zone.id} className={[found.qualified ? "" : "thin", freshCells.has(`${typeRow.key}|${zone.id}`) ? "fresh-cell" : ""].filter(Boolean).join(" ")} title={title}>
                        <span className="cell-pct">{formatPct(found.sh_pct)}</span>
                        <span className="cell-n">{formatInt(found.attempts)}</span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
    </>
  );
}
