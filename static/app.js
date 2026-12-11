const state = {
  seasons: new Set(),
  compareSeasons: new Set(),
  strength: "5v4",
  compareStrength: "5v4",
  team: "all",
  teamA: "",
  teamB: "",
  metric: "sh",
  compareMetric: "sh",
  teamSort: { key: "sh_pct", direction: "desc" },
  playerSort: { key: "gax", direction: "desc" },
  payload: null,
  players: null,
};

const X0 = -4;
const Y_TOP = 46;

const rink = document.querySelector("#rink");
const fullRink = document.querySelector("#full-rink");
const tip = document.querySelector("#tip");
const fullTip = document.querySelector("#full-tip");
const statusEl = document.querySelector("#status");
const headline = document.querySelector("#headline");
const results = document.querySelector("#results");
const typeResults = document.querySelector("#type-results");
const playerResults = document.querySelector("#player-results");
const playerHeadline = document.querySelector("#player-headline");

document.querySelector("#team").addEventListener("change", (event) => {
  state.team = event.target.value;
  load();
});

document.querySelector("#team-a").addEventListener("change", (event) => {
  state.teamA = event.target.value;
  loadCompare();
});

document.querySelector("#team-b").addEventListener("change", (event) => {
  state.teamB = event.target.value;
  loadCompare();
});

document.querySelectorAll("#team-table [data-sort]").forEach((header) => {
  header.addEventListener("click", () => {
    const key = header.dataset.sort;
    if (state.teamSort.key === key) {
      state.teamSort.direction = state.teamSort.direction === "asc" ? "desc" : "asc";
    } else {
      state.teamSort = { key, direction: key === "label" ? "asc" : "desc" };
    }
    if (state.payload) fillTeamTable(state.payload);
  });
});

document.querySelectorAll("#player-table [data-sort]").forEach((header) => {
  header.addEventListener("click", () => {
    const key = header.dataset.sort;
    if (state.playerSort.key === key) {
      state.playerSort.direction = state.playerSort.direction === "asc" ? "desc" : "asc";
    } else {
      state.playerSort = { key, direction: key === "label" || key === "team_label" ? "asc" : "desc" };
    }
    if (state.players) fillPlayerTable(state.players);
  });
});

document.querySelectorAll('input[name="metric"]').forEach((input) => {
  input.addEventListener("change", () => {
    state.metric = input.value;
    if (state.payload) drawRink(state.payload);
  });
});

document.querySelectorAll('input[name="compare-metric"]').forEach((input) => {
  input.addEventListener("change", () => {
    state.compareMetric = input.value;
    if (state.compare) drawFullRink(state.compare);
  });
});

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => showTab(tab.id));
});

boot();

async function boot() {
  try {
    const meta = await getJson("/api/meta");
    buildFilters(meta);
    syncCompareSelects(meta.teams || []);
    await load();
  } catch (error) {
    statusEl.textContent = error.message;
  }
}

function buildFilters(meta) {
  const present = new Set(meta.strengths.map((row) => row.id));
  fillSeasonChoices(document.querySelector("#seasons"), state.seasons, "season", meta.seasons, load);
  fillSeasonChoices(
    document.querySelector("#compare-seasons"),
    state.compareSeasons,
    "compare-season",
    meta.seasons,
    loadCompare,
  );
  fillStrengthChoices(document.querySelector("#strengths"), "strength", present, (id) => {
    state.strength = id;
    load();
  });
  fillStrengthChoices(document.querySelector("#compare-strengths"), "compare-strength", present, (id) => {
    state.compareStrength = id;
    loadCompare();
  });
}

function fillSeasonChoices(container, selected, name, seasons, onChange) {
  container.replaceChildren();
  seasons.forEach((season) => {
    selected.add(season.id);
    container.append(choice(name, String(season.id), season.label, true, () => {
      if (selected.has(season.id)) selected.delete(season.id);
      else selected.add(season.id);
      onChange();
    }));
  });
}

function fillStrengthChoices(container, name, present, onChange) {
  container.replaceChildren();
  const options = [
    ["5v4", "5-on-4"],
    ["5v3", "5-on-3"],
    ["4v3", "4-on-3"],
    ["all", "All power plays"],
  ];
  options.forEach(([id, label]) => {
    if (id !== "all" && !present.has(id)) return;
    container.append(choice(name, id, label, id === "5v4", () => onChange(id)));
  });
}

function showTab(tabId) {
  const tabs = ["tab-league", "tab-types", "tab-players", "tab-compare"];
  const views = {
    "tab-league": "view-league",
    "tab-types": "view-types",
    "tab-players": "view-players",
    "tab-compare": "view-compare",
  };
  tabs.forEach((id) => {
    document.querySelector(`#${id}`).setAttribute("aria-selected", String(id === tabId));
    document.querySelector(`#${views[id]}`).hidden = id !== tabId;
  });
  document.querySelector("#league-shared").hidden = tabId === "tab-compare";
  document.querySelector("#rink-metric").hidden = tabId !== "tab-league";
  headline.hidden = tabId === "tab-players" || tabId === "tab-compare" || !state.payload;
}

function choice(name, value, label, checked, onChange) {
  const wrap = document.createElement("label");
  const input = document.createElement("input");
  input.type = name.includes("strength") ? "radio" : "checkbox";
  input.name = name;
  input.value = value;
  input.checked = checked;
  input.addEventListener("change", onChange);
  wrap.append(input, document.createTextNode(label));
  return wrap;
}

async function load() {
  if (state.seasons.size === 0) {
    statusEl.hidden = false;
    statusEl.textContent = "Choose at least one season.";
    results.hidden = true;
    typeResults.hidden = true;
    playerResults.hidden = true;
    headline.hidden = true;
    playerHeadline.hidden = true;
    return;
  }
  statusEl.hidden = false;
  statusEl.textContent = "Updating…";
  const seasons = [...state.seasons].sort((a, b) => a - b).join(",");
  try {
    const team = encodeURIComponent(state.team);
    const query = `seasons=${seasons}&strength=${state.strength}&team=${team}`;
    const [payload, playerPayload] = await Promise.all([
      getJson(`/api/summary?${query}`),
      getJson(`/api/players?${query}`),
    ]);
    state.payload = payload;
    state.players = playerPayload;
    statusEl.hidden = true;
    const onPlayers = document.querySelector("#tab-players").getAttribute("aria-selected") === "true";
    headline.hidden = onPlayers;
    headline.textContent = payload.headline;
    results.hidden = false;
    typeResults.hidden = false;
    playerResults.hidden = false;
    playerHeadline.hidden = false;
    playerHeadline.textContent = playerPayload.headline;
    const prior = playerPayload.prior_label
      ? ` Change is versus ${playerPayload.prior_label} at the same strength.`
      : " No earlier seasons are available for a change column.";
    document.querySelector("#player-note").textContent =
      `${playerPayload.season_label} unblocked power-play shots.${prior} Faded rows have fewer than ${playerPayload.min_attempts} shots. A change needs ${playerPayload.min_prior} prior shots.`;
    syncTeamSelect(payload.by_team);
    fillTeamTable(payload);
    fillPlayerTable(playerPayload);
    fillTable(document.querySelector("#type-table tbody"), payload.by_type, "label");
    fillTable(document.querySelector("#zone-table tbody"), payload.by_zone, "label");
    fillMatrix(payload);
    drawRink(payload);
  } catch (error) {
    statusEl.hidden = false;
    statusEl.textContent = error.message;
    results.hidden = true;
    typeResults.hidden = true;
    playerResults.hidden = true;
    playerHeadline.hidden = true;
  }
}

async function getJson(url) {
  const response = await fetch(url);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}

function syncTeamSelect(teams) {
  const select = document.querySelector("#team");
  const previous = state.team;
  const names = teams
    .map((row) => ({ id: row.key, label: row.label }))
    .sort((a, b) => a.label.localeCompare(b.label));
  select.replaceChildren(new Option("All teams", "all"));
  names.forEach((team) => select.append(new Option(team.label, team.id)));
  const known = previous === "all" || names.some((team) => team.id === previous);
  state.team = known ? previous : "all";
  select.value = state.team;
}

function syncCompareSelects(teams) {
  const names = teams
    .map((row) => ({ id: row.id || row.key, label: row.label }))
    .sort((a, b) => a.label.localeCompare(b.label));
  for (const [id, key] of [["#team-a", "teamA"], ["#team-b", "teamB"]]) {
    const select = document.querySelector(id);
    const previous = state[key];
    select.replaceChildren(new Option("Choose a team", ""));
    names.forEach((team) => select.append(new Option(team.label, team.id)));
    state[key] = names.some((team) => team.id === previous) ? previous : "";
    select.value = state[key];
  }
}

let compareRequest = 0;

async function loadCompare() {
  const request = ++compareRequest;
  const note = document.querySelector("#compare-note");
  const summary = document.querySelector("#compare-summary");
  const status = document.querySelector("#compare-status");
  if (state.compareSeasons.size === 0) {
    state.compare = null;
    status.hidden = false;
    status.textContent = "Choose at least one season.";
    note.textContent = "";
    summary.textContent = "";
    fullRink.replaceChildren();
    return;
  }
  if (!state.teamA || !state.teamB) {
    state.compare = null;
    status.hidden = true;
    note.textContent = "Pick a club for each net.";
    summary.textContent = "";
    fullRink.replaceChildren();
    document.querySelector("#full-legend-low").textContent = "";
    document.querySelector("#full-legend-high").textContent = "";
    return;
  }
  if (state.teamA === state.teamB) {
    state.compare = null;
    status.hidden = true;
    note.textContent = "Pick two different clubs.";
    summary.textContent = "";
    fullRink.replaceChildren();
    return;
  }
  const seasons = [...state.compareSeasons].sort((a, b) => a - b).join(",");
  status.hidden = false;
  status.textContent = "Updating the full rink…";
  note.textContent = "";
  try {
    const payload = await getJson(
      `/api/compare?seasons=${seasons}&strength=${state.compareStrength}&team_a=${encodeURIComponent(state.teamA)}&team_b=${encodeURIComponent(state.teamB)}`,
    );
    if (request !== compareRequest) return;
    status.hidden = true;
    state.compare = payload;
    drawFullRink(payload);
  } catch (error) {
    if (request !== compareRequest) return;
    status.hidden = false;
    status.textContent = error.message;
  }
}

function fillTeamTable(payload) {
  const headers = document.querySelectorAll("#team-table [data-sort]");
  headers.forEach((header) => {
    header.closest("th").setAttribute(
      "aria-sort",
      header.dataset.sort === state.teamSort.key
        ? (state.teamSort.direction === "asc" ? "ascending" : "descending")
        : "none",
    );
  });
  const rows = payload.by_team.slice().sort((a, b) => compareTeams(a, b));
  const body = document.querySelector("#team-table tbody");
  body.replaceChildren();
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    if (!row.qualified) tr.classList.add("thin");
    if (row.key === state.team) tr.classList.add("picked");
    const name = document.createElement("td");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "linkish";
    button.textContent = row.label;
    button.addEventListener("click", () => {
      state.team = state.team === row.key ? "all" : row.key;
      document.querySelector("#team").value = state.team;
      load();
    });
    name.append(button);
    tr.append(
      name,
      cell(formatInt(row.attempts)),
      cell(formatInt(row.goals)),
      cell(formatPct(row.sh_pct)),
      cell(formatPct(row.mean_xg)),
      cell(formatSigned(row.gax)),
    );
    body.append(tr);
  });
}

function compareTeams(a, b) {
  return compareRows(a, b, state.teamSort);
}

function fillPlayerTable(payload) {
  const headers = document.querySelectorAll("#player-table [data-sort]");
  headers.forEach((header) => {
    header.closest("th").setAttribute(
      "aria-sort",
      header.dataset.sort === state.playerSort.key
        ? (state.playerSort.direction === "asc" ? "ascending" : "descending")
        : "none",
    );
  });
  const rows = payload.by_player.slice().sort((a, b) => compareRows(a, b, state.playerSort));
  const body = document.querySelector("#player-table tbody");
  body.replaceChildren();
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    if (!row.qualified) tr.classList.add("thin");
    tr.append(
      cell(row.label),
      cell(row.team_label),
      cell(formatInt(row.attempts)),
      cell(formatInt(row.goals)),
      cell(formatPct(row.sh_pct)),
      cell(formatPct(row.mean_xg)),
      cell(formatSigned(row.gax)),
      deltaCell(row.sh_pct_delta, true),
      deltaCell(row.gax_rate_delta == null ? null : row.gax_rate_delta * 100, false),
    );
    body.append(tr);
  });
}

function compareRows(a, b, sort) {
  const factor = sort.direction === "asc" ? 1 : -1;
  const left = a[sort.key];
  const right = b[sort.key];
  if (typeof left === "string" || typeof right === "string") {
    return factor * String(left ?? "").localeCompare(String(right ?? ""));
  }
  return factor * ((left ?? -Infinity) - (right ?? -Infinity));
}

function deltaCell(value, percent) {
  const td = cell(percent ? formatPctPoints(value) : formatSigned(value));
  if (value > 0) td.classList.add("delta-up");
  if (value < 0) td.classList.add("delta-down");
  return td;
}

function fillTable(body, rows, labelKey) {
  body.replaceChildren();
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    if (!row.qualified || row.key === "UNKNOWN") tr.className = "thin";
    tr.append(
      cell(row[labelKey]),
      cell(formatInt(row.attempts)),
      cell(formatInt(row.goals)),
      cell(formatPct(row.sh_pct)),
      cell(formatPct(row.mean_xg)),
      cell(formatSigned(row.gax)),
    );
    body.append(tr);
  });
}

function fillMatrix(payload) {
  const table = document.querySelector("#matrix");
  const zones = payload.zones.filter((zone) =>
    payload.by_type_zone.some((row) => row.zone === zone.id),
  );
  const lookup = new Map(payload.by_type_zone.map((row) => [`${row.shot_type}|${row.zone}`, row]));
  const head = document.createElement("tr");
  head.append(element("th", "Type"));
  zones.forEach((zone) => head.append(element("th", zone.label)));
  const thead = document.createElement("thead");
  thead.append(head);
  const tbody = document.createElement("tbody");
  payload.by_type.forEach((typeRow) => {
    const tr = document.createElement("tr");
    if (!typeRow.qualified || typeRow.key === "UNKNOWN") tr.className = "thin";
    tr.append(element("td", typeRow.label));
    zones.forEach((zone) => {
      const found = lookup.get(`${typeRow.key}|${zone.id}`);
      const td = document.createElement("td");
      if (!found) {
        td.textContent = "—";
      } else {
        if (!found.qualified) td.className = "thin";
        const pct = document.createElement("span");
        pct.className = "cell-pct";
        pct.textContent = formatPct(found.sh_pct);
        const n = document.createElement("span");
        n.className = "cell-n";
        n.textContent = formatInt(found.attempts);
        td.append(pct, n);
        td.title = found.mean_xg == null
          ? ""
          : `${formatPct(found.mean_xg)} expected, ${formatSigned(found.gax)} goals above expected`;
      }
      tr.append(td);
    });
    tbody.append(tr);
  });
  table.replaceChildren(thead, tbody);
}

function relativeMinHex(totalShots, leagueFloor) {
  const floor = leagueFloor || 30;
  const leagueRef = 20000;
  if (!totalShots) return floor;
  return Math.max(3, Math.round(floor * Math.min(1, totalShots / leagueRef)));
}

function drawRink(payload) {
  const metric = state.metric;
  const totalShots = payload.overall?.attempts || 0;
  const minHex = relativeMinHex(totalShots, payload.min_hex);
  const hexes = (payload.hexes || []).filter((hex) => hex.attempts >= minHex);
  const maxAttempts = hexes.reduce((high, hex) => Math.max(high, hex.attempts), 0) || 1;
  const values = hexes
    .map((hex) => (metric === "xg" ? hex.mean_xg : hex.sh_pct))
    .filter((value) => value != null);
  const low = values.length ? Math.min(...values) : 0;
  const high = values.length ? Math.max(...values) : 1;
  document.querySelector("#legend-low").textContent = formatPct(low);
  document.querySelector("#legend-high").textContent = formatPct(high);
  const volumeNote = totalShots
    ? ` Opacity follows each hex’s share of these ${formatInt(totalShots)} shots.`
    : "";
  document.querySelector("#rink-note").textContent = metric === "xg"
    ? `Hexes with at least ${minHex} shots for this view, colored by mean expected goal probability.${volumeNote}`
    : `Hexes with at least ${minHex} shots for this view, colored by goals divided by unblocked shots.${volumeNote}`;

  rink.replaceChildren();
  rink.append(path(
    "M 4 3.5 L 76 3.5 A 28 28 0 0 1 104 31.5 L 104 60.5 A 28 28 0 0 1 76 88.5 L 4 88.5 Z",
  ));
  const ice = rink.lastChild;
  ice.setAttribute("fill", "#f7fbfe");
  ice.setAttribute("stroke", "none");
  const clip = document.createElementNS("http://www.w3.org/2000/svg", "clipPath");
  clip.id = "ice-clip";
  clip.append(path(
    "M 4 3.5 L 76 3.5 A 28 28 0 0 1 104 31.5 L 104 60.5 A 28 28 0 0 1 76 88.5 L 4 88.5 Z",
  ));
  const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
  defs.append(clip);
  rink.append(defs);
  const clipped = document.createElementNS("http://www.w3.org/2000/svg", "g");
  clipped.setAttribute("clip-path", "url(#ice-clip)");
  hexes.forEach((hex) => {
    const value = metric === "xg" ? hex.mean_xg : hex.sh_pct;
    if (value == null) return;
    const share = hex.attempts / (totalShots || maxAttempts);
    const peak = hex.attempts / maxAttempts;
    const polygon = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
    polygon.setAttribute("points", hex.corners.map(([x, y]) => `${fx(x)},${fy(y)}`).join(" "));
    polygon.setAttribute("fill", mixColor(value, low, high));
    polygon.setAttribute("fill-opacity", String(0.22 + 0.7 * peak));
    polygon.dataset.share = String(share);
    polygon.setAttribute("stroke", "rgba(255,255,255,0.35)");
    polygon.setAttribute("stroke-width", "0.2");
    polygon.addEventListener("mouseenter", (event) => showTip(event, hex, metric));
    polygon.addEventListener("mousemove", moveTip);
    polygon.addEventListener("mouseleave", () => { tip.hidden = true; });
    clipped.append(polygon);
  });
  rink.append(clipped);
  rink.append(iceMarkings());
}

function iceMarkings() {
  const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
  group.setAttribute("fill", "none");
  group.setAttribute("stroke-linecap", "square");
  const board = path(
    "M 4 3.5 L 76 3.5 A 28 28 0 0 1 104 31.5 L 104 60.5 A 28 28 0 0 1 76 88.5 L 4 88.5 Z",
  );
  board.setAttribute("fill", "none");
  board.setAttribute("stroke", "#1b2430");
  board.setAttribute("stroke-width", "0.7");
  group.append(board);
  group.append(line(fx(0), fy(42.5), fx(0), fy(-42.5), "#9d1c2b", 0.7));
  group.append(line(fx(25), fy(42.5), fx(25), fy(-42.5), "#1d4e89", 1.1));
  group.append(line(fx(89), fy(42.5), fx(89), fy(-42.5), "#9d1c2b", 0.45));
  [22, -22].forEach((y) => {
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", fx(69));
    circle.setAttribute("cy", fy(y));
    circle.setAttribute("r", "15");
    circle.setAttribute("stroke", "#9d1c2b");
    circle.setAttribute("stroke-width", "0.35");
    group.append(circle);
    const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    dot.setAttribute("cx", fx(69));
    dot.setAttribute("cy", fy(y));
    dot.setAttribute("r", "0.7");
    dot.setAttribute("fill", "#9d1c2b");
    group.append(dot);
  });
  const crease = document.createElementNS("http://www.w3.org/2000/svg", "path");
  crease.setAttribute("d", `M ${fx(89)} ${fy(6)} A 6 6 0 0 0 ${fx(89)} ${fy(-6)}`);
  crease.setAttribute("stroke", "#9d1c2b");
  crease.setAttribute("stroke-width", "0.35");
  group.append(crease);
  const net = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  net.setAttribute("x", fx(89));
  net.setAttribute("y", fy(3));
  net.setAttribute("width", "4");
  net.setAttribute("height", "6");
  net.setAttribute("fill", "rgba(157,28,43,0.08)");
  net.setAttribute("stroke", "#9d1c2b");
  net.setAttribute("stroke-width", "0.4");
  group.append(net);
  return group;
}

const RINK_PAD = 5;

function rinkPoint(x, y) {
  return [RINK_PAD + (x + 100), RINK_PAD + (42.5 - y)];
}

function fullIcePath() {
  const r = 28;
  const x0 = RINK_PAD;
  const y0 = RINK_PAD;
  const x1 = RINK_PAD + 200;
  const y1 = RINK_PAD + 85;
  return `M ${x0 + r} ${y0} H ${x1 - r} A ${r} ${r} 0 0 1 ${x1} ${y0 + r} V ${y1 - r} A ${r} ${r} 0 0 1 ${x1 - r} ${y1} H ${x0 + r} A ${r} ${r} 0 0 1 ${x0} ${y1 - r} V ${y0 + r} A ${r} ${r} 0 0 1 ${x0 + r} ${y0} Z`;
}

function drawFullRink(payload) {
  const metric = state.compareMetric;
  const prepared = payload.teams.map((side) => {
    const minHex = relativeMinHex(side.overall.attempts, payload.min_hex);
    const hexes = (side.hexes || [])
      .filter((hex) => hex.attempts >= minHex)
      .map((hex) => ({
        ...hex,
        corners: hex.corners.map(([x, y]) => (side.side === "left" ? [-x, -y] : [x, y])),
        minHex,
      }));
    return { ...side, hexes, minHex };
  });
  const hexes = prepared.flatMap((side) => side.hexes);
  const maxAttempts = hexes.reduce((high, hex) => Math.max(high, hex.attempts), 0) || 1;
  const values = hexes
    .map((hex) => (metric === "xg" ? hex.mean_xg : hex.sh_pct))
    .filter((value) => value != null);
  const low = values.length ? Math.min(...values) : 0;
  const high = values.length ? Math.max(...values) : 1;
  document.querySelector("#full-legend-low").textContent = formatPct(low);
  document.querySelector("#full-legend-high").textContent = formatPct(high);
  const metricName = metric === "xg" ? "mean expected goal probability" : "shooting percentage";
  document.querySelector("#compare-note").textContent = prepared
    .map((side) => `${side.label} needs ${side.minHex} shots in a hex`)
    .join(" · ") + `. Shared color is ${metricName}.`;
  document.querySelector("#compare-summary").textContent = prepared
    .map((side) => {
      const rate = metric === "xg" ? side.overall.mean_xg : side.overall.sh_pct;
      const name = metric === "xg" ? "xG" : "shooting";
      return `${side.label}: ${formatPct(rate)} ${name} on ${formatInt(side.overall.attempts)} shots`;
    })
    .join("  ·  ");

  fullRink.replaceChildren();
  const ice = path(fullIcePath());
  ice.setAttribute("fill", "#f7fbfe");
  ice.setAttribute("stroke", "none");
  fullRink.append(ice);
  const clip = document.createElementNS("http://www.w3.org/2000/svg", "clipPath");
  clip.id = "full-ice-clip";
  clip.append(path(fullIcePath()));
  const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
  defs.append(clip);
  fullRink.append(defs);
  const clipped = document.createElementNS("http://www.w3.org/2000/svg", "g");
  clipped.setAttribute("clip-path", "url(#full-ice-clip)");
  prepared.forEach((side) => {
    const total = side.overall.attempts || 1;
    side.hexes.forEach((hex) => {
      const value = metric === "xg" ? hex.mean_xg : hex.sh_pct;
      if (value == null) return;
      const peak = hex.attempts / maxAttempts;
      const polygon = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
      polygon.setAttribute("points", hex.corners.map(([x, y]) => {
        const [px, py] = rinkPoint(x, y);
        return `${px},${py}`;
      }).join(" "));
      polygon.setAttribute("fill", mixColor(value, low, high));
      polygon.setAttribute("fill-opacity", String(0.22 + 0.7 * peak));
      polygon.setAttribute("stroke", "rgba(255,255,255,0.35)");
      polygon.setAttribute("stroke-width", "0.25");
      polygon.addEventListener("mouseenter", (event) => showFullTip(event, side, hex, metric, total));
      polygon.addEventListener("mousemove", (event) => moveTipOn(event, fullTip));
      polygon.addEventListener("mouseleave", () => { fullTip.hidden = true; });
      clipped.append(polygon);
    });
  });
  fullRink.append(clipped);
  fullRink.append(fullIceMarkings());
}

function fullIceMarkings() {
  const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
  group.setAttribute("fill", "none");
  group.setAttribute("stroke-linecap", "square");
  const board = path(fullIcePath());
  board.setAttribute("stroke", "#1b2430");
  board.setAttribute("stroke-width", "0.7");
  group.append(board);
  const across = (x, color, width) => {
    const [x1, y1] = rinkPoint(x, 42.5);
    const [, y2] = rinkPoint(x, -42.5);
    group.append(line(x1, y1, x1, y2, color, width));
  };
  across(0, "#9d1c2b", 0.7);
  across(25, "#1d4e89", 0.9);
  across(-25, "#1d4e89", 0.9);
  across(89, "#9d1c2b", 0.4);
  across(-89, "#9d1c2b", 0.4);
  const center = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  const [cx, cy] = rinkPoint(0, 0);
  center.setAttribute("cx", cx);
  center.setAttribute("cy", cy);
  center.setAttribute("r", "15");
  center.setAttribute("stroke", "#1d4e89");
  center.setAttribute("stroke-width", "0.35");
  group.append(center);
  [69, -69].forEach((x) => {
    [22, -22].forEach((y) => {
      const [fx0, fy0] = rinkPoint(x, y);
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("cx", fx0);
      circle.setAttribute("cy", fy0);
      circle.setAttribute("r", "15");
      circle.setAttribute("stroke", "#9d1c2b");
      circle.setAttribute("stroke-width", "0.3");
      group.append(circle);
      const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("cx", fx0);
      dot.setAttribute("cy", fy0);
      dot.setAttribute("r", "0.6");
      dot.setAttribute("fill", "#9d1c2b");
      group.append(dot);
    });
  });
  [1, -1].forEach((sign) => {
    const goalX = 89 * sign;
    const [topX, topY] = rinkPoint(goalX, 6);
    const [, botY] = rinkPoint(goalX, -6);
    const crease = document.createElementNS("http://www.w3.org/2000/svg", "path");
    const sweep = sign > 0 ? 0 : 1;
    crease.setAttribute("d", `M ${topX} ${topY} A 6 6 0 0 ${sweep} ${topX} ${botY}`);
    crease.setAttribute("stroke", "#9d1c2b");
    crease.setAttribute("stroke-width", "0.3");
    group.append(crease);
    const [netX, netY] = rinkPoint(sign > 0 ? goalX : goalX - 4, 3);
    const net = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    net.setAttribute("x", netX);
    net.setAttribute("y", netY);
    net.setAttribute("width", "4");
    net.setAttribute("height", "6");
    net.setAttribute("fill", "rgba(157,28,43,0.08)");
    net.setAttribute("stroke", "#9d1c2b");
    net.setAttribute("stroke-width", "0.35");
    group.append(net);
  });
  return group;
}

function showFullTip(event, side, hex, metric, total) {
  const rate = metric === "xg" ? hex.mean_xg : hex.sh_pct;
  const name = metric === "xg" ? "expected" : "shooting";
  fullTip.hidden = false;
  const share = total ? ` · ${(100 * hex.attempts / total).toFixed(1)}% of ${side.label}` : "";
  fullTip.textContent = `${side.label} · ${formatPct(rate)} ${name} · ${formatInt(hex.goals)} goals on ${formatInt(hex.attempts)} shots${share}`;
  moveTipOn(event, fullTip);
}

function moveTipOn(event, node) {
  const wrap = node.parentElement.getBoundingClientRect();
  node.style.left = `${event.clientX - wrap.left + 12}px`;
  node.style.top = `${event.clientY - wrap.top + 12}px`;
}

function path(d) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", "path");
  node.setAttribute("d", d);
  return node;
}

function line(x1, y1, x2, y2, stroke, width) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", "line");
  node.setAttribute("x1", x1);
  node.setAttribute("y1", y1);
  node.setAttribute("x2", x2);
  node.setAttribute("y2", y2);
  node.setAttribute("stroke", stroke);
  node.setAttribute("stroke-width", width);
  return node;
}

function showTip(event, hex, metric) {
  const rate = metric === "xg" ? hex.mean_xg : hex.sh_pct;
  const name = metric === "xg" ? "expected" : "shooting";
  tip.hidden = false;
  const total = state.payload?.overall?.attempts;
  const share = total ? ` · ${(100 * hex.attempts / total).toFixed(1)}% of this view` : "";
  tip.textContent = `${formatPct(rate)} ${name} · ${formatInt(hex.goals)} goals on ${formatInt(hex.attempts)} shots${share}`;
  moveTip(event);
}

function moveTip(event) {
  moveTipOn(event, tip);
}

function fx(x) { return x - X0; }
function fy(y) { return Y_TOP - y; }

function mixColor(value, low, high) {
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

function cell(text) {
  return element("td", text);
}

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function formatInt(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatPct(value) {
  if (value == null) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

function formatSigned(value) {
  if (value == null) return "—";
  const rounded = value.toFixed(1);
  return value > 0 ? `+${rounded}` : rounded;
}

function formatPctPoints(value) {
  if (value == null) return "—";
  const points = value * 100;
  const rounded = points.toFixed(1);
  return points > 0 ? `+${rounded}` : rounded;
}
