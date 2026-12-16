import { DateRangeChoices, FilterGroup, MetricChoices, SeasonChoices, StrengthChoices, TeamSelect } from "./Filters.jsx";
import { FullRink } from "./FullRink.jsx";
import { Highlights } from "./Highlights.jsx";

export function CompareView({
  metaSeasons,
  present,
  seasons,
  strength,
  teamA,
  teamB,
  teams,
  metric,
  status,
  compare,
  onToggleSeason,
  startDate,
  endDate,
  dateMin,
  dateMax,
  onStartDate,
  onEndDate,
  onClearDates,
  onStrength,
  onTeamA,
  onTeamB,
  onMetric,
}) {
  return (
    <>
      <section className="filters" aria-label="Comparison filters">
        <SeasonChoices seasons={metaSeasons} selected={seasons} name="compare-season" onToggle={onToggleSeason} />
        <DateRangeChoices
          start={startDate}
          end={endDate}
          min={dateMin}
          max={dateMax}
          onStart={onStartDate}
          onEnd={onEndDate}
          onClear={onClearDates}
        />
        <StrengthChoices present={present} name="compare-strength" value={strength} onChange={onStrength} />
        <FilterGroup>
          <TeamSelect id="team-a" label="Left net" value={teamA} teams={teams} emptyLabel="Choose a team" onChange={onTeamA} />
          <TeamSelect id="team-b" label="Right net" value={teamB} teams={teams} emptyLabel="Choose a team" onChange={onTeamB} />
        </FilterGroup>
        <MetricChoices name="compare-metric" value={metric} onChange={onMetric} />
      </section>
      {status ? <p className="status" role="status">{status}</p> : null}
      {compare ? <Highlights items={compare.highlights} /> : null}
      {compare ? <FullRink payload={compare} metric={metric} /> : null}
    </>
  );
}
