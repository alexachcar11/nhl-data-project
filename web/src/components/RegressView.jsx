import { formatInt, formatPct, formatSigned, toggleSort } from "../format.js";
import { freshClass, Highlights } from "./Highlights.jsx";
import { StatTable } from "./StatTable.jsx";

const REGRESS_COLUMNS = [
  { key: "label", label: "Player", sort: "label" },
  { key: "team_label", label: "Team", sort: "team_label" },
  { key: "attempts", label: "Shots", sort: "attempts", format: "int" },
  { key: "goals", label: "Goals", sort: "goals", format: "int" },
  { key: "sh_pct", label: "Shooting %", sort: "sh_pct", format: "pct" },
  { key: "tz_sh_pct", label: "Type×zone %", sort: "tz_sh_pct", format: "pct" },
  { key: "tz_expected_goals", label: "Mix xGoals", sort: "tz_expected_goals", format: "signed" },
  { key: "residual", label: "Goals vs mix", sort: "residual", format: "signed" },
  { key: "shrunken_sh_pct", label: "Shrunk SH%", sort: "shrunken_sh_pct", format: "pct" },
  { key: "shrunken_residual", label: "Shrunk residual", sort: "shrunken_residual", format: "signed" },
  { key: "gax", label: "Goals above xG", sort: "gax", format: "signed" },
  { key: "gax_rate_delta", label: "Δ GAx / 100", sort: "gax_rate_delta", format: "gaxRate" },
];

export function RegressView({ payload, sort, onSort, mode, onMode }) {
  const prior = payload.prior_label
    ? ` Δ GAx / 100 is versus ${payload.prior_label} at the same strength.`
    : " No earlier seasons are available for a GAx change column.";
  const note = `${payload.season_label} unblocked power-play shots. Shooting percentage is shrunk toward league conversion rates by shot type and zone (cells need ${payload.min_cell} shots, else zone or overall), not a true-talent estimate. Low-shot rows fade below ${payload.min_attempts} attempts.${prior}`;

  return (
    <>
      <p className="headline">{payload.headline}</p>
      <Highlights items={payload.highlights} />
      <section className="player-panel">
        <div className="panel-head">
          <h2>Due to regress</h2>
          <p>{note}</p>
        </div>
        <fieldset>
          <legend>Board</legend>
          <div className="choices">
            <label>
              <input
                type="radio"
                name="regress-mode"
                value="hottest"
                checked={mode === "hottest"}
                onChange={() => onMode("hottest")}
              />
              Hottest
            </label>
            <label>
              <input
                type="radio"
                name="regress-mode"
                value="coldest"
                checked={mode === "coldest"}
                onChange={() => onMode("coldest")}
              />
              Coldest
            </label>
          </div>
        </fieldset>
        <StatTable
          columns={REGRESS_COLUMNS}
          rows={payload.by_player}
          sort={sort}
          onSort={(key) => onSort(toggleSort(sort, key, ["label", "team_label"]))}
          rowClassName={(row) => freshClass(row, payload.highlight_keys, row.qualified ? "" : "thin")}
          renderCell={(row, column) => {
            if (column.key === "gax_rate_delta") {
              const scaled = row.gax_rate_delta == null ? null : row.gax_rate_delta * 100;
              return <Delta value={scaled} text={formatSigned(scaled)} />;
            }
            if (column.key === "residual" || column.key === "shrunken_residual") {
              return <Delta value={row[column.key]} text={formatSigned(row[column.key])} />;
            }
            if (column.format === "int") return formatInt(row[column.key]);
            if (column.format === "pct") return formatPct(row[column.key]);
            if (column.format === "signed") return formatSigned(row[column.key]);
            return row[column.key];
          }}
        />
      </section>
    </>
  );
}

function Delta({ value, text }) {
  const cls = value > 0 ? "delta-up" : value < 0 ? "delta-down" : "";
  return <span className={cls}>{text}</span>;
}
