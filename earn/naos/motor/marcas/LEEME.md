# The mark sender of Hallucinated Alpha

**Paused until plan v2 (14-dec-2026):** `marcas.yml` has no `schedule:` trigger, so nothing fires on its own; only `workflow_dispatch` remains.

What this is: the code that posts Hallucinated Alpha's code-made pieces at the marks (every open and close of Tokyo,
London and New York, ICT's killzones and Daye's true opens) through the single publishing line. Who reads it: Lauren
(infrastructure hat) and the workshop. Built 11-dec-2026 by the workshop from n-system
`earn/content-production-enterprise/channels/trading-desk/lanzamiento/RONDA-lauren-v1.md` section 10.8.

| Part | Path |
|---|---|
| The marks and what each format posts where | `marcas.json` |
| N's standing yes, with his words and dates | `si_permanente.json` |
| The sender | `remitente.py` |
| Its dry tests (in the battery) | `prueba_remitente.py` |
| The gate it relies on | `../aprobar/registro.py` (`fila_permanente`, `falla_fila_permanente`), `../publicar.py` (`compuerta_real`) |

## What it does at a wake

1. What is due at that minute: the mark board (or the 08:30 roundup board), the 19:30 close, the Sunday 20:00 weekly,
   the trade calls (one per desk round; a call waits for the next slot within 60 minutes of its fill, else it goes at
   this wake), the call of the day, and room-made pieces a room delivered to `cola/marcas/entregas/<date>/<HHMM>-<slug>/`.
2. The renderer, as a CLI (n-system `channels/trading-desk/renderers/`, never edited from here). Exit 3 is a refusal
   (stale scoreboard or fill, frozen desk, nothing to show): no post, the reason in the queue entry and the ledger.
3. The number check: the frame's equities, ghosts, agent minus ghost, account, buffer, books and gap equal
   `marcador.json`; a call's fill size, price, entry and stop equal its round in `<desk>/diario.jsonl`; every figure in
   the captions is one the frame draws; the post text carries the demo line and "Not financial advice. DYOR."; a dry
   render (a fixture's label) never goes out live.
4. The outputs per platform, checked with registro's own checks: IG Story (still as JPEG), IG carousel (feed images;
   one alone goes as a feed image), Reel and YouTube Short (the vertical MP4).
5. A dated queue entry, `cola/marcas/<New York date>/<HHMM>-<format>[-<desk>].json`: marks, data time, renderer command
   and version, files with sha256, check result, outputs, valve, standing row, decision and the line command.
6. The gate: the valve `PUBLICAR_DEEDEE` is on AND a row of `si_permanente.json` covers the format at that minute.
7. Live only: one piece per platform in `cola/aprobar/<slug>/`, `aprobar.preparar`, one row signed `permanente` that
   names the standing row, then `publicar.py --modo publicar` for that platform. The line checks everything again.

## Commands

```
python3 earn/naos/motor/marcas/remitente.py marcas 2026-12-14                      # the slots of a day
python3 earn/naos/motor/marcas/remitente.py dia 2026-12-14 --salida /tmp/x \
   --datos <renderers>/fixtures/calentamiento/regimen5/mesa/contienda --desfase-dias 3 --suponer-valvula on   # dry day
python3 earn/naos/motor/marcas/remitente.py despertar --salida /tmp/x             # one dry wake, now
python3 earn/naos/motor/marcas/remitente.py despertar --de-verdad                 # live: stops unless the valve is on
```

`--desfase-dias N` is a replay: the renderers read the data N days before the mark. A replay never posts.

## How it runs: the Action `marcas.yml`, checked by a recurring session

N chose the host on 11-dec-2026, round 27: "actions and a recurrent session shouyld check all psoting for both naos and
dd". The Action posts; a recurring session (set up by the coordinator) reads what it did.

- **When.** One cron line, `15,45 * * * *` UTC: 15 minutes before every :00 and :30. New York is a whole number of hours
  from UTC, so it lands 15 minutes before every New York half hour in winter and in summer. The job works out its mark
  (`remitente.py plan`: now plus 15 minutes, floored to the half hour), installs the render tools only if something is due,
  waits until the mark (`despertar --esperar`), then renders, checks and posts. A run that reaches its mark late posts at
  once and logs `LATE` with the minutes; each queue entry keeps `tarde_min`. `workflow_dispatch` takes a `marca`
  (HH:MM New York today, or an ISO UTC time) so an outside pinger can fire it.
- **No repeats.** The queue on `main` is the sender's memory: a mark or a desk round already there is skipped, rounds
  older than 2 hours are never called, and a call's slug comes from its round, so the line's claim tag stops a second post
  of the same piece even when two runs overlap.
- **Valve.** With `PUBLICAR_DEEDEE` off the job stops at its first step, logs `valve off` and writes nothing.
- **What it writes.** Committed to `main` (cpe-engine is public, so the recurring session reads it with no token), the way
  `publicar.yml` saves: `earn/naos/cola/marcas/<New York date>/<HHMM>-<format>[-<desk>].json`, the ledger
  `earn/naos/medicion/publicar.csv`, `instagram/publicados.csv` (the `permanente` rows and the links), and the line's
  error and container files. Never media, never the n-system or Pages checkouts.
- **Commits a day.** One per run that recorded something; runs with nothing due write nothing. Monday to Thursday: 19
  mark runs plus 0 to about 10 runs for trade calls that fall between marks, so 19 to about 29. Friday 16 to about 26
  (15 marks and the close). Saturday 1 to about 11 (the close and calls). Sunday 4 to about 14. Valve off: none.
- **Scheduled runs start only from `main`**, so nothing fires before N merges the PR.

### The n-system read token (N does this once; never in the repo, never in chat)

1. GitHub, signed in as hardlypythonnmr: Settings > Developer settings > Personal access tokens > **Fine-grained tokens**
   > Generate new token.
2. Name: `cpe-engine reads n-system`. Expiration: 1 Feb 2027 (after the season ends on 12 Jan). Resource owner:
   hardlypythonnmr.
3. Repository access: **Only select repositories** > `hardlypythonnmr/n-system`.
4. Permissions > Repository permissions > **Contents: Read-only**. Leave everything else at No access (Metadata:
   Read-only is added by GitHub on its own).
5. Generate token and copy it (GitHub shows it once).
6. cpe-engine on GitHub > Settings > Secrets and variables > Actions > **Secrets** tab > New repository secret. Name
   `N_SYSTEM_LECTURA`, paste the token as the value, Add secret.

Without it the job fails with "The secret N_SYSTEM_LECTURA is missing" and renders nothing. The workflow reads n-system's
branch `claude/modest-thompson-hos9xv` (the renderers and the contest logs); when the contest moves to another branch,
change `ref` in `.github/workflows/marcas.yml`. The token is never written to the checkout (`persist-credentials: false`).

## Known gaps

- No roundup renderer: the 08:30 roundup is the 08:30 board.
- Mark boards use `cierre.py --marca <key>` (added by the redesign pass on 11-dec; the slot-to-key map is
  `marcas.json` `clave_renderer`). Without `--marca`, a board within 90 minutes of 00:00 UTC (19:00 and 20:00 New York)
  renders as "Day n close". If the pass renames the flag, every board logs a render error until the map follows.
- Stories (N, round 27: "Yes, draw them"): the demo line and DYOR go on the Story still, which is studio work in the
  n-system renderers. Until a Story still's `numeros.json` carries `"aviso_en_cuadro": true`, every Story (boards and
  trade calls) is held (`aviso_en_cuadro()` in `remitente.py`, marked TODO). Carousels, Reels and Shorts carry the lines
  in their post text and go.
- The Reel and Short MP4s are silent.
- Room-made pieces: the sender only sees what a room delivers to `entregas/`; it never makes them.
