import { formatInt, formatPct, formatSigned, toggleSort } from "../format.js";
import { fx, fy, OZONE_PATH } from "../rink.js";
import { STAT_COLUMNS, StatTable } from "./StatTable.jsx";

const FLANK_COLUMNS = [
  { key: "hand_label", label: "Hand" },
  { key: "zone_label", label: "Zone" },
  { key: "attempts", label: "Shots", format: "int" },
  { key: "share", label: "Share of hand", format: "pct" },
  { key: "sh_pct", label: "Shooting %", format: "pct" },
  { key: "mean_xg", label: "xG %", format: "pct" },
  { key: "gax", label: "Goals above xG", format: "signed" },
];

const PLAYER_COLUMNS = [
  { key: "label", label: "Player", sort: "label" },
  { key: "team_label", label: "Team", sort: "team_label" },
  { key: "hand_label", label: "Hand", sort: "hand_label" },
  { key: "dominant_flank_label", label: "Dominant flank", sort: "dominant_flank_label" },
  { key: "geometry", label: "Vs hand", sort: "geometry" },
  { key: "attempts", label: "Shots", sort: "attempts", format: "int" },
  { key: "off_hand_share", label: "Off-hand circle", sort: "off_hand_share", format: "pct" },
  { key: "strong_share", label: "Strong-side circle", sort: "strong_share", format: "pct" },
  { key: "sh_pct", label: "Shooting %", sort: "sh_pct", format: "pct" },
  { key: "gax", label: "Goals above xG", sort: "gax", format: "signed" },
];

export function HandednessView({ payload, sort, onSort }) {
  const qualifiedPlayers = payload.by_player.filter((row) => row.qualified);
  return (
    <main className="layout">
      <section className="tables">
        <div className="panel-head">
          <h2>How to read the ice</h2>
          <p>
            Offensive-zone coordinates: the attacking net is at the right of this map.
            The left circle is the shooter’s left when facing that net (positive y).
            A left-shot player’s natural one-timer is from the right circle; a right-shot
            player’s is from the left circle.
          </p>
        </div>
        <StatTable
          columns={[{ ...STAT_COLUMNS[0], label: "Hand" }, ...STAT_COLUMNS.slice(1)]}
          rows={payload.by_hand}
          rowClassName={(row) => (!row.qualified || !row.key ? "thin" : "")}
        />
      </section>
      <section className="tables">
        <div className="panel-head">
          <h2>Hand × flank</h2>
          <p>
            Share is that cell’s shots divided by all unblocked power-play shots from that
            handedness. Off-hand circle rows are the classic bumper-to-flank one-timer look.
          </p>
        </div>
        <StatTable
          columns={FLANK_COLUMNS}
          rows={payload.by_flank}
          rowClassName={(row) => (!row.qualified || !row.hand ? "thin" : "")}
          renderCell={(row, column) => {
            if (column.key === "zone_label") {
              const tag = row.off_hand ? " (off-hand)" : row.strong_side ? " (strong)" : "";
              return `${row.zone_label}${tag}`;
            }
            if (column.format === "int") return formatInt(row[column.key]);
            if (column.format === "pct") return formatPct(row[column.key]);
            if (column.format === "signed") return formatSigned(row[column.key]);
            return row[column.key] ?? "—";
          }}
        />
      </section>
      <section className="rink-panel">
        <div className="panel-head">
          <h2>One-timer geometry</h2>
          <p>
            Labels are shooting percentage (and shot share) for each handedness at that flank.
            Off-hand means the far circle relative to the stick.
          </p>
        </div>
        <FlankDiagram rows={payload.by_flank} />
      </section>
      <section className="team-panel">
        <div className="panel-head">
          <h2>Qualified shooters</h2>
          <p>
            Dominant flank is the circle or point with the most shots among left/right
            circle and point. Off-hand circle is share of that player’s shots from the
            opposite-side faceoff circle. Faded rows have fewer than {payload.min_player} shots.
          </p>
        </div>
        <StatTable
          columns={PLAYER_COLUMNS}
          rows={qualifiedPlayers.length ? qualifiedPlayers : payload.by_player}
          sort={sort}
          onSort={(key) => onSort(toggleSort(sort, key, ["label", "team_label", "hand_label", "dominant_flank_label", "geometry"]))}
          rowClassName={(row) => (row.qualified ? "" : "thin")}
          renderCell={(row, column) => {
            if (column.format === "int") return formatInt(row[column.key]);
            if (column.format === "pct") return formatPct(row[column.key]);
            if (column.format === "signed") return formatSigned(row[column.key]);
            return row[column.key] ?? "—";
          }}
        />
      </section>
    </main>
  );
}

function cell(rows, hand, zone) {
  return rows.find((row) => row.hand === hand && row.zone === zone);
}

function FlankDiagram({ rows }) {
  const spots = [
    { zone: "left_circle", x: 69, y: 22 },
    { zone: "right_circle", x: 69, y: -22 },
    { zone: "left_point", x: 40, y: 30 },
    { zone: "right_point", x: 40, y: -30 },
  ];
  return (
    <svg className="rink" viewBox="0 0 108 92" role="img" aria-label="Offensive-zone flanks by handedness">
      <path d={OZONE_PATH} fill="#f7fbfe" stroke="#1b2430" strokeWidth="0.7" />
      <line x1={fx(0)} y1={fy(42.5)} x2={fx(0)} y2={fy(-42.5)} stroke="#9d1c2b" strokeWidth="0.7" />
      <line x1={fx(25)} y1={fy(42.5)} x2={fx(25)} y2={fy(-42.5)} stroke="#1d4e89" strokeWidth="1.1" />
      <line x1={fx(89)} y1={fy(42.5)} x2={fx(89)} y2={fy(-42.5)} stroke="#9d1c2b" strokeWidth="0.45" />
      {[22, -22].map((y) => (
        <g key={y}>
          <circle cx={fx(69)} cy={fy(y)} r="15" fill="none" stroke="#9d1c2b" strokeWidth="0.35" />
          <circle cx={fx(69)} cy={fy(y)} r="0.7" fill="#9d1c2b" />
        </g>
      ))}
      <rect x={fx(89)} y={fy(3)} width="4" height="6" fill="rgba(157,28,43,0.08)" stroke="#9d1c2b" strokeWidth="0.4" />
      {spots.map((spot) => {
        const left = cell(rows, "L", spot.zone);
        const right = cell(rows, "R", spot.zone);
        return (
          <g key={spot.zone} fontSize="3.2" textAnchor="middle">
            <text x={fx(spot.x)} y={fy(spot.y) - 3.4} fill="#1b2430" fontWeight="700">
              {spot.zone.replace("_", " ")}
            </text>
            <text x={fx(spot.x)} y={fy(spot.y) + 0.6} fill="#1d4e89">
              L {formatPct(left?.sh_pct)} · {formatPct(left?.share)}
            </text>
            <text x={fx(spot.x)} y={fy(spot.y) + 4.4} fill="#9d1c2b">
              R {formatPct(right?.sh_pct)} · {formatPct(right?.share)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
