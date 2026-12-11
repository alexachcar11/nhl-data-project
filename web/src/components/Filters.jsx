const STRENGTHS = [
  ["5v4", "5-on-4"],
  ["5v3", "5-on-3"],
  ["4v3", "4-on-3"],
  ["all", "All power plays"],
];

export function SeasonChoices({ seasons, selected, name, onToggle }) {
  return (
    <fieldset>
      <legend>Seasons</legend>
      <div className="choices">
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
    </fieldset>
  );
}

export function StrengthChoices({ present, name, value, onChange }) {
  return (
    <fieldset>
      <legend>Strength</legend>
      <div className="choices">
        {STRENGTHS.filter(([id]) => id === "all" || present.has(id)).map(([id, label]) => (
          <label key={id}>
            <input
              type="radio"
              name={name}
              value={id}
              checked={value === id}
              onChange={() => onChange(id)}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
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
      <div className="choices">
        <label>
          <input type="radio" name={name} value="sh" checked={value === "sh"} onChange={() => onChange("sh")} />
          Shooting %
        </label>
        <label>
          <input type="radio" name={name} value="xg" checked={value === "xg"} onChange={() => onChange("xg")} />
          Expected goals
        </label>
      </div>
    </fieldset>
  );
}
