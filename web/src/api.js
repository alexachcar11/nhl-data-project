export async function getJson(url) {
  const response = await fetch(url);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}

export function seasonQuery(seasons) {
  return [...seasons].sort((a, b) => a - b).join(",");
}
