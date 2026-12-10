# Seeing the CP9.6-B/C features locally (owner, Mac)

This runs the real Diski 9 app in guest mode against a football store opened **read-only**. It
makes no provider call, no API-Football request and no refresh, and changes no file or setting.

## 1. Update the Phase 9 checkout

From your Phase 9 worktree (the one on `feature/phase-9-lucy`):

```bash
git fetch origin feature/phase-9-lucy
```

```bash
git checkout feature/phase-9-lucy && git merge --ff-only origin/feature/phase-9-lucy
```

```bash
git log --oneline -1
```

```bash
uv sync
```

## 2. Choose the store and list representative matches

```bash
EV=~/Diski9-Phase9-eval; STORE="$EV/football/cycle-B/diski9-phase9-eval.sqlite"; ls -l "$STORE"
```

`ls` should show the file (sealed, `-r--------`; the preview only reads it). If it says
"No such file", find the store with `find ~ -name diski9-phase9-eval.sqlite 2>/dev/null` and put
that path in `STORE`. `EV` and `STORE` last only for the current Terminal window.

```bash
uv run python tools/cp96_preview.py --store "$STORE" --list
```

Each line is a Match Lab link for a fixture with a full Goal Model estimate (State A), for
example `/lab?fixture=1557515&ctx=research  Premier League: Manchester City v Chelsea …`. Your
Cycle B store holds State A estimates for Premier League fixtures in its window, so pick two or
three from that list:
- one evenly matched game;
- one with a large Power gap;
- one involving a team with a very high or low Tempo.

## 3. Start the app

```bash
uv run python tools/cp96_preview.py --store "$STORE"
```

Open `http://127.0.0.1:8096/` and paste a link from the list after the address, for example
`http://127.0.0.1:8096/lab?fixture=1557515&ctx=research`. Stop with Ctrl+C.

## 4. What to try

**Match Lab (four stages).** Open a match from Home (click a row) or with
`/lab?fixture=<id>&ctx=research`. It opens on **Identify**.
- **Identify:** model estimate and the Power & Tempo card. Hover or tap the chart points; narrow
  the window below about 720 px for the Power/Tempo history switch.
- **Investigate:** form, league positions and head-to-head as cards (switch the market to BTTS or
  Over/Under for the goals record).
- **Evaluate:** use − and + (or type) in the grid; watch the summary above the tabs switch from
  "Model probabilities" to "Your View probabilities" and the Your View panel update (changes in
  pp). Type a value in "Your estimated goals" to set it directly. Reset to model clears all.
- **Decide:** your view against the market, the bookmaker reference, and (for a Weekly Challenge
  match) the selection panel.
- Switch tabs and markets freely: your adjustments and the market stay. Open another match: it
  starts on Identify with its own adjustments; come back and yours are still there.
- Keyboard: focus a tab and use the arrow keys.

**Training Ground:** `http://127.0.0.1:8096/learn#tg-power`, `#tg-tempo` and `#tg-power-tempo`
(the four stages, with the same names as the Match Lab).

## 5. Setting the US$20 ceiling for the Lucy runtime (when CP9.6-D needs it)

Nothing in Match Lab or Training Ground reads this setting, and no running Lucy service uses it
yet. The closed calibration scripts set their own US$10 inline and are unaffected. When you are
ready, add it as an ordinary, non-secret shell setting; do not put it in the credentials file.

Check whether it is already set anywhere (this prints only that one setting, never a key):

```bash
echo "current: ${LUCY_MONTHLY_BUDGET_USD:-not set}"; grep -n 'LUCY_MONTHLY_BUDGET_USD' ~/.zshrc ~/.zprofile 2>/dev/null
```

Add it to your shell profile and reload:

```bash
echo 'export LUCY_MONTHLY_BUDGET_USD=20' >> ~/.zshrc
```

```bash
source ~/.zshrc
```

Confirm the application accepts it, with no provider call (it should print `20`):

```bash
uv run python -c "import os; from diski9.match_research.budget import require_authorised_ceiling as r; print(r(os.environ.get('LUCY_MONTHLY_BUDGET_USD')))"
```

If an older line already sets a different value, edit `~/.zshrc` so that only the
`export LUCY_MONTHLY_BUDGET_USD=20` line remains.
