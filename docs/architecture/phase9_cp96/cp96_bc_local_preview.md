# Seeing the CP9.6-B/C features locally (owner, Mac)

These steps run the real Diski 9 app in guest mode against a football store that is opened
**read-only**. They make no provider call, no API-Football request and no refresh, and they change
no runtime financial setting or file.

## 1. Update the Phase 9 checkout

From your Phase 9 worktree (the one on `feature/phase-9-lucy`):

```bash
git fetch origin feature/phase-9-lucy
```

```bash
git checkout feature/phase-9-lucy && git merge --ff-only origin/feature/phase-9-lucy
```

```bash
uv sync
```

## 2. Choose a store with Engine 3.1.0 estimates

The sealed Cycle B evaluation store works well and is never written: the preview opens it with
SQLite's read-only mode.

```bash
STORE="$EV/football/cycle-B/diski9-phase9-eval.sqlite"
```

List the State A fixtures and their Match Lab links:

```bash
uv run python tools/cp96_preview.py --store "$STORE" --list
```

## 3. Start the preview

```bash
uv run python tools/cp96_preview.py --store "$STORE"
```

The clock is pinned just after the store's newest estimate, so that week's fixtures are upcoming.
Use `--now 2026-11-17T12:01:00+00:00` to choose another time, or `--port` to change the port.

## 4. What to open

- **Match Lab:** `http://127.0.0.1:8096/lab?fixture=<id>&ctx=research`, using a fixture id from
  the list. Scroll past "Match analysis" to the **Power & Tempo** card.
  - Tap the (i) icons.
  - Hover or tap the chart dots and the history points.
  - Narrow the window below about 720 px to see the Power/Tempo history toggle.
  - Open the four sections at the bottom of the card: scoring environment, league table (try
    both sorts), scoring across leagues, technical details.
- **Training Ground:** `http://127.0.0.1:8096/learn#tg-power`, `#tg-tempo` and `#tg-power-tempo`.
  - Each topic has a "How … is calculated" section.
  - Topic 10 ends with "Complete worked example: Brookvale v Ashford".
- **States:** a Champions League fixture shows the European message. A league or season with
  fewer than 20 matches, or with teams still to play twice, shows the matching explanation.

Stop the preview with Ctrl+C.
