import { formatInt, formatPct, formatSigned, toggleSort } from "../format.js";
import { freshClass, Highlights } from "./Highlights.jsx";
import { DateRangeChoices, FilterGroup, MetricChoices, SeasonChoices, StrengthChoices, TeamSelect } from "./Filters.jsx";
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
  onToggleSeason,
  startDate,
  endDate,
  dateMin,
  dateMax,
  onStartDate,
  onEndDate,
  onClearDates,
  onStrength,
  onTeam,
  onMetric,
  onSort,
  onPickTeam,
}) {
  return (
    <>
      <section className="filters" aria-label="Penalty kill filters">
        <SeasonChoices seasons={metaSeasons} selected={seasons} name="pk-season" onToggle={onToggleSeason} />
        <DateRangeChoices
          start={startDate}
          end={endDate}
          min={dateMin}
          max={dateMax}
          onStart={onStartDate}
          onEnd={onEndDate}
          onClear={onClearDates}
        />
        <FilterGroup>
          <StrengthChoices present={present} name="pk-strength" value={strength} onChange={onStrength} />
          <TeamSelect id="pk-team" label="Penalty kill" value={team} teams={teams} allLabel="All penalty kills" onChange={onTeam} />
        </FilterGroup>
        <MetricChoices name="pk-metric" value={metric} onChange={onMetric} />
      </section>
      {status ? <p className="status" role="status">{status}</p> : null}
      {payload ? <p className="headline">{payload.headline}</p> : null}
      {payload ? <Highlights items={payload.highlights} /> : null}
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
    </>
  );
}
