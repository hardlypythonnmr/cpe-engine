# The mark sender of Hallucinated Alpha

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

## How it should run (proposal; no schedule exists, and none is created by this code)

RULES section 2 forbids crons that produce or publish; the standing-yes clause (D-674) names this sender as the one
exception, for formats with a standing row. GitHub Actions cron is out: one-off crons ran 6 to 8 hours late on 4 to
6 Dec (`PUBLICAR.md` 4c). Three ways, best first:

| Way | How | For | Against |
|---|---|---|---|
| A. A small VM (the Oracle VM the desk design already wants) | systemd timer `OnCalendar=*-*-* *:00,30:00 America/New_York`, `Persistent=false`, runs `remitente.py despertar --de-verdad` from clones of cpe-engine and n-system; DD keys and the Pages token as VM secrets | exact to the minute; keys local, so `publicar.py` posts from the VM with no dispatch and no push to main per post | N has to create the VM and copy the DD keys there (his) |
| B. A long-running session loop | a Claude session that wakes itself at :00 and :30 and runs the wake | no new machine | DD keys are cpe-engine secrets only, so every post dispatches `publicar.yml`, and the Action reads the piece and its row from `main`: about 40 to 55 pushes to `main` a weekday; sessions end, compact and miss wakes |
| C. A scheduled task (claude-code-remote trigger) every 30 minutes | the same command | no machine | the same dispatch and push to `main`, and trigger lateness was not measured |

Recommended: A. Until it exists, B covers the first days.

## Known gaps

- No roundup renderer: the 08:30 roundup is the 08:30 board.
- Mark boards use `cierre.py --marca <key>` (added by the redesign pass on 11-dec; the slot-to-key map is
  `marcas.json` `clave_renderer`). Without `--marca`, a board within 90 minutes of 00:00 UTC (19:00 and 20:00 New York)
  renders as "Day n close". If the pass renames the flag, every board logs a render error until the map follows.
- The frames carry no demo line and no disclaimer. Carousels, Reels and Shorts carry them in the post text; a Story has
  no post text through the API, so every Story (boards and trade calls) is held until the renderer draws them and says
  so in `numeros.json` (`aviso`).
- The Reel and Short MP4s are silent.
- Room-made pieces: the sender only sees what a room delivers to `entregas/`; it never makes them.
