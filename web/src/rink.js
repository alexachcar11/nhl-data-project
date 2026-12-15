export const X0 = -4;
export const Y_TOP = 46;
export const RINK_PAD = 5;

export const OZONE_PATH =
  "M 4 3.5 L 76 3.5 A 28 28 0 0 1 104 31.5 L 104 60.5 A 28 28 0 0 1 76 88.5 L 4 88.5 Z";

export function fx(x) {
  return x - X0;
}

export function fy(y) {
  return Y_TOP - y;
}

export function rinkPoint(x, y) {
  return [RINK_PAD + (x + 100), RINK_PAD + (42.5 - y)];
}

export function fullIcePath() {
  const r = 28;
  const x0 = RINK_PAD;
  const y0 = RINK_PAD;
  const x1 = RINK_PAD + 200;
  const y1 = RINK_PAD + 85;
  return `M ${x0 + r} ${y0} H ${x1 - r} A ${r} ${r} 0 0 1 ${x1} ${y0 + r} V ${y1 - r} A ${r} ${r} 0 0 1 ${x1 - r} ${y1} H ${x0 + r} A ${r} ${r} 0 0 1 ${x0} ${y1 - r} V ${y0 + r} A ${r} ${r} 0 0 1 ${x0 + r} ${y0} Z`;
}

export function relativeMinHex(totalShots, leagueFloor) {
  const floor = leagueFloor || 30;
  const leagueRef = 20000;
  if (!totalShots) return floor;
  return Math.max(3, Math.round(floor * Math.min(1, totalShots / leagueRef)));
}

export function mixColor(value, low, high) {
  const span = high - low || 1;
  const t = Math.min(1, Math.max(0, (value - low) / span));
  const stops = [
    [213, 228, 242],
    [243, 181, 98],
    [157, 28, 43],
  ];
  const scaled = t * (stops.length - 1);
  const index = Math.min(stops.length - 2, Math.floor(scaled));
  const local = scaled - index;
  const [a, b] = [stops[index], stops[index + 1]];
  const channel = (i) => Math.round(a[i] + (b[i] - a[i]) * local);
  return `rgb(${channel(0)}, ${channel(1)}, ${channel(2)})`;
}

export function hexScale(hexes, metric) {
  const values = hexes
    .map((hex) => (metric === "xg" ? hex.mean_xg : hex.sh_pct))
    .filter((value) => value != null);
  return {
    low: values.length ? Math.min(...values) : 0,
    high: values.length ? Math.max(...values) : 1,
    maxAttempts: hexes.reduce((high, hex) => Math.max(high, hex.attempts), 0) || 1,
  };
}
