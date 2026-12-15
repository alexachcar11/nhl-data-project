import { useEffect, useMemo, useState } from "react";
import { getJson, seasonQuery } from "./api.js";
import { CompareView } from "./components/CompareView.jsx";
import { FilterGroup, MetricChoices, SeasonChoices, StrengthChoices, TeamSelect } from "./components/Filters.jsx";
import { IdentityView } from "./components/IdentityView.jsx";
import { LeagueView } from "./components/LeagueView.jsx";
import { HandednessView } from "./components/HandednessView.jsx";
import { PkView } from "./components/PkView.jsx";
import { PlayersView } from "./components/PlayersView.jsx";
import { RegressView } from "./components/RegressView.jsx";
import { SequenceView } from "./components/SequenceView.jsx";
import { ShotDataView } from "./components/ShotDataView.jsx";

const TABS = [
  { id: "league", label: "League" },
  { id: "types", label: "Shot Data" },
  { id: "identity", label: "Identity" },
  { id: "handedness", label: "Handedness" },
  { id: "sequence", label: "Sequence" },
  { id: "players", label: "Players" },
  { id: "regress", label: "Regression" },
  { id: "pk", label: "Penalty kill" },
  { id: "compare", label: "Compare teams" },
];

export default function App() {
  const [tab, setTab] = useState("league");
  const [meta, setMeta] = useState(null);
  const [bootError, setBootError] = useState("");

  const [seasons, setSeasons] = useState([]);
  const [strength, setStrength] = useState("5v4");
  const [team, setTeam] = useState("all");
  const [metric, setMetric] = useState("sh");
  const [teamSort, setTeamSort] = useState({ key: "sh_pct", direction: "desc" });
  const [playerSort, setPlayerSort] = useState({ key: "gax", direction: "desc" });
  const [regressMode, setRegressMode] = useState("hottest");
  const [regressSort, setRegressSort] = useState({ key: "shrunken_residual", direction: "desc" });
  const [handSort, setHandSort] = useState({ key: "off_hand_share", direction: "desc" });
  const [payload, setPayload] = useState(null);
  const [sequence, setSequence] = useState(null);
  const [players, setPlayers] = useState(null);
  const [identity, setIdentity] = useState(null);
  const [identitySort, setIdentitySort] = useState({ key: "zone_share_delta", direction: "desc" });
  const [regress, setRegress] = useState(null);
  const [handedness, setHandedness] = useState(null);
  const [status, setStatus] = useState("Loading shot data…");

  const [compareSeasons, setCompareSeasons] = useState([]);
  const [compareStrength, setCompareStrength] = useState("5v4");
  const [teamA, setTeamA] = useState("");
  const [teamB, setTeamB] = useState("");
  const [compareMetric, setCompareMetric] = useState("sh");
  const [compare, setCompare] = useState(null);
  const [compareStatus, setCompareStatus] = useState("");

  const [pkSeasons, setPkSeasons] = useState([]);
  const [pkStrength, setPkStrength] = useState("5v4");
  const [pkTeam, setPkTeam] = useState("all");
  const [pkMetric, setPkMetric] = useState("sh");
  const [pkSort, setPkSort] = useState({ key: "sh_pct", direction: "desc" });
  const [pkPayload, setPkPayload] = useState(null);
  const [pkStatus, setPkStatus] = useState("");
  const [matchupPp, setMatchupPp] = useState("");
  const [matchupPk, setMatchupPk] = useState("");
  const [matchup, setMatchup] = useState(null);
  const [matchupStatus, setMatchupStatus] = useState("");

  useEffect(() => {
    let cancelled = false;
    getJson("/api/meta")
      .then((data) => {
        if (cancelled) return;
        setMeta(data);
        const latest = data.seasons.at(-1);
        const ids = latest ? [latest.id] : [];
        setSeasons(ids);
        setCompareSeasons(ids);
        setPkSeasons(ids);
      })
      .catch((error) => {
        if (!cancelled) setBootError(error.message);
      });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!meta) return;
    if (seasons.length === 0) {
      setStatus("Choose at least one season.");
      setPayload(null);
      setSequence(null);
      setPlayers(null);
      setIdentity(null);
      setRegress(null);
      setHandedness(null);
      return;
    }
    let cancelled = false;
    setStatus("Updating…");
    const query = `seasons=${seasonQuery(seasons)}&strength=${strength}&team=${encodeURIComponent(team)}`;
    Promise.all([
      getJson(`/api/summary?${query}`),
      getJson(`/api/players?${query}`),
      getJson(`/api/identity?${query}`),
      getJson(`/api/regress?${query}&mode=${regressMode}`),
      getJson(`/api/handedness?${query}`),
      getJson(`/api/sequence?${query}`),
    ]).then(([summary, playerPayload, identityPayload, regressPayload, handPayload, sequencePayload]) => {
      if (cancelled) return;
      setPayload(summary);
      setPlayers(playerPayload);
      setIdentity(identityPayload);
      setRegress(regressPayload);
      setHandedness(handPayload);
      setSequence(sequencePayload);
      setStatus("");
    }).catch((error) => {
      if (cancelled) return;
      setStatus(error.message);
      setPayload(null);
      setSequence(null);
      setPlayers(null);
      setIdentity(null);
      setRegress(null);
      setHandedness(null);
    });
    return () => { cancelled = true; };
  }, [meta, seasons, strength, team, regressMode]);

  useEffect(() => {
    if (!meta) return;
    if (compareSeasons.length === 0) {
      setCompare(null);
      setCompareStatus("Choose at least one season.");
      return;
    }
    if (!teamA || !teamB) {
      setCompare(null);
      setCompareStatus("");
      return;
    }
    if (teamA === teamB) {
      setCompare(null);
      setCompareStatus("");
      return;
    }
    let cancelled = false;
    setCompareStatus("Updating the full rink…");
    const url = `/api/compare?seasons=${seasonQuery(compareSeasons)}&strength=${compareStrength}&team_a=${encodeURIComponent(teamA)}&team_b=${encodeURIComponent(teamB)}`;
    getJson(url).then((data) => {
      if (cancelled) return;
      setCompare(data);
      setCompareStatus("");
    }).catch((error) => {
      if (!cancelled) {
        setCompare(null);
        setCompareStatus(error.message);
      }
    });
    return () => { cancelled = true; };
  }, [meta, compareSeasons, compareStrength, teamA, teamB]);


  useEffect(() => {
    if (!meta) return;
    if (pkSeasons.length === 0) {
      setPkPayload(null);
      setPkStatus("Choose at least one season.");
      return;
    }
    let cancelled = false;
    setPkStatus("Updating…");
    const query = `seasons=${seasonQuery(pkSeasons)}&strength=${pkStrength}&team=${encodeURIComponent(pkTeam)}`;
    getJson(`/api/pk?${query}`).then((data) => {
      if (cancelled) return;
      setPkPayload(data);
      setPkStatus("");
    }).catch((error) => {
      if (!cancelled) {
        setPkPayload(null);
        setPkStatus(error.message);
      }
    });
    return () => { cancelled = true; };
  }, [meta, pkSeasons, pkStrength, pkTeam]);

  useEffect(() => {
    if (!meta) return;
    if (pkSeasons.length === 0) {
      setMatchup(null);
      setMatchupStatus("Choose at least one season.");
      return;
    }
    if (!matchupPp || !matchupPk) {
      setMatchup(null);
      setMatchupStatus("Pick a power play and a penalty kill.");
      return;
    }
    let cancelled = false;
    setMatchupStatus("Updating the matchup…");
    const url = `/api/matchup?seasons=${seasonQuery(pkSeasons)}&strength=${pkStrength}&team_a=${encodeURIComponent(matchupPp)}&team_b=${encodeURIComponent(matchupPk)}`;
    getJson(url).then((data) => {
      if (cancelled) return;
      setMatchup(data);
      setMatchupStatus("");
    }).catch((error) => {
      if (!cancelled) {
        setMatchup(null);
        setMatchupStatus(error.message);
      }
    });
    return () => { cancelled = true; };
  }, [meta, pkSeasons, pkStrength, matchupPp, matchupPk]);

  const present = useMemo(() => new Set((meta?.strengths || []).map((row) => row.id)), [meta]);
  const leagueTeams = useMemo(() => {
    if (!payload) return [];
    return payload.by_team
      .map((row) => ({ id: row.key, label: row.label }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }, [payload]);
  const compareTeams = useMemo(() => {
    return (meta?.teams || [])
      .map((row) => ({ id: row.id || row.key, label: row.label }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }, [meta]);

  const compareNote = !teamA || !teamB
    ? "Pick a club for each net."
    : teamA === teamB
      ? "Pick two different clubs."
      : "";

  function toggleSeason(id, list, setList) {
    setList(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
  }

  function pickTeam(key) {
    setTeam((current) => (current === key ? "all" : key));
  }

  return (
    <>
      <header className="mast">
        <p className="kicker">NHL regular season</p>
        <h1>Power-play shots</h1>
        <p className="deck">Which shot types and locations score, across the league.</p>
      </header>

      <nav className="tabs" role="tablist" aria-label="Views">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            className="tab"
            role="tab"
            aria-selected={tab === item.id}
            aria-controls={`view-${item.id}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {bootError ? <p className="status" role="status">{bootError}</p> : null}

      {tab !== "compare" && tab !== "pk" && meta ? (
        <div id="league-shared">
          <section className="filters" aria-label="Filters">
            <SeasonChoices
              seasons={meta.seasons}
              selected={seasons}
              name="season"
              onToggle={(id) => toggleSeason(id, seasons, setSeasons)}
            />
            <FilterGroup>
              <StrengthChoices present={present} name="strength" value={strength} onChange={setStrength} />
              <TeamSelect id="team" label="Team" value={team} teams={leagueTeams} allLabel="All teams" onChange={setTeam} />
            </FilterGroup>
            {tab === "league" ? <MetricChoices name="metric" value={metric} onChange={setMetric} /> : null}
          </section>
          {status ? <p className="status" role="status">{status}</p> : null}
          {tab === "identity" && identity ? <p className="headline">{identity.headline}</p> : null}
          {tab === "handedness" && handedness ? <p className="headline">{handedness.headline}</p> : null}
          {tab === "sequence" && sequence ? <p className="headline">{sequence.headline}</p> : null}
          {payload && tab !== "players" && tab !== "identity" && tab !== "regress" && tab !== "handedness" && tab !== "sequence" ? (
            <p className="headline">{payload.headline}</p>
          ) : null}

      {tab === "league" && payload ? (
        <LeagueView
          payload={payload}
          metric={metric}
          team={team}
          sort={teamSort}
          onSort={setTeamSort}
          onPickTeam={pickTeam}
        />
      ) : null}
      {tab === "types" && payload ? <ShotDataView payload={payload} /> : null}
      {tab === "identity" && identity ? (
        <IdentityView
          payload={identity}
          team={team}
          teamSort={identitySort}
          onTeamSort={setIdentitySort}
          onPickTeam={pickTeam}
        />
      ) : null}
      {tab === "sequence" && sequence ? <SequenceView payload={sequence} /> : null}
      {tab === "players" && players ? (
        <PlayersView payload={players} sort={playerSort} onSort={setPlayerSort} />
      ) : null}
      {tab === "handedness" && handedness ? (
        <HandednessView payload={handedness} sort={handSort} onSort={setHandSort} />
      ) : null}
      {tab === "regress" && regress ? (
        <RegressView
          payload={regress}
          sort={regressSort}
          onSort={setRegressSort}
          mode={regressMode}
          onMode={(next) => {
            setRegressMode(next);
            setRegressSort({
              key: "shrunken_residual",
              direction: next === "hottest" ? "desc" : "asc",
            });
          }}
        />
      ) : null}
        </div>
      ) : null}

      {tab === "pk" && meta ? (
        <PkView
          metaSeasons={meta.seasons}
          present={present}
          seasons={pkSeasons}
          strength={pkStrength}
          team={pkTeam}
          teams={compareTeams}
          metric={pkMetric}
          sort={pkSort}
          status={pkStatus}
          payload={pkPayload}
          matchupPp={matchupPp}
          matchupPk={matchupPk}
          matchup={matchup}
          matchupStatus={matchupStatus}
          onToggleSeason={(id) => toggleSeason(id, pkSeasons, setPkSeasons)}
          onStrength={setPkStrength}
          onTeam={setPkTeam}
          onMetric={setPkMetric}
          onSort={setPkSort}
          onPickTeam={(key) => setPkTeam((current) => (current === key ? "all" : key))}
          onMatchupPp={setMatchupPp}
          onMatchupPk={setMatchupPk}
        />
      ) : null}
      {tab === "compare" && meta ? (
        <CompareView
          metaSeasons={meta.seasons}
          present={present}
          seasons={compareSeasons}
          strength={compareStrength}
          teamA={teamA}
          teamB={teamB}
          teams={compareTeams}
          metric={compareMetric}
          status={compareStatus || (compare ? "" : compareNote)}
          compare={compare}
          onToggleSeason={(id) => toggleSeason(id, compareSeasons, setCompareSeasons)}
          onStrength={setCompareStrength}
          onTeamA={setTeamA}
          onTeamB={setTeamB}
          onMetric={setCompareMetric}
        />
      ) : null}

      <footer>
        <p>
          Shot data courtesy of <a href="https://moneypuck.com/data.htm">MoneyPuck.com</a>, used for non-commercial research.
          MoneyPuck’s files leave out blocked shots, so a shooting percentage here is goals divided by shots that reached or missed the net.
          Penalty-kill views are unblocked shots against, not true PK%.
        </p>
      </footer>
    </>
  );
}
