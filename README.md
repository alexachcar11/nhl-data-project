# Extra Skater

NHL regular-season special teams data. The page shows where power-play shots come from, how often they score, and what the penalty kill allows. Shot files come from [MoneyPuck](https://moneypuck.com/data.htm). Those files leave out blocked shots, so every shooting percentage here is goals divided by shots that reached the net or missed it.

## Start the project

Python 3.10 or newer, and Node.js for the page. The Python side uses only the standard library.

From the project folder, in two terminals:

```bash
python -m pp_shots.server
```

```bash
npm install
npm run dev
```

The API listens on http://127.0.0.1:8765. On first launch it downloads MoneyPuck shot files for the recent regular seasons and stores them in a local SQLite database. Later launches upsert by shot identity: new games are inserted, older rows stay, and existing rows can update xG or flags without being deleted. Cards on each tab highlight what is new since the last ingest that added shots. Vite serves the page at http://127.0.0.1:5173 and proxies `/api` to that API.

To open the built page from the Python server instead of Vite:

```bash
npm install
npm run build
python -m pp_shots.server
```

Then use http://127.0.0.1:8765.

The page opens on the latest season and 5-on-4. Strength can be 5-on-4, 5-on-3, 4-on-3, or all power plays. Seasons, teams, and a start/end game date within those seasons can be changed in the filter bar.

## Stats

Faded rows are below the sample cutoff for that table. Those cutoffs are 50 unblocked shots for team, shot-type, and zone rows, 20 for player rows, and 15 for handedness player rows in a full league-sized sample (~20,000 shots). They scale down with the current view the same way rink hexes do, never below 3. A prior-season comparison still needs 30 shots in the earlier seasons.

| Stat | Meaning |
| --- | --- |
| Shots | Unblocked shot attempts. |
| Goals | Goals on those attempts. |
| Shooting % | Goals divided by unblocked shots. |
| xG % | Average expected-goal probability on those shots. |
| Goals above xG (GAx) | Goals minus the sum of expected goals. Positive means more goals than the shot quality implied. |
| Share | This row’s shots divided by all unblocked shots in the current view. |

Rink color is either shooting percentage or expected goals. A hex needs enough shots to draw (30 in a full league sample, scaled down when the view has fewer shots). Darker color is a higher rate. Opacity follows that hex’s share of the shots in view.

### Power play

**League.** Offensive-zone map plus a team table of shots, goals, shooting %, xG %, and GAx. Choosing a team limits the rink to that club. After a refresh, cards call out new power-play goals, including a club that scored more than once in a newly added game.

**Shot Data.** The same rates by shot type, by zone, and in a type-by-zone grid. Each grid cell is the shooting percentage with the shot count underneath. Net front is within 15 feet of the net. The slot is between the dots and inside 35 feet.

**Identity.** How a team’s shot mix differs from the league. Primary zone and primary shot type are the categories with the largest share. “vs league” is that share minus the league share, in percentage points. Zone GAx and type GAx are goals above expected inside that category.

**Handedness.** Left-shot and right-shot results, then the same rates split by flank. The attacking net is on the right of the diagram. A left shot’s one-timer comes from the right circle, and a right shot’s from the left circle. Off-hand circle is the share of a player’s shots from that far circle. Dominant flank is the circle or point with the most of that player’s shots.

**Sequence.** Rebound, rush, or set play, from MoneyPuck’s rebound and rush flags. Share is that sequence’s fraction of unblocked power-play shots. Early and late split the period at 10:00 of elapsed time.

**Players.** Qualified shooters in the latest selected season. Change versus the prior seasons is GAx per 100 shots now, minus GAx per 100 shots before, when the shooter had at least 30 earlier shots.

**Regression.** The same shooters, shrunk toward the league shooting percentage for their shot types and zones. Mix xGoals is how many goals that mix would be expected to produce. Goals vs mix is actual goals minus that number. Shrunk shooting % pulls the observed rate toward the mix, with the observed rate weighted by shot count and the mix weighted as 20 shots. Shrunk residual is the goals implied by that gap. Δ GAx / 100 is the same prior-season change as on the Players tab. Hottest and coldest reorder the board. This is a stabilizer for small samples, not an estimate of true talent.

**Compare teams.** Two clubs on one full rink, each attacking its own net. Both sides use one color scale.

### Penalty kill

The same shot, goal, shooting %, xG %, and GAx figures, counted on shots *against* the club. They describe finishing allowed on unblocked shots. They are not a penalty-kill percentage. The rink shows where those shots were allowed, and the zone table repeats the rates by net front, slot, circles, and points.

### Matchup

One power play against one penalty kill. PP share is where the power play takes its unblocked shots. PK allowed share is where the penalty kill gives those shots up. Overlap is how much those two distributions line up in a zone. The highlighted zone is the largest overlap.
