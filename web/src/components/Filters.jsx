const STRENGTHS = [
  ["5v4", "5-on-4"],
  ["5v3", "5-on-3"],
  ["4v3", "4-on-3"],
  ["all", "All power plays"],
];

export function SeasonChoices({ seasons, selected, name, onToggle }) {
  const picked = seasons.filter((season) => selected.includes(season.id));
  const summary = picked.length === seasons.length
    ? "All seasons"
    : picked.length === 0
      ? "No seasons"
      : picked.map((season) => season.label).join(", ");
  return (
    <fieldset className="season-menu">
      <legend>Seasons</legend>
      <details>
        <summary>
          <span className="season-menu-value">{summary}</span>
          {seasons.length > 0 && picked.length < seasons.length ? (
            <span className="season-menu-count"> {picked.length} of {seasons.length}</span>
          ) : null}
        </summary>
        <div className="season-menu-panel">
          {seasons.map((season) => (
            <label key={season.id}>
              <input
                type="checkbox"
                name={name}
                value={season.id}
                checked={selected.includes(season.id)}
                onChange={() => onToggle(season.id)}
              />
              {season.label}
            </label>
          ))}
        </div>
      </details>
    </fieldset>
  );
}

export function StrengthChoices({ present, name, value, onChange }) {
  const options = STRENGTHS.filter(([id]) => id === "all" || present.has(id));
  return (
    <fieldset>
      <legend>Strength</legend>
      <select id={name} value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map(([id, label]) => (
          <option key={id} value={id}>{label}</option>
        ))}
      </select>
    </fieldset>
  );
}

export function FilterGroup({ children }) {
  return <div className="filter-group">{children}</div>;
}

export function TeamSelect({ id, label, value, teams, allLabel, emptyLabel, onChange }) {
  return (
    <fieldset>
      <legend>{label}</legend>
      <select id={id} value={value} onChange={(event) => onChange(event.target.value)}>
        {allLabel ? <option value="all">{allLabel}</option> : <option value="">{emptyLabel}</option>}
        {teams.map((team) => (
          <option key={team.id} value={team.id}>{team.label}</option>
        ))}
      </select>
    </fieldset>
  );
}

export function MetricChoices({ name, value, onChange }) {
  return (
    <fieldset>
      <legend>Rink color</legend>
      <select id={name} value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="sh">Shooting %</option>
        <option value="xg">Expected goals</option>
      </select>
    </fieldset>
  );
}
