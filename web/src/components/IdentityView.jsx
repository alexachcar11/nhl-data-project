import { formatInt, formatPct, formatPctPoints, formatSigned, toggleSort } from "../format.js";
import { freshClass, Highlights } from "./Highlights.jsx";
import { StatTable } from "./StatTable.jsx";

const TEAM_COLUMNS = [
  { key: "label", label: "Team", sort: "label" },
  { key: "primary_zone_label", label: "Primary zone", sort: "primary_zone_label" },
  { key: "zone_share", label: "Zone share", sort: "zone_share", format: "pct" },
  { key: "zone_share_delta", label: "vs league", sort: "zone_share_delta", format: "pctPoints" },
  { key: "zone_gax", label: "Zone GAx", sort: "zone_gax", format: "signed" },
  { key: "primary_type_label", label: "Primary type", sort: "primary_type_label" },
  { key: "type_share", label: "Type share", sort: "type_share", format: "pct" },
  { key: "type_share_delta", label: "vs league", sort: "type_share_delta", format: "pctPoints" },
  { key: "type_gax", label: "Type GAx", sort: "type_gax", format: "signed" },
  { key: "gax", label: "Overall GAx", sort: "gax", format: "signed" },
];

export function IdentityView({ payload, team, teamSort, onTeamSort, onPickTeam }) {
  const leagueZones = (payload.league?.by_zone || []).filter((row) => row.key !== "other");
  const leagueTypes = (payload.league?.by_type || []).filter((row) => row.key !== "UNKNOWN");

  return (
    <main className="layout">
      <section className="identity-panel">
        <div className="panel-head">
          <h2>Team identity</h2>
          <p>
            Share of unblocked {payload.strength_label.toLowerCase()} shots versus the league mix.
            Click a team to filter. Faded rows have fewer than {payload.min_attempts} shots.
          </p>
        </div>
        <Highlights items={payload.highlights} />
        <div className="identity-cards">
          {leagueZones.slice(0, 3).map((row) => (
            <article key={row.key} className="identity-card">
              <p className="kicker">League zone</p>
              <h3>{row.label}</h3>
              <p>{formatPct(row.share)} of unblocked PP shots</p>
            </article>
          ))}
          {leagueTypes.slice(0, 2).map((row) => (
            <article key={row.key} className="identity-card">
              <p className="kicker">League type</p>
              <h3>{row.label}</h3>
              <p>{formatPct(row.share)} of unblocked PP shots</p>
            </article>
          ))}
        </div>
        <StatTable
          columns={TEAM_COLUMNS}
          rows={payload.by_team}
          sort={teamSort}
          onSort={(key) => onTeamSort(toggleSort(teamSort, key, ["label", "primary_zone_label", "primary_type_label"]))}
          rowClassName={(row) => freshClass(row, payload.highlight_keys, [!row.qualified ? "thin" : "", row.key === team ? "picked" : ""].filter(Boolean).join(" "))}
          renderCell={(row, column) => renderIdentityCell(row, column, () => onPickTeam(row.key))}
        />
      </section>
    </main>
  );
}

function renderIdentityCell(row, column, onNameClick) {
  if (column.key === "label" && onNameClick) {
    return (
      <button type="button" className="linkish" onClick={onNameClick} title={row.identity}>
        {row.label}
      </button>
    );
  }
  if (column.format === "int") return formatInt(row[column.key]);
  if (column.format === "pct") return formatPct(row[column.key]);
  if (column.format === "signed") return formatSigned(row[column.key]);
  if (column.format === "pctPoints") {
    const value = row[column.key];
    const cls = value > 0 ? "delta-up" : value < 0 ? "delta-down" : "";
    return <span className={cls}>{formatPctPoints(value)}</span>;
  }
  return row[column.key] ?? "—";
}
