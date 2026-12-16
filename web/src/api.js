export async function getJson(url) {
  const response = await fetch(url);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}

export function seasonQuery(seasons) {
  return [...seasons].sort((a, b) => a - b).join(",");
}

export function dateQuery(start, end) {
  const parts = [];
  if (start) parts.push(`start_date=${encodeURIComponent(start)}`);
  if (end) parts.push(`end_date=${encodeURIComponent(end)}`);
  return parts.length ? `&${parts.join("&")}` : "";
}

export function dateBounds(meta, selected) {
  const rows = (meta?.seasons || []).filter((season) => selected.includes(season.id));
  const mins = rows.map((season) => season.min_date).filter(Boolean).sort();
  const maxs = rows.map((season) => season.max_date).filter(Boolean).sort();
  return {
    min: mins[0] || meta?.date_range?.min || "",
    max: maxs.at(-1) || meta?.date_range?.max || "",
  };
}
