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

## The slots

New York time, which is EST (UTC-5) the whole season, so the crons are fixed UTC.

| New York | UTC | Format key | Piece | Outputs | Renderer |
|---|---|---|---|---|---|
| 08:30 daily | 13:30 | `primera_llamada` | First call: Pilot's first real call (a `piloto/decisiones.jsonl` row `tipo` "agent") from the day's start to the slot, with its odds, as logged; or "no call yet" | IG Reel, YT Short | `primera.py` (when it declares the contract) |
| 19:30 daily to 12 Jan | 00:30 next day | `cierre_1v1` | The close: the day from the record, from the board the tick made after 7 PM | IG Reel, YT Short | `cierre.py` / `cierre_1v1.py` |
| Sunday 20:00 | Monday 01:00 | `semana_1v1` | The week's scoreboard | IG carousel (6 slides), YT Short | `semana.py` / `semana_1v1.py` |
| Sunday 20:30 | Monday 01:30 | `boleta` | Pilot's report card: each call closed that week, its odds against what happened, Brier against the base rate | IG carousel, YT Short | `boleta.py` (named in `marcas.json`; skipped until it lands) |

On Tue 15 and Wed 16 the first call and the close go on N's word in his conversation and the 10 AM batch (plan 4.1); the
sender, once merged, renders and checks them and holds them, since no standing row covers a v2 key yet. Day 30's close
(13 Jan) is the final board (`final.py`) and has no key here yet. Room pieces (trailer, cold open, explainer, School,
asset, graveyard, longs) never go through this sender: they go in N's 10 AM batch.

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
   row, N's words and the template, then `publicar.py --modo publicar --de-verdad`. The line checks the row again.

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
   One file per key. `cierre.py` and `semana.py` hand over to their `_1v1` files, so either may declare.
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
| `boleta` | per row (`fila`): `odds`, `outcome`, `market`, `side`, `day`; then `Brier`, `Brier skill`, `lambda`, `calls closed`, `hits`, `expected hits` | `piloto/postmortems.jsonl`; `1v1/marcador_1v1.json` `mesas.piloto.aprendizaje.agentes.pm` |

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
    python3 earn/naos/motor/marcas/prueba_remitente.py                         # the tests

Exit codes: 0 ran (held, skipped, sent, or nothing due), 3 refused, 1 an error. A dry run never stages a piece for the
line and never writes in n-system or in `earn/naos/cola`.

## How it runs: the Action `marcas.yml`

- **When.** Four crons, each 15 minutes before its slot: `15 13 * * *` (first call), `15 0 * * *` (the close), `45 0 * * 1`
  (scoreboard), `15 1 * * 1` (report card). `workflow_dispatch` takes a `marca` (HH:MM New York today, or ISO UTC). One
  concurrency group, `marcas`, never cancelled in progress. The 11 Dec schedule (19 marks, four desks) is gone.
- **Steps.** The valve (off: the job logs "valve off" and stops); `remitente.py plan` finds the slot (the oldest not in the
  queue from 60 minutes ago to 20 minutes ahead); the render tools (ffmpeg, node, Playwright with Chromium, Pillow,
  numpy for the bed); the Pages repo; `esperar` until the slot; a read-only n-system checkout of the renderers to read the contracts
  (`carpetas`); a sparse checkout of those folders; then `despertar --objetivo <slot> --de-verdad`. Files not fresh yet:
  a new checkout 5 minutes later, then 7 more, and the last try (`--ultimo`) refuses. The queue, the ledger and the claim
  rows are committed to `main`.
- **Settings it reads** (N's, never changed by the workshop): the valve `PUBLICAR_DEEDEE` (a repo variable), the secret
  `N_SYSTEM_LECTURA` (a fine-grained token, n-system Contents read-only, kept out of the checkouts), the channel secrets
  the line already uses, and the variables `DD_PAGES_REPO` and `DD_PAGES_BASE`.
- **Scheduled runs start only from `main`**, so nothing fires before N merges.

## Known limits

- **No renderer declares the contract yet** (14 Dec, 23:00Z): every first call, close and scoreboard is refused with exit
  3 until the renderer lines add `CONTRATO_1V1`; the report card is skipped until `boleta.py` lands.
- **Retries cover about 12 minutes.** A tick that commits its board later than that refuses the slot; nothing back-fills it.
- **Figures on the renderer's source only** (rules constants, the calendar) are listed, not re-derived.
- **"Link in bio."** is added to an Instagram text that lacks it, because ig.py refuses a Reel or a carousel without it.
- **A carousel with one image** goes as an Instagram image.
- **Sunday's runs share one concurrency group**: if the close's run were still going at 01:15Z, the report card's run
  would replace the waiting scoreboard run and take the scoreboard slot first.
- **Day 30's final board** (`final.py`) has no key.
