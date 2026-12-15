import { formatInt, formatPct, formatSigned, toggleSort } from "../format.js";
import { FilterGroup, MetricChoices, SeasonChoices, StrengthChoices, TeamSelect } from "./Filters.jsx";
import { OffensiveRink } from "./OffensiveRink.jsx";
import { STAT_COLUMNS, StatTable } from "./StatTable.jsx";

const TEAM_COLUMNS = [
  { key: "label", label: "Penalty kill", sort: "label" },
  { key: "attempts", label: "Allowed", sort: "attempts", format: "int" },
  { key: "goals", label: "Goals against", sort: "goals", format: "int" },
  { key: "sh_pct", label: "SH% against", sort: "sh_pct", format: "pct" },
  { key: "mean_xg", label: "xG% against", sort: "mean_xg", format: "pct" },
  { key: "gax", label: "GAx against", sort: "gax", format: "signed" },
];

const MATCHUP_COLUMNS = [
  { key: "label", label: "Zone" },
  { key: "pp_share", label: "PP share", format: "pct" },
  { key: "pk_share", label: "PK allowed share", format: "pct" },
  { key: "overlap", label: "Overlap", format: "pct" },
];

export function PkView({
  metaSeasons,
  present,
  seasons,
  strength,
  team,
  teams,
  metric,
  sort,
  status,
  payload,
  matchupPp,
  matchupPk,
  matchup,
  matchupStatus,
  onToggleSeason,
  onStrength,
  onTeam,
  onMetric,
  onSort,
  onPickTeam,
  onMatchupPp,
  onMatchupPk,
}) {
  return (
    <>
      <section className="filters" aria-label="Penalty kill filters">
        <SeasonChoices seasons={metaSeasons} selected={seasons} name="pk-season" onToggle={onToggleSeason} />
        <FilterGroup>
          <StrengthChoices present={present} name="pk-strength" value={strength} onChange={onStrength} />
          <TeamSelect id="pk-team" label="Penalty kill" value={team} teams={teams} allLabel="All penalty kills" onChange={onTeam} />
        </FilterGroup>
        <MetricChoices name="pk-metric" value={metric} onChange={onMetric} />
      </section>
      {status ? <p className="status" role="status">{status}</p> : null}
      {payload ? <p className="headline">{payload.headline}</p> : null}
      {payload ? (
        <main className="layout rink-layout">
          <OffensiveRink payload={payload} metric={metric} title="Where shots are allowed" />
          <section className="team-panel">
            <div className="panel-head">
              <h2>Penalty kills</h2>
              <p>
                Unblocked power-play shots against this club. Shooting % against, xG against, and GAx against
                (finishing allowed) are not true PK%. Click a team to limit the rink.
              </p>
            </div>
            <StatTable
              columns={TEAM_COLUMNS}
              rows={payload.by_team}
              sort={sort}
              onSort={(key) => onSort(toggleSort(sort, key, ["label"]))}
              rowClassName={(row) => [!row.qualified ? "thin" : "", row.key === team ? "picked" : ""].filter(Boolean).join(" ")}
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
      ) : null}
      {payload ? (
        <section className="tables pk-extra">
          <div className="panel-head">
            <h2>Allowed by zone</h2>
            <p>Slot, point, and circle volume the penalty kill gives up on unblocked shots.</p>
          </div>
          <StatTable
            columns={[{ ...STAT_COLUMNS[0], label: "Zone" }, ...STAT_COLUMNS.slice(1)]}
            rows={payload.by_zone}
            rowClassName={(row) => (!row.qualified ? "thin" : "")}
          />
        </section>
      ) : null}

      <section className="pk-extra matchup">
        <div className="panel-head">
          <h2>Zone matchup</h2>
          <p>Pick a power play and a penalty kill to compare where each side lives in the offensive zone.</p>
        </div>
        <section className="filters filters-local" aria-label="Matchup">
        <FilterGroup>
          <TeamSelect
            id="matchup-pp"
            label="Power play"
            value={matchupPp}
            teams={teams}
            emptyLabel="Choose a PP team"
            onChange={onMatchupPp}
          />
          <TeamSelect
            id="matchup-pk"
            label="Penalty kill"
            value={matchupPk}
            teams={teams}
            emptyLabel="Choose a PK team"
            onChange={onMatchupPk}
          />
        </FilterGroup>
        </section>
      </section>
      {matchupStatus ? <p className="status" role="status">{matchupStatus}</p> : null}
      {matchup ? <p className="headline">{matchup.headline}</p> : null}
      {matchup ? (
        <section className="tables pk-extra">
          <div className="panel-head">
            <p>
              {matchup.pp_label} power-play attempt share versus {matchup.pk_label} allowed share.
              Highlighted row is the largest overlap. Unblocked shots only; blocked shots are missing.
            </p>
          </div>
          <StatTable
            columns={MATCHUP_COLUMNS}
            rows={matchup.by_zone}
            rowClassName={(row) => (row.highlight ? "picked" : "")}
          />
        </section>
      ) : null}
    </>
  );
}
