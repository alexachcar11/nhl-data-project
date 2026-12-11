export function formatInt(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatPct(value) {
  if (value == null) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

export function formatSigned(value) {
  if (value == null) return "—";
  const rounded = value.toFixed(1);
  return value > 0 ? `+${rounded}` : rounded;
}

export function formatPctPoints(value) {
  if (value == null) return "—";
  const points = value * 100;
  const rounded = points.toFixed(1);
  return points > 0 ? `+${rounded}` : rounded;
}

export function compareRows(a, b, sort) {
  const factor = sort.direction === "asc" ? 1 : -1;
  const left = a[sort.key];
  const right = b[sort.key];
  if (typeof left === "string" || typeof right === "string") {
    return factor * String(left ?? "").localeCompare(String(right ?? ""));
  }
  return factor * ((left ?? -Infinity) - (right ?? -Infinity));
}

export function toggleSort(current, key, textKeys = []) {
  if (current.key === key) {
    return { key, direction: current.direction === "asc" ? "desc" : "asc" };
  }
  return { key, direction: textKeys.includes(key) ? "asc" : "desc" };
}
