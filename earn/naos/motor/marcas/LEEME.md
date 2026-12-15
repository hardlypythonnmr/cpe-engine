# The Season 1 sender of Hallucinated Alpha (plan v2.1)

What this is: the code that posts Hallucinated Alpha's code-made Season 1 pieces (Pilot against Allocator, 15 Dec 2026 to
13 Jan 2027) through the single publishing line, once N's standing yes v2 (SY-3) covers them. Who reads it: Lauren
(infrastructure hat), the workshop and the renderer lines in n-system. Source: N, 14-dec-2026 ~21:45Z, "Update it to v2";
~22:04Z, the report card, "Its own post"; n-system `earn/content-production-enterprise/atc/lanzamiento/PLAN-temporada-1.md`
v2 (commit 37db05d3) and v2.1 (commit 4e914867), sections 4.1 and 4.3.

| Part | Path |
|---|---|
| The slots, the formats and what each posts where | `marcas.json` |
| N's standing yes, with his words and dates (only N adds or withdraws a row) | `si_permanente.json` |
| The SY-3 draft (plan 4.3), which no code reads | `si_permanente_borrador.json` |
| The sender | `remitente.py` |
| Its tests (no network, no n-system) | `prueba_remitente.py` |
| The Action | `.github/workflows/marcas.yml` |
| The ticks Claude pushes to run it | `earn/naos/cola/disparos/<New York date>/` |

## The slots

New York time, which is EST (UTC-5) the whole season, so every slot is a fixed UTC time.

| New York | UTC | Format key | Piece | Outputs | Renderer |
|---|---|---|---|---|---|
| 08:30 daily | 13:30 | `primera_llamada` | First call: Pilot's first real call (a `piloto/decisiones.jsonl` row `tipo` "agent") from the day's start to the slot, with its odds, as logged; or "no call yet" | IG Reel, YT Short | `primera.py` (when it declares the contract) |
| 19:30 daily to 12 Jan | 00:30 next day | `cierre_1v1` | The close: the day from the record, from the board the tick made after 7 PM | IG Reel, YT Short | `cierre.py` / `cierre_1v1.py` |
| Sunday 20:00 | Monday 01:00 | `semana_1v1` | The week's scoreboard | IG carousel (6 slides), YT Short | `semana.py` / `semana_1v1.py` |
| Sunday 20:30 | Monday 01:30 | `boleta` | Pilot's report card: each call closed that week, its odds against what happened, Brier against the base rate | IG carousel, YT Short | `boleta.py` (named in `marcas.json`; skipped until it lands) |
| 08:50 and 16:40 daily, 16 Dec to 13 Jan | 13:50 and 21:40 | `historia_punto` | The trade checkpoint Story (D-677): both desks' equity, percent since the 7 PM close, season high and fall, the orders filled in the window (from the 7 PM close, then from 08:50) | IG Story (JPEG 1080x1920, no caption) | `historia_punto.py` (n-system, `historias.punto`) |

The two checkpoint Stories are the one exception to "no schedule": `.github/workflows/historias-punto.yml` fires a cron 3
hours before each slot, waits until 14 minutes before it and dispatches this workflow with the slot (N, 15-dec-2026
~17:10Z, "Yes, all 5 kinds", standing row SY-4; RULES section 2: the mark sender's cron, only for a format with a
standing row). Their freshness: each desk's newest equity row at or before the slot is at most `punto_edad_max_min` (90)
old.

On Tue 15 and Wed 16 the first call and the close go on N's word in his conversation and the 10 AM batch (plan 4.1); the
sender, once merged, renders and checks them and holds them, since no standing row covers a v2 key yet. Day 30's close
(13 Jan) is the final board (`final.py`) and has no key here yet. Room pieces (trailer, cold open, explainer, School,
asset, graveyard, longs) never go through this sender: N approves them in his 10 AM batch, and at their time a piece tick
(below) dispatches the line, which checks his approval row as it always does.

## What it does at a slot

1. **The renderer.** The one file in n-system `channels/trading-desk/renderers` whose module-level literal
   `CONTRATO_1V1` names the format (read with `ast`, never run), or the file `marcas.json` names for it. None, or two:
   REFUSED, exit 3. `boleta`: while `boleta.py` has not landed the slot is skipped (`resultado` "saltado", exit 0), as plan
   v2.1 says; landed without the contract, it is refused.
2. **Fresh files.** The close, the scoreboard and the report card need `1v1/marcador_1v1.json` made at or after the day's
   end (00:00Z) and no later than 60 minutes after it (the close) or 120 (Sunday's two). The first call needs either a
   real call on record before the slot or Pilot's last wake before the slot in `piloto/nucleo.json` `slots_hechos`, so
   "no call yet" is true. Not fresh: in the Action a later checkout tries again; on the last try, REFUSED.
3. **The render.** The renderer runs as a CLI in its own process, with an allowlisted environment (no token, key, secret
   or OAuth value under any name). Its exit 3 is a refusal: no post.
4. **The number check** (below). Any failure: REFUSED, exit 3.
5. **The outputs per platform**, with the line's own checks: captions within 2,200 characters and 30 hashtags with "link
   in bio" (ig.py), carousels through `registro.fallas_laminas`, video 9:16, H.264 or HEVC, AAC, 3 s or more, a Reel up to
   90 s with the moov atom first, a Short up to 180 s with a title of 1 to 100 characters.
6. **The queue entry**: `earn/naos/cola/marcas/<New York date>/<HHMM>-<format>.json` with the renderer, the template
   version, the check result, the figures accepted on the renderer's source only (`solo_fuente_del_renderer`), the
   outputs with their sha256, the gate and the decision.
7. **The gate.** It posts only when all hold: the valve `PUBLICAR_DEEDEE` is on; a row of `si_permanente.json` `filas`
   covers the format at the slot and at the latest minute a platform posts it; that row's `plantillas[<format>].version` is
   this renderer's template version. Otherwise the piece is held (`retenido`), exit 0.
8. **Live only**: one piece per platform in `earn/naos/cola/aprobar/<slug>/` with `"sintetico": true` (Instagram's AI
   info, YouTube's synthetic media), `aprobar.preparar`, one gate row per channel signed `permanente` naming the standing
   row, N's words and the template. A Reel's text opens with its Short's title (aprobar refuses a Reel without it). The
   sender posts nothing itself: the Action commits the pieces to `main`, then `remitente.py linea` dispatches
   `publicar.yml` for each, one at a time, Instagram first (2 minutes after staging), then the Short (publishAt 30
   minutes after staging). `publicar.yml` starts at the minute it posts, so the valve, N's rows (withdrawn, format, in
   force) and `main` are read then, with the hash and the claim. Each run's result goes into the queue entry
   (`linea_resultado`).

A slot reached more than 60 minutes late is refused and never back-filled. A slot already in the queue on `main` is never
repeated.

## The 1v1 contract (for the renderer lines)

What a renderer does so the sender can post it. Until a renderer does all of this, its slots are refused (exit 3).

1. **Declare.** At module level of the file the sender runs:
   `CONTRATO_1V1 = {"formato": "<key>", "carpetas": ["<n-system folder>", ...]}` with the folders it reads beyond
   `marcas.json` `n_system.carpetas` (the renderers, `rooms/studio/navegador`, contest `1v1/`, `piloto/`, `asignador/`):
   for example `earn/content-production-enterprise/atc/lanzamiento/arte/semana-1`, `atc/lanzamiento/hacer`,
   `library/videos-2026-12-14`. Only folders under `earn/content-production-enterprise/` or the contest folder, never
   `datos/full` or `cache_sellado`. Optional `"plantilla": [...]`: the template's files, relative to the renderers folder.
   One file per key. `cierre.py` and `semana.py` hand over to their `_1v1` files, so either may declare. Optional
   `"plantilla_fuera": [...]`: the files (or folders) outside the renderers folder that make the template, n-system
   relative, each inside one of its `carpetas`; they replace the whole declared folders in the version, so a day's data
   or another room's work in the same folder never moves it. One entry outside its folders: the whole folders count.
2. **CLI.** `--datos <contest folder> --ahora <slot, ISO UTC> --salida <folder>`. Exit 3 with a line `REFUSED: <why>` when
   the record cannot carry the piece (the report card: when no call closed that week). Exit 1 on a failed frame check.
3. **Files** in `--salida`: `<id>.mp4` (9:16), `<id>.png`, `<id>-feed-<k>.png` for a carousel (1080x1350, 2 to 10),
   `<id>.srt`, `<id>.numeros.json`.
4. **`numeros.json`.** `numeros`: every figure the frame draws, as `[label, value]` pairs (td_1v1), `[label, value, source]`,
   or `{"que", "valor", "fuente", "dibujado"}` (arcade_s1; `"dibujado": false` is not drawn); the report card adds
   `"fila"`: the postmortem's `signal_id`. `aviso_en_cuadro`: `true` or `{"ok": true, "lineas": [{"t": ...}]}`, with the
   legal text in `aviso` or the lines; it must hold "Demo account, simulated dollars." and "Not financial advice. DYOR.".
   `texto_post` (or `caption_post`): the post text, ending with "Demo account, simulated dollars. Not financial advice.
   DYOR."; without one the sender posts the burned captions joined. `captions` or the `.srt`. `seco` or `fixture` on any
   render from invented files (never posted live). `reglas.pasa` from `reglas_reel.mjs`.

## The number check

It fails closed. The sender re-derives each figure below from the 1v1 files with its own formatters (copied from the
renderers' rules; it never runs their code) and compares it with what the frame draws. Labels compare without case.

| Format | Labels the sender re-derives | From |
|---|---|---|
| all but the first call | `<Desk> equity`, `<Desk> minus its no-agent twin (G1)`, `<Desk> season in dollars`, `<Desk> return`, `Lead in dollars`, `The board's call (per unit of risk)` | `1v1/marcador_1v1.json`: `mesas`, the duel of the rule N picked (`ganador.regla`, else `1v1/regla.json`, else "desk") |
| `cierre_1v1` | `Day`, `<Desk> today` (against the previous close's tick), `<Desk> fall from its season high`, `<Desk> orders sent today`, `Pilot skips today`, `Pilot's calls taken today` / `skipped today`, `Pilot's first call, odds`, `Each book at the start`, `Allocator weight, <Sleeve>`, `The record's fingerprint (sha256, first 12)` | `<desk>/equidad.jsonl`, `<desk>/estado.json` envelope, `<desk>/envios.jsonl`, `piloto/decisiones.jsonl`, `asignador/decisiones.jsonl` (first accepted CIO row) or `cio_estado.json`, `1v1/inicio.json`, the raw journal lines before the close |
| `semana_1v1` | `Week`, `<Desk> worst fall from its season high`, `<Desk> return per unit of fall` | `1v1/marcador_1v1.json` |
| `primera_llamada` | `day`, `date`, `call`, `market`, `odds`, `wake`, `wake HH:MMZ`, `sleeve`, `signal price`, `stop`, `stop distance`, `lean`, `size`, `skips used` | `piloto/decisiones.jsonl` (the first agent row of the day), `piloto/nucleo.json` (`episodios`, else `insts` with the same `signal_id`) |
| `historia_punto` | `<Desk> equity`, `<Desk> since the 7 PM ET close` (or `since the season start`), `<Desk> season high`, `<Desk> fall from its season high`, `<Desk> orders filled in the window` (distinct ordId, ts in (window start, slot]), `<Desk> bought|sold <ASSET>, average fill price` (a fill the files do not give fails), `the time of the row read`, `the window starts` | `<desk>/equidad.jsonl` (the newest row at or before the slot, the row at or before 00:00Z), `<desk>/fills.jsonl` (never `<desk>/seco/`), `1v1/inicio.json` |
| `boleta` | per row (`fila`): `odds`, `outcome`, `market`, `side`, `day`; then `Brier`, `Brier skill`, `lambda`, `days`, `calls closed`, `hits`, `expected hits` (rows with odds, `stated.p_win`, only), `closed with no odds` (the default's and a plan's rows); the week's rows closed from the later of Day 1's start and the close 7 days back, to the close | `piloto/postmortems.jsonl`; `1v1/marcador_1v1.json` `mesas.piloto.aprendizaje.agentes.pm` |

Required: the close draws Day, both equities, both twin gaps, both percents today, both falls, the lead and the board's
call; the scoreboard both equities, both season dollars, both twin gaps, both worst falls and the call; the first call the
day and, when there is a call, the call, the market and the odds; the report card the Brier and at least one odds with its
row. Any other figure with a digit passes only with the renderer's named source (`fuente`), and the queue entry lists it
(today: the close's posting time from the calendar, the stop in ATR, the lean range, the skips a day). Every figure in the
captions, the post text and the title must be drawn or given by the files; "Day n" may name the piece's day or the next,
"Week n" the piece's week or the next. Checked on 14 Dec against the renderer lines' own samples (close Day 1 and Day 5,
scoreboard week 1, first call take, skip and refused, on their fixtures): no failure.

## The gate and SY-3

No row of `si_permanente.json` covers a v2 key today, so every piece that passes is held. SY-1 and SY-2 (11 Dec) cover
the old formats, which this sender no longer has. N signs SY-3 only after he has seen one real first call and one real
close, and after this sender has merged (Wed 16 Dec evening at the earliest); the scoreboard and the report card also need
his word on their first instances (Sun 20). When he signs, in one PR he merges: the row moves from
`si_permanente_borrador.json` into `filas` with his literal words, when and where he said them, and per format the
renderer, the template version and the sha256 of the instance he approved (`remitente.py plantillas` prints each format's
renderer and version from an n-system checkout). A format whose version is null stays held. A changed template (any file
of the renderer, the modules it imports, its words, `comun/`, `escenas/`, `arcade/`, `s1/`, or a folder it declares
outside the contest) has a new version and is held until N approves one new instance. The workshop never fills
`palabras` and never signs a row.

## Commands

    python3 earn/naos/motor/marcas/remitente.py marcas 2026-12-20                 # the slots of a New York date
    python3 earn/naos/motor/marcas/remitente.py plantillas --renderers <dir>     # each format's renderer and version
    python3 earn/naos/motor/marcas/remitente.py dia 2026-12-20 --salida /tmp/x --datos <contienda> --renderers <dir> \
            --suponer-valvula on                                              # a whole day, dry: renders, checks, holds
    python3 earn/naos/motor/marcas/remitente.py despertar --objetivo 2026-12-20T00:30:00Z --salida /tmp/x
    python3 earn/naos/motor/marcas/remitente.py disparos 2026-12-20 --desde 19:30 --raiz <checkout>   # the ticks of slots
    python3 earn/naos/motor/marcas/remitente.py pieza --slug <slug> --donde instagram,facebook --cuando 2026-12-15T17:00:00Z \
            --raiz <checkout>                                                 # the tick of an approved piece
    python3 earn/naos/motor/marcas/remitente.py faltan 2026-12-20                # slots whose window closed with no queue entry
    python3 earn/naos/motor/marcas/prueba_remitente.py                         # the tests

Exit codes: 0 ran (held, skipped, sent, or nothing due), 3 refused, 1 an error. A dry run never stages a piece for the
line and never writes in n-system or in `earn/naos/cola`.

## How it runs: ticks Claude pushes to `main`

N, 14 Dec ~22:55Z: the line "needs to run from claude not from me"; then "Tonight and the season (Recommended)". The
session's proxy refuses the Actions dispatch API, and timed crons ran 26 to 142 minutes late since 8 Dec (median 77), so
nothing here uses `schedule`. A push to `main` starts a workflow in seconds (22:58Z, the one-off of 9da150ca5).

- **The tick.** One small JSON file per mark under `earn/naos/cola/disparos/<New York date>/` (data: a tick runs no code):
  - a slot, `<HHMM>-<format>.json`: `remitente.py disparos <date> [--desde HH:MM] [--hasta HH:MM] --raiz <checkout>`;
  - a room piece N approved, `<HHMM>-<slug>-<platforms>.json`: `remitente.py pieza --slug <slug> --donde <platforms>
    --cuando <the time N approved for that platform> --raiz <checkout>`; platforms are `youtube`, `instagram`, `facebook`
    or `instagram,facebook` (one run of the line, Facebook after Instagram).

  The bytes are fixed by the mark (sorted keys, no clock, no author), so a second pusher writing the same tick has nothing
  to commit. A second try inside the window is the same file with `--intento 2` (the changed file runs again).
- **The push run.** `leer` checks every tick the push added or changed (`remitente.py ticks`): it sits where its time and
  name put it, it is byte for byte what the writer writes, it names a v2 slot of `marcas.json` or a valid piece, its
  window is open, and it waits 3 h 40 min at most. A refused tick fails `leer`; the others still run. Then one
  `disparar` job per tick (its own concurrency group) waits for its minute and dispatches the run that posts:
  - a slot: this workflow with `marca=<slot>`, 12 minutes before the slot;
  - a piece: `publicar.yml` (`modo publicar`, `seco false`) 2 minutes before its time; YouTube as soon as the tick lands
    and no later than 20 minutes before (the upload carries publishAt; the line refuses under 15).

  It then watches that run and ends as it ended. The push run holds no secret and posts nothing itself.
- **One post at a time.** `publicar.yml` has one concurrency group, `publicar`, where a waiting run is replaced by the
  next one. `remitente.py despachar` (pieces) and `linea` (a slot's pieces) dispatch only when no run of it is queued or
  going (60 minutes at most), and dispatch again a run that was replaced before any job started, never after its window.
  A staged piece whose run failed can go again inside its window with a piece tick (`remitente.py pieza` with its slug and
  time): it is an approved piece on `main`, and the line checks it as any other.
- **The slot run** (`workflow_dispatch`, from `disparar` or from N by hand): the valve (off: it logs "valve off" and
  stops); `plan` (is the slot still due: the queue on `main` is the memory); the render tools (ffmpeg, Pillow, numpy and
  scipy for the bed, Chromium through Playwright); `esperar` until the slot; `main` again, so N's rows and the queue are read as of the
  slot (it fails closed); the read-only n-system checkouts (`carpetas`, then the folders); `despertar --objetivo <slot>
  --de-verdad`, which stages the pieces that pass. Files not fresh yet: a new checkout 5 minutes later, then 7 more, and
  the last try (`--ultimo`) refuses. The staged pieces, the queue and the ledgers are committed to `main` (tick folders
  older than 3 days are removed in the same commit); then `linea` dispatches `publicar.yml` for each piece and the results
  are committed to the queue entry. The job holds no channel key.
- **Windows.** A slot runs from its minute to 60 minutes after it; an Instagram or Facebook piece from 2 minutes before its
  time to 60 after (`--hasta-min`, 60 at most). Outside its window a tick is refused and nothing is
  back-filled.
- **Duplicates.** Each tick is one job with its own concurrency group, so a second copy waits; the slot's second run finds
  the slot in the queue, and the line refuses a piece whose claim is taken. The valve, N's approval row, the hash and the
  claim are the line's, unchanged.
- **Results**, read-only: `gh api repos/hardlypythonnmr/cpe-engine/commits/<pushed sha>/check-runs` lists `leer` and
  `disparar <date>-<HHMM>-<name>` with their conclusions; each `disparar` summary names the run it dispatched. Then the
  queue entry `earn/naos/cola/marcas/<date>/<HHMM>-<format>.json` (sent, held, skipped or refused, and why; each
  `publicar.yml` run and its conclusion under `linea_resultado`),
  `earn/naos/medicion/publicar.csv` and `earn/naos/motor/instagram/publicados.csv`. A `disparar` success means the run
  ended without a refusal: a slot held by the gate is a success, and its queue entry says "retenido".
  `remitente.py faltan <date>` lists the slots whose window closed with no queue entry (exit 3).
- **Settings it reads** (N's, never changed by the workshop): the valve `PUBLICAR_DEEDEE` (a repo variable) and the secret
  `N_SYSTEM_LECTURA` (a fine-grained token, n-system Contents read-only, kept out of the checkouts). The channel keys and
  the Pages repo stay with `publicar.yml`.
- **Nothing runs before N merges**: the workflow starts only on a push to `main` under `earn/naos/cola/disparos/` or on
  N's dispatch.

### Who pushes (proposal; the main desk sets it up on N's word)

| Mark, New York | What is pushed | Pushed by | Backup |
|---|---|---|---|
| 08:30 first call | `disparos <date> --desde 08:30 --hasta 08:30` | a Claude scheduled task of the main desk, 07:50 | the same task, 08:10 |
| 12 PM, 2 PM, 4 PM room pieces | `pieza` for each post N approved for that time (YouTube may go right after the batch) | the task, 40 minutes before each | 20 minutes before |
| 19:30 close (Sunday: with 20:00 and 20:30) | `disparos <date> --desde 19:30` | the task, 18:50 | 19:10 |

Each run of the task pulls `main`, writes the ticks, commits and pushes (fetch and merge on a refusal, never force),
then reads the push's check-runs. A backup run finds the same bytes already on `main` and pushes nothing. If both runs
miss, the window closes and nothing posts; the next run reports it (`faltan`) and the desk tells N. A tick pushed late
inside its window still posts late, with its minutes late in the queue entry (`tarde_min`).

### The risk N accepted

Whoever can push to `main` can start a post attempt for a v2 slot or for a piece N approved, inside its window. That is
the switch N chose. What still holds: a tick is data, checked against the writer's exact bytes and the slot calendar; it
runs nothing outside a window; for a slot, a standing row of SY-3 and the template version N approved; every post goes
through `publicar.yml`, which reads the valve and N's rows at its minute and checks the approval row, the hash and the
claim; and nothing is ever posted twice or back-filled.

## Known limits

- **No renderer declares the contract yet** (14 Dec, 23:00Z): every first call, close and scoreboard is refused with exit
  3 until the renderer lines add `CONTRATO_1V1`; the report card is skipped until `boleta.py` lands.
- **A slot's pieces go one after the other.** The Reel posts about 4 minutes after staging (a `publicar.yml` run); the
  Short's upload follows and goes public 30 minutes after staging. A run of another piece already going makes them wait.
- **The template is pinned at staging**, against `main` as of the slot; when it posts, the line re-reads N's row
  (withdrawn, format, in force), the hash and the claim, and not the template version.
- **A waiting `disparar` job holds a runner** until its minute (3 h 40 min at most); the repo is public, so the minutes are
  free; the account's limit on jobs at once (20 on GitHub Free) bounds how many wait together.
- **The piece ticks come from the batch's approval rows by hand**: no command reads the approval book yet.
- **Retries cover about 12 minutes.** A tick that commits its board later than that refuses the slot; nothing back-fills it.
- **Figures on the renderer's source only** (rules constants, the calendar) are listed, not re-derived.
- **"Link in bio."** is added to an Instagram text that lacks it, because ig.py refuses a Reel or a carousel without it.
- **A carousel with one image** goes as an Instagram image.
- **Day 30's final board** (`final.py`) has no key.
