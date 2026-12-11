import { useMemo, useState } from "react";
import { formatInt, formatPct } from "../format.js";
import { fullIcePath, hexScale, mixColor, relativeMinHex, rinkPoint } from "../rink.js";
import { Tip, tipFromEvent } from "./Tip.jsx";

export function FullRink({ payload, metric }) {
  const [tip, setTip] = useState(null);
  const prepared = useMemo(() => {
    const sides = payload.teams.map((side) => {
      const minHex = relativeMinHex(side.overall.attempts, payload.min_hex);
      const hexes = (side.hexes || [])
        .filter((hex) => hex.attempts >= minHex)
        .map((hex) => ({
          ...hex,
          corners: hex.corners.map(([x, y]) => (side.side === "left" ? [-x, -y] : [x, y])),
        }));
      return { ...side, hexes, minHex };
    });
    const hexes = sides.flatMap((side) => side.hexes);
    return { sides, ...hexScale(hexes, metric) };
  }, [payload, metric]);

  const metricName = metric === "xg" ? "mean expected goal probability" : "shooting percentage";
  const note = prepared.sides.map((side) => `${side.label} needs ${side.minHex} shots in a hex`).join(" · ")
    + `. Shared color is ${metricName}.`;
  const summary = prepared.sides.map((side) => {
    const rate = metric === "xg" ? side.overall.mean_xg : side.overall.sh_pct;
    const name = metric === "xg" ? "xG" : "shooting";
    return `${side.label}: ${formatPct(rate)} ${name} on ${formatInt(side.overall.attempts)} shots`;
  }).join("  ·  ");

  return (
    <section className="compare-panel">
      <div className="panel-head">
        <h2>Two teams on one rink</h2>
        <p>Each club attacks its own net. The left club is rotated onto the far end. Color uses one scale for both. Seasons here are separate from the league tab.</p>
      </div>
      <p className="panel-note">{note}</p>
      <div className="rink-wrap">
        <svg id="full-rink" viewBox="0 0 210 95" role="img" aria-label="Full rink comparison of two teams">
          <path d={fullIcePath()} fill="#f7fbfe" stroke="none" />
          <defs>
            <clipPath id="full-ice-clip">
              <path d={fullIcePath()} />
            </clipPath>
          </defs>
          <g clipPath="url(#full-ice-clip)">
            {prepared.sides.flatMap((side) => {
              const total = side.overall.attempts || 1;
              return side.hexes.map((hex) => {
                const value = metric === "xg" ? hex.mean_xg : hex.sh_pct;
                if (value == null) return null;
                const peak = hex.attempts / prepared.maxAttempts;
                const text = fullTipText(side, hex, metric, total);
                return (
                  <polygon
                    key={`${side.side}-${hex.corners[0][0]}-${hex.corners[0][1]}`}
                    points={hex.corners.map(([x, y]) => rinkPoint(x, y).join(",")).join(" ")}
                    fill={mixColor(value, prepared.low, prepared.high)}
                    fillOpacity={0.22 + 0.7 * peak}
                    stroke="rgba(255,255,255,0.35)"
                    strokeWidth="0.25"
                    onMouseEnter={(event) => setTip(tipFromEvent(event, text))}
                    onMouseMove={(event) => setTip(tipFromEvent(event, text))}
                    onMouseLeave={() => setTip(null)}
                  />
                );
              });
            })}
          </g>
          <FullIceMarkings />
        </svg>
        <Tip tip={tip} />
      </div>
      <div className="legend">
        <span>{formatPct(prepared.low)}</span>
        <span className="legend-bar" />
        <span>{formatPct(prepared.high)}</span>
      </div>
      <p className="compare-summary">{summary}</p>
    </section>
  );
}

function fullTipText(side, hex, metric, total) {
  const rate = metric === "xg" ? hex.mean_xg : hex.sh_pct;
  const name = metric === "xg" ? "expected" : "shooting";
  const share = total ? ` · ${(100 * hex.attempts / total).toFixed(1)}% of ${side.label}` : "";
  return `${side.label} · ${formatPct(rate)} ${name} · ${formatInt(hex.goals)} goals on ${formatInt(hex.attempts)} shots${share}`;
}

function FullIceMarkings() {
  const ice = fullIcePath();
  const across = (x, color, width) => {
    const [x1, y1] = rinkPoint(x, 42.5);
    const [, y2] = rinkPoint(x, -42.5);
    return <line key={`${x}-${color}`} x1={x1} y1={y1} x2={x1} y2={y2} stroke={color} strokeWidth={width} />;
  };
  const [cx, cy] = rinkPoint(0, 0);
  return (
    <g fill="none" strokeLinecap="square">
      <path d={ice} stroke="#1b2430" strokeWidth="0.7" />
      {across(0, "#9d1c2b", 0.7)}
      {across(25, "#1d4e89", 0.9)}
      {across(-25, "#1d4e89", 0.9)}
      {across(89, "#9d1c2b", 0.4)}
      {across(-89, "#9d1c2b", 0.4)}
      <circle cx={cx} cy={cy} r="15" stroke="#1d4e89" strokeWidth="0.35" />
      {[69, -69].flatMap((x) => [22, -22].map((y) => {
        const [px, py] = rinkPoint(x, y);
        return (
          <g key={`${x}-${y}`}>
            <circle cx={px} cy={py} r="15" stroke="#9d1c2b" strokeWidth="0.3" />
            <circle cx={px} cy={py} r="0.6" fill="#9d1c2b" />
          </g>
        );
      }))}
      {[1, -1].map((sign) => {
        const goalX = 89 * sign;
        const [topX, topY] = rinkPoint(goalX, 6);
        const [, botY] = rinkPoint(goalX, -6);
        const sweep = sign > 0 ? 0 : 1;
        const [netX, netY] = rinkPoint(sign > 0 ? goalX : goalX - 4, 3);
        return (
          <g key={sign}>
            <path d={`M ${topX} ${topY} A 6 6 0 0 ${sweep} ${topX} ${botY}`} stroke="#9d1c2b" strokeWidth="0.3" />
            <rect x={netX} y={netY} width="4" height="6" fill="rgba(157,28,43,0.08)" stroke="#9d1c2b" strokeWidth="0.35" />
          </g>
        );
      })}
    </g>
  );
}
