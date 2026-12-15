import { useMemo, useState } from "react";
import { formatInt, formatPct } from "../format.js";
import { fx, fy, hexScale, mixColor, OZONE_PATH, relativeMinHex } from "../rink.js";
import { Tip, tipFromEvent } from "./Tip.jsx";

export function OffensiveRink({ payload, metric, title = "Where the shot comes from" }) {
  const [tip, setTip] = useState(null);
  const prepared = useMemo(() => {
    const totalShots = payload.overall?.attempts || 0;
    const minHex = relativeMinHex(totalShots, payload.min_hex);
    const hexes = (payload.hexes || []).filter((hex) => hex.attempts >= minHex);
    const scale = hexScale(hexes, metric);
    return { totalShots, minHex, hexes, ...scale };
  }, [payload, metric]);

  const volumeNote = prepared.totalShots
    ? ` Opacity follows each hex’s share of these ${formatInt(prepared.totalShots)} shots.`
    : "";
  const note = metric === "xg"
    ? `Hexes with at least ${prepared.minHex} shots for this view, colored by mean expected goal probability.${volumeNote}`
    : `Hexes with at least ${prepared.minHex} shots for this view, colored by goals divided by unblocked shots.${volumeNote}`;

  return (
    <section className="rink-panel">
      <div className="panel-head">
        <h2>{title}</h2>
        <p>{note}</p>
      </div>
      <div className="rink-wrap">
        <svg id="rink" viewBox="0 0 108 92" role="img" aria-label="Offensive zone heatmap">
          <path d={OZONE_PATH} fill="#f7fbfe" stroke="none" />
          <defs>
            <clipPath id="ice-clip">
              <path d={OZONE_PATH} />
            </clipPath>
          </defs>
          <g clipPath="url(#ice-clip)">
            {prepared.hexes.map((hex) => {
              const value = metric === "xg" ? hex.mean_xg : hex.sh_pct;
              if (value == null) return null;
              const peak = hex.attempts / prepared.maxAttempts;
              const text = tipText(hex, metric, prepared.totalShots);
              return (
                <polygon
                  key={`${hex.corners[0][0]}-${hex.corners[0][1]}-${hex.attempts}`}
                  points={hex.corners.map(([x, y]) => `${fx(x)},${fy(y)}`).join(" ")}
                  fill={mixColor(value, prepared.low, prepared.high)}
                  fillOpacity={0.22 + 0.7 * peak}
                  stroke="rgba(255,255,255,0.35)"
                  strokeWidth="0.2"
                  onMouseEnter={(event) => setTip(tipFromEvent(event, text))}
                  onMouseMove={(event) => setTip(tipFromEvent(event, text))}
                  onMouseLeave={() => setTip(null)}
                />
              );
            })}
          </g>
          <OzoneMarkings />
        </svg>
        <Tip tip={tip} />
      </div>
      <div className="legend">
        <span>{formatPct(prepared.low)}</span>
        <span className="legend-bar" />
        <span>{formatPct(prepared.high)}</span>
      </div>
    </section>
  );
}

function tipText(hex, metric, total) {
  const rate = metric === "xg" ? hex.mean_xg : hex.sh_pct;
  const name = metric === "xg" ? "expected" : "shooting";
  const share = total ? ` · ${(100 * hex.attempts / total).toFixed(1)}% of this view` : "";
  return `${formatPct(rate)} ${name} · ${formatInt(hex.goals)} goals on ${formatInt(hex.attempts)} shots${share}`;
}

function OzoneMarkings() {
  return (
    <g fill="none" strokeLinecap="square">
      <path d={OZONE_PATH} fill="none" stroke="#1b2430" strokeWidth="0.7" />
      <line x1={fx(0)} y1={fy(42.5)} x2={fx(0)} y2={fy(-42.5)} stroke="#9d1c2b" strokeWidth="0.7" />
      <line x1={fx(25)} y1={fy(42.5)} x2={fx(25)} y2={fy(-42.5)} stroke="#1d4e89" strokeWidth="1.1" />
      <line x1={fx(89)} y1={fy(42.5)} x2={fx(89)} y2={fy(-42.5)} stroke="#9d1c2b" strokeWidth="0.45" />
      {[22, -22].map((y) => (
        <g key={y}>
          <circle cx={fx(69)} cy={fy(y)} r="15" stroke="#9d1c2b" strokeWidth="0.35" />
          <circle cx={fx(69)} cy={fy(y)} r="0.7" fill="#9d1c2b" />
        </g>
      ))}
      <path d={`M ${fx(89)} ${fy(6)} A 6 6 0 0 0 ${fx(89)} ${fy(-6)}`} stroke="#9d1c2b" strokeWidth="0.35" />
      <rect x={fx(89)} y={fy(3)} width="4" height="6" fill="rgba(157,28,43,0.08)" stroke="#9d1c2b" strokeWidth="0.4" />
    </g>
  );
}
