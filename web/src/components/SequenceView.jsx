import { formatInt, formatPct, formatSigned } from "../format.js";
import { freshClass, Highlights } from "./Highlights.jsx";
import { STAT_COLUMNS, StatTable } from "./StatTable.jsx";

const SEQUENCE_COLUMNS = [
  { ...STAT_COLUMNS[0], label: "Sequence" },
  { key: "share", label: "Share", format: "pct" },
  ...STAT_COLUMNS.slice(1),
];

export function SequenceView({ payload }) {
  const zones = payload.zones.filter((zone) =>
    payload.by_sequence_zone.some((row) => row.zone === zone.id),
  );
  const lookup = new Map(
    payload.by_sequence_zone.map((row) => [`${row.sequence}|${row.zone}`, row]),
  );

  return (
    <>
    <Highlights items={payload.highlights} />
    <main className="layout">
      <section className="tables">
        <div className="panel-head">
          <h2>How the look developed</h2>
          <p>
            Rebound and rush flags come from MoneyPuck. Everything else is a set play.
            Share is the fraction of unblocked power-play shots in this view.
          </p>
        </div>
        <StatTable
          columns={SEQUENCE_COLUMNS}
          rows={payload.by_sequence}
          rowClassName={(row) => freshClass(row, payload.highlight_keys, !row.qualified ? "thin" : "")}
        />
      </section>
      {payload.by_timing?.length ? (
        <section className="tables">
          <div className="panel-head">
            <h2>Early vs late</h2>
            <p>Early is the first ten minutes of the period (elapsed clock under 10:00).</p>
          </div>
          <StatTable
            columns={[{ ...STAT_COLUMNS[0], label: "Timing" }, { key: "share", label: "Share", format: "pct" }, ...STAT_COLUMNS.slice(1)]}
            rows={payload.by_timing}
            rowClassName={(row) => (!row.qualified ? "thin" : "")}
          />
        </section>
      ) : null}
      <section className="matrix-panel">
        <div className="panel-head">
          <h2>Sequence × zone</h2>
          <p>Each cell is shooting percentage, with shot count underneath.</p>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Sequence</th>
                {zones.map((zone) => <th key={zone.id}>{zone.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {payload.by_sequence.map((seqRow) => (
                <tr key={seqRow.key} className={!seqRow.qualified ? "thin" : ""}>
                  <td>{seqRow.label}</td>
                  {zones.map((zone) => {
                    const found = lookup.get(`${seqRow.key}|${zone.id}`);
                    if (!found) return <td key={zone.id}>—</td>;
                    const title = found.mean_xg == null
                      ? ""
                      : `${formatPct(found.mean_xg)} expected, ${formatSigned(found.gax)} goals above expected`;
                    return (
                      <td key={zone.id} className={found.qualified ? "" : "thin"} title={title}>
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
