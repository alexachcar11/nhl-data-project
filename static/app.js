const state = {
  seasons: new Set(),
  strength: "5v4",
  team: "all",
  metric: "sh",
  teamSort: { key: "sh_pct", direction: "desc" },
  payload: null,
};

const X0 = -4;
const Y_TOP = 46;

const rink = document.querySelector("#rink");
const tip = document.querySelector("#tip");
const statusEl = document.querySelector("#status");
const headline = document.querySelector("#headline");
const results = document.querySelector("#results");

document.querySelector("#team").addEventListener("change", (event) => {
  state.team = event.target.value;
  load();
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

document.querySelectorAll('input[name="metric"]').forEach((input) => {
  input.addEventListener("change", () => {
    state.metric = input.value;
    if (state.payload) drawRink(state.payload);
  });
});

boot();

async function boot() {
  try {
    const meta = await getJson("/api/meta");
    buildFilters(meta);
    await load();
  } catch (error) {
    statusEl.textContent = error.message;
  }
}

function buildFilters(meta) {
  const seasons = document.querySelector("#seasons");
  const strengths = document.querySelector("#strengths");
  seasons.replaceChildren();
  strengths.replaceChildren();
  const present = new Set(meta.strengths.map((row) => row.id));

  meta.seasons.forEach((season) => {
    state.seasons.add(season.id);
    seasons.append(choice(
      "season",
      String(season.id),
      `${season.label}`,
      true,
      () => {
        if (state.seasons.has(season.id)) state.seasons.delete(season.id);
        else state.seasons.add(season.id);
        load();
      },
    ));
  });

  const options = [
    ["5v4", "5-on-4"],
    ["5v3", "5-on-3"],
    ["4v3", "4-on-3"],
    ["all", "All power plays"],
  ];
  options.forEach(([id, label]) => {
    if (id !== "all" && !present.has(id)) return;
    const count = meta.strengths.find((row) => row.id === id);
    const text = count ? `${label}` : label;
    strengths.append(choice("strength", id, text, id === "5v4", () => {
      state.strength = id;
      load();
    }));
  });
}

function choice(name, value, label, checked, onChange) {
  const wrap = document.createElement("label");
  const input = document.createElement("input");
  input.type = name === "strength" ? "radio" : "checkbox";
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
    headline.hidden = true;
    return;
  }
  statusEl.hidden = false;
  statusEl.textContent = "Updating…";
  const seasons = [...state.seasons].sort((a, b) => a - b).join(",");
  try {
    const team = encodeURIComponent(state.team);
    const payload = await getJson(
      `/api/summary?seasons=${seasons}&strength=${state.strength}&team=${team}`,
    );
    state.payload = payload;
    statusEl.hidden = true;
    headline.hidden = false;
    headline.textContent = payload.headline;
    results.hidden = false;
    syncTeamSelect(payload.by_team);
    fillTeamTable(payload);
    fillTable(document.querySelector("#type-table tbody"), payload.by_type, "label");
    fillTable(document.querySelector("#zone-table tbody"), payload.by_zone, "label");
    fillMatrix(payload);
    drawRink(payload);
  } catch (error) {
    statusEl.hidden = false;
    statusEl.textContent = error.message;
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
  const { key, direction } = state.teamSort;
  const factor = direction === "asc" ? 1 : -1;
  const left = a[key];
  const right = b[key];
  if (typeof left === "string" || typeof right === "string") {
    return factor * String(left).localeCompare(String(right));
  }
  return factor * ((left ?? -Infinity) - (right ?? -Infinity));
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

function drawRink(payload) {
  const metric = state.metric;
  const values = payload.hexes
    .map((hex) => (metric === "xg" ? hex.mean_xg : hex.sh_pct))
    .filter((value) => value != null);
  const low = values.length ? Math.min(...values) : 0;
  const high = values.length ? Math.max(...values) : 1;
  document.querySelector("#legend-low").textContent = formatPct(low);
  document.querySelector("#legend-high").textContent = formatPct(high);
  document.querySelector("#rink-note").textContent = metric === "xg"
    ? `Hexes with at least ${payload.min_hex} shots, colored by mean expected goal probability.`
    : `Hexes with at least ${payload.min_hex} shots, colored by goals divided by unblocked shots.`;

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
  payload.hexes.forEach((hex) => {
    const value = metric === "xg" ? hex.mean_xg : hex.sh_pct;
    if (value == null) return;
    const polygon = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
    polygon.setAttribute("points", hex.corners.map(([x, y]) => `${fx(x)},${fy(y)}`).join(" "));
    polygon.setAttribute("fill", mixColor(value, low, high));
    polygon.setAttribute("fill-opacity", "0.88");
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
  tip.textContent = `${formatPct(rate)} ${name} · ${formatInt(hex.goals)} goals on ${formatInt(hex.attempts)} shots`;
  moveTip(event);
}

function moveTip(event) {
  const wrap = tip.parentElement.getBoundingClientRect();
  tip.style.left = `${event.clientX - wrap.left + 12}px`;
  tip.style.top = `${event.clientY - wrap.top + 12}px`;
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
