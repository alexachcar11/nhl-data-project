import { DateRangeChoices, FilterGroup, SeasonChoices, StrengthChoices, TeamSelect } from "./Filters.jsx";
import { freshClass, Highlights } from "./Highlights.jsx";
import { StatTable } from "./StatTable.jsx";

const MATCHUP_COLUMNS = [
  { key: "label", label: "Zone" },
  { key: "pp_share", label: "PP share", format: "pct" },
  { key: "pk_share", label: "PK allowed share", format: "pct" },
  { key: "overlap", label: "Overlap", format: "pct" },
];

export function MatchupView({
  metaSeasons,
  present,
  seasons,
  strength,
  teams,
  matchupPp,
  matchupPk,
  matchup,
  matchupStatus,
  onToggleSeason,
  startDate,
  endDate,
  dateMin,
  dateMax,
  onStartDate,
  onEndDate,
  onClearDates,
  onStrength,
  onMatchupPp,
  onMatchupPk,
}) {
  return (
    <>
      <section className="filters" aria-label="Matchup filters">
        <SeasonChoices seasons={metaSeasons} selected={seasons} name="overlap-season" onToggle={onToggleSeason} />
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
          <StrengthChoices present={present} name="overlap-strength" value={strength} onChange={onStrength} />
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
      {matchupStatus ? <p className="status" role="status">{matchupStatus}</p> : null}
      {matchup ? <p className="headline">{matchup.headline}</p> : null}
      {matchup ? <Highlights items={matchup.highlights} /> : null}
      {matchup ? (
        <section className="tables pk-extra">
          <div className="panel-head">
            <h2>Zone matchup</h2>
            <p>
              {matchup.pp_label} power-play attempt share versus {matchup.pk_label} allowed share.
              Highlighted row is the largest overlap. Unblocked shots only; blocked shots are missing.
            </p>
          </div>
          <StatTable
            columns={MATCHUP_COLUMNS}
            rows={matchup.by_zone}
            rowClassName={(row) => freshClass(row, matchup.highlight_keys, row.highlight ? "picked" : "")}
          />
        </section>
      ) : null}
    </>
  );
}
