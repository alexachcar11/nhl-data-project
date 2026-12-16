import { formatInt, formatPct, formatSigned, toggleSort } from "../format.js";
import { freshClass, Highlights } from "./Highlights.jsx";
import { OffensiveRink } from "./OffensiveRink.jsx";
import { StatTable } from "./StatTable.jsx";

const TEAM_COLUMNS = [
  { key: "label", label: "Team", sort: "label" },
  { key: "attempts", label: "Shots", sort: "attempts", format: "int" },
  { key: "goals", label: "Goals", sort: "goals", format: "int" },
  { key: "sh_pct", label: "Shooting %", sort: "sh_pct", format: "pct" },
  { key: "mean_xg", label: "xG %", sort: "mean_xg", format: "pct" },
  { key: "gax", label: "Goals above xG", sort: "gax", format: "signed" },
];

export function LeagueView({ payload, metric, team, sort, onSort, onPickTeam }) {
  return (
    <>
    <Highlights items={payload.highlights} />
    <main className="layout rink-layout">
      <OffensiveRink payload={payload} metric={metric} />
      <section className="team-panel">
        <div className="panel-head">
          <h2>Teams</h2>
          <p>Click a column to sort. Click a team to limit the rink and the other tables to that club.</p>
        </div>
        <StatTable
          columns={TEAM_COLUMNS}
          rows={payload.by_team}
          sort={sort}
          onSort={(key) => onSort(toggleSort(sort, key, ["label"]))}
          rowClassName={(row) => freshClass(row, payload.highlight_keys, [!row.qualified ? "thin" : "", row.key === team ? "picked" : ""].filter(Boolean).join(" "))}
          renderCell={(row, column) => {
            if (column.key === "label") {
              return (
                <button type="button" className="linkish" onClick={() => onPickTeam(row.key)}>
                  {row.label}
                </button>
              );
            }
            if (column.format === "int") return formatInt(row[column.key]);
            if (column.format === "pct") return formatPct(row[column.key]);
            if (column.format === "signed") return formatSigned(row[column.key]);
            return row[column.key];
          }}
        />
      </section>
    </main>
    </>
  );
}
