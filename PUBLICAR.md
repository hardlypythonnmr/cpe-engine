# PUBLICAR: how Lauren calls the publishing line

One line for every channel: `naos` (NAOS), `deedee` (Hallucinated Alpha, once Dee Dee) and `sara` (Sara Salazar, added
15-dec-2026). The channel is an input. Nothing posts, schedules, takes down or edits a profile any
other way. Lauren runs it only on N's word, one ask at a time.

| Part | Path |
|---|---|
| The registry: accounts, handles, secret and variable NAMES, Pages host, valve | `earn/naos/motor/canales.json` |
| The entry point (all the steps) | `earn/naos/motor/publicar.py` |
| The Action (by hand only, no cron) | `.github/workflows/publicar.yml` |
| Its dry tests (in the battery) | `earn/naos/motor/prueba_publicar.py` |
| The approval and post ledger (N's rows, links of what went out) | `earn/naos/motor/instagram/publicados.csv` |
| The ledger of the line's live runs (created on the first live run) | `earn/naos/medicion/publicar.csv` |
| The old per-channel Actions (do not run) | `archive/github-workflows/` |
| The daily read-only measurement of naos and deedee (posts nothing; sara is not in it yet, `"medir": false`) | `.github/workflows/medir.yml`, `earn/naos/motor/medir_diario.py` |
| Hallucinated Alpha's mark sender, N's standing yes and the marks (code-made formats only) | `earn/naos/motor/marcas/` (`LEEME.md`); the Action `.github/workflows/marcas.yml` (cron 15 minutes before every New York half hour, valve-gated) |

**Status on 25-nov-2026:** `publicar.yml` is on `main` (merged in #137), so it can be dispatched. N decided the same day
(25-nov-2026): a piece goes out with ONE command from a session (section 1), Instagram at a time goes by the
self-removing one-off cron (section 4), and both channels are measured with one daily read (`medir.yml`).

The Action's last step saves to `main` the ledger, `publicados.csv`, `estado.json` and `contenedores.json`. Fixed 26-nov-2026: it
used to leave `contenedores.json` unstaged, so `git pull --rebase` refused four times after the first live Reel; it now stages it and
uses `--autostash` so another stray file cannot block the save.

After the save, a Reel that is out leaves the served Pages site (C1, 14-dic-2026): `accion_reel.py archivar` moves
`assets/reels/<slug>.mp4` to `_reels-publicados/` in the channel's Pages repo (Jekyll skips `_` folders), so the site stays
under GitHub Pages' 1 GB (naos-site was 1.22 GB on 10-dic and its deploys outran the line's 15-minute wait). It moves only a
Reel whose Instagram link is in `publicados.csv`, never a file the site links in `data/` (the invitations), never deletes,
and never fails the run. By hand, for a Reel already out: `python3 earn/naos/motor/instagram/accion_reel.py archivar <slug>
--sitio <checkout of the Pages repo> --seco`, then without `--seco`.

Steps of every run, in order: validate, valve, N's approval, keys, host media on Pages, claim, publish or schedule,
record. A failing check stops the run before anything is written.

## 1. Two ways to call it

**From the Action** (keys live in the repo secrets). The session command dispatches it by itself for the platforms whose
keys the session lacks; by hand it is the fallback. The Action checks out `main`, so it reads the piece, `estado.json`
and the approval row from `main`:

```
gh workflow run publicar.yml -R hardlypythonnmr/cpe-engine \
  -f slug=<slug> -f canal=<naos|deedee|sara> -f donde=<youtube,instagram,facebook> \
  -f cuando=<now|2026-11-25T21:00:00Z> -f modo=<modo> -f seco=true
```

**From a session** (the route Lauren uses; decided by N on 25-nov-2026):

```
python3 earn/naos/motor/publicar.py --slug <slug> --canal <naos|deedee|sara> --donde <...> --cuando <...> --modo <modo>
```

One command for every platform in `--donde`. For each platform the line looks at the environment: when that platform's
keys are present (names in `canales.json`), it runs here; when they are not, it goes to `publicar.yml` in one dispatch
(`gh workflow run publicar.yml -R hardlypythonnmr/cpe-engine -f slug=... -f canal=... -f donde=<those platforms> -f cuando=...
-f modo=... -f seco=...`, the same values as the session run). The output says which platform runs where. Before
anything runs or is dispatched, the session checks the valve and N's approval for every platform; the dispatched run
checks them again. Local platforms run first; if one fails, nothing is dispatched. Dry (no `--de-verdad`) prints the
dispatch command with `seco=true` and never runs it. Each platform goes one way only, and the claim tags
(`reel-claim/<slug>-v<N>` for Instagram, `reel-claim/<slug>-<platform>-v<N>` for the others) are the same tags on the
same remote whichever route runs it, so a session and an Action can never both post one platform. (26-nov-2026: the Claude
session proxy answers 403 to any push of `refs/tags/*`, while the Action can create tags. When the tag cannot be pushed the session
takes the same claim as the branch `claims/<same name>`; both routes look at both refs before taking one, and `aprobar.py` reads
the age of either. A claim branch is a few bytes; a deleted tag or branch is not possible from the session, so Lauren clears old
ones from the GitHub page.) Inside the Action
nothing is dispatched: a missing key stops the run.

The dispatched run checks out `main`, so the piece, `estado.json` and N's approval row must be on `main` first.

The valve from a session: `PUBLICAR_NAOS`, `PUBLICAR_DEEDEE` and `PUBLICAR_SARA` are repo variables, so they are not in a session's
environment. `publicar.py` reads the variable read-only with `gh api repos/hardlypythonnmr/cpe-engine/actions/variables/<name>`
when it is not set in the environment, and prints what it read. Never export the valve by hand in a session: that
sidesteps N's setting. If `gh` cannot read it (the Claude session proxy answers 403 on `actions/variables`), use section 7.

From a session, a live Instagram or Facebook post also needs a checkout of the channel's Pages repo (NAOS:
`hardlypythonnmr/naos-site`, renamed from `naos` on 25-nov-2026; Dee Dee: the repo in `DD_PAGES_REPO`; Sara: the repo in
`SARA_PAGES_REPO`) at `./sitio`, or at the path in `PUBLICAR_SITIO`. The
Action makes that checkout itself.

The rule for both: run it dry first (`seco=true`, or no `--de-verdad`). Show N what it says. Run it live
(`-f seco=false`, or `--de-verdad`) only on his word. A dry run exits 0 when the live run would go, and 3 when a check
would stop it; the output names every check (`ok` or `NO` with the reason) and prints the exact commands.

## 2. Before the first live run of a channel

| What | Who | How |
|---|---|---|
| Open the valve | N | repo variable `PUBLICAR_NAOS`, `PUBLICAR_DEEDEE` or `PUBLICAR_SARA` = `on` (Settings > Secrets and variables > Actions > Variables). Off or unset stops every write mode |
| Put the piece in `por-aprobar` | Lauren | copy the piece to `earn/naos/cola/aprobar/<slug>/` (`pieza.json` and its files), then `python3 earn/naos/motor/aprobar/aprobar.py preparar <slug> --seco`, then without `--seco`. It writes `estado.json` (`por-aprobar`, version, `hash_contenido`, the per-channel hashes) from `pieza.json` and opens no issue. It refuses Fix revisions and a release time that already passed. Then commit the folder on the branch the line runs from and push the media with LFS (`git lfs push origin <branch>`). `abrir` (the GitHub issue) is the retired route. A YouTube piece over 100 MB keeps its video outside git with `video_externo` (section 3) |
| Approve the piece in conversation | Lauren, with N's literal words | `python3 earn/naos/motor/aprobar/aprobar.py mesa <slug> --decision aprobar --version <n> --hash <hash_contenido from estado.json> --decidido-utc <ISO UTC> --cita "<N's words>" --seco`, then the same without `--seco`. The line accepts only this row (via mesa). See `earn/naos/motor/aprobar/LEEME-MESA.md`. Without `--sin-git`, `mesa` pulls and pushes to `main` and refuses any other branch; the Action reads the rows from `main` |
| Keys present | N | the secret names below. Values never go in chat or in a file |

### 2b. Before the first live run of the sara canal

Sara Salazar is an AI-generated persona and says so. The line refuses any sara piece whose `pieza.json` does not say
`"sintetico": true` (check `ia`, nothing is written). These steps are N's. Names only; values never go in chat or in a file.

1. Make her Instagram account a professional account and link it to a Facebook Page in the same business portfolio as
   Hallucinated Alpha.
2. In Business Settings > Users > System users, assign that Page and that Instagram account to a system user. Generate a
   token with `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement` and
   `business_management`.
3. Add the repo secret `SARA_INSTAGRAM_TOKEN` with that token.
4. Create her own Pages repo (public, GitHub Pages on, from `main`). Never use naos-site or Hallucinated Alpha's repo: the
   line refuses both.
5. Add the repo variables `SARA_PAGES_REPO` (owner/repo) and `SARA_PAGES_BASE` (its https Pages address).
6. Add the repo secret `SARA_PAGINA_TOKEN`: a fine-grained token with Contents read and write on that repo only.
7. Optional: the repo variable `SARA_FB_PAGE_ID` with the id of her Page. Without it the line uses the id in
   `canales.json` (`1566111673246442`, her Page "Sara Salazar"). Facebook is on for sara since 15-dic-2026, for images and
   carousels (section 3, "Sara Facebook Page post").
8. Ask Lauren to run `-f canal=sara -f modo=comprobar -f seco=false`. It prints the token's scopes, its Pages and the id
   of her Instagram account. Confirm her handle (the registry has the placeholder `sarasalazar`). Lauren puts the id in
   `canales.json` (`sara` > `instagram` > `user_id`) and the handle in `usuario`, by PR. Until that id is there, every
   write mode stops at the check `cuenta`, before any media is hosted or any claim is taken. `comprobar` works without it.
   Every channel's account id must be its own: the check `cuentas distintas` stops every run if two channels share one.
9. Turn on the AI-generated profile label in the Instagram app (Edit profile). See section 5.
10. Open the valve: repo variable `PUBLICAR_SARA` = `on`. Off or unset stops every write mode.

`modo comprobar` does not test `SARA_PAGINA_TOKEN`. The first live run is the first push to her Pages repo. If it stops at
"no pude empujar", the one-off check `comprobar-pagina-deedee.yml` shows how to probe a Pages token without pushing.

## 3. The cases

**Keys by route** (decided by N, 25-nov-2026: one route from a session). A session's environment holds `INSTAGRAM_TOKEN`,
`GOOGLE_OAUTH_*` and `YOUTUBE_API_KEY`; it does not hold `NAOS_PAGINA_TOKEN`, any `DD_*` or `SARA_*` key or variable.
cpe-engine's secrets hold the Instagram, Dee Dee and Sara keys but not `GOOGLE_OAUTH_*`. So the session command sends
NAOS YouTube from the session and dispatches NAOS Instagram (`modo publicar`), all of Dee Dee and all of Sara to the
Action, by itself. Nobody copies keys between the two.

The one command Lauren uses for a NAOS piece on both platforms (a Short and a Reel, at the time N approved):

```
python3 earn/naos/motor/publicar.py --slug S --canal naos --donde youtube,instagram --modo programar --cuando now --cron
```

Dry first; then the same with `--de-verdad` on N's word. YouTube is uploaded from the session, private with `publishAt`
= the approved time. Instagram gets the one-off cron (section 4) for 5 minutes after that time (on NAOS the Reel
posts even if its Short is not public by then). Then Lauren commits and pushes to `main`: `publicados.csv` (it carries the Short's link the Reel
needs), `medicion/publicar.csv` and `.github/workflows/publicar-una-vez-S.yml`. For a piece whose Instagram part goes
alone (a Reel without a Short, an image, a carousel, a story) and should go now: `--modo publicar`, and the Instagram part
is dispatched at once.

The table lists the Action form of each case; from a session the same flags (`--slug S --canal ... --donde ... --modo
...`) route by themselves. `seco=true` everywhere below; repeat with `seco=false` on N's word. `S` is the slug.

| Case | Command (Action) | Secrets it needs (names) | Variables |
|---|---|---|---|
| NAOS Reel now | `-f slug=S -f canal=naos -f donde=instagram -f modo=publicar` | `INSTAGRAM_TOKEN`, `NAOS_PAGINA_TOKEN`; `YOUTUBE_API_KEY` optional | `PUBLICAR_NAOS` |
| Dee Dee Reel now | `-f slug=S -f canal=deedee -f donde=instagram -f modo=publicar` | `DD_INSTAGRAM_TOKEN`, `DD_PAGINA_TOKEN` | `PUBLICAR_DEEDEE`, `DD_PAGES_REPO`, `DD_PAGES_BASE` |
| Sara Reel now | `-f slug=S -f canal=sara -f donde=instagram -f modo=publicar` (the piece needs `"sintetico": true`) | `SARA_INSTAGRAM_TOKEN`, `SARA_PAGINA_TOKEN` | `PUBLICAR_SARA`, `SARA_PAGES_REPO`, `SARA_PAGES_BASE` |
| Image, carousel or story | same as the Reel; the format comes from `pieza.json` `canales` (`["imagen"]`, `["carrusel"]`, `["historia"]`) | same as the Reel | same |
| YouTube Short (naos, deedee; sara has no YouTube) | `-f slug=S -f canal=<c> -f donde=youtube -f modo=programar -f cuando=<the approved time>` | NAOS: `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REFRESH_TOKEN`. Dee Dee: `DD_OAUTH_CLIENT_ID`, `DD_OAUTH_CLIENT_SECRET`, `DD_OAUTH_REFRESH_TOKEN` | valve |
| YouTube medium or long | as the Short; `pieza.json` carries `formato` (`medio` or `largo`) and `familia` | as the Short | valve |
| Short and Reel of one piece | from a session: `--donde youtube,instagram --modo programar --cuando now --cron` (above) | both sets | valve (and Pages vars for Dee Dee) |
| Instagram at a time N gives | from a session: `--donde instagram --modo programar --cuando <ISO> --cron`; see section 4 | none in the session; the Reel's set in the Action at the time it fires | valve |
| Move a scheduled YouTube video | `-f slug=S -f canal=<c> -f donde=youtube -f modo=mover -f cuando=<new ISO> -f cita="<N's words>"` | the channel's YouTube OAuth | valve |
| Take a YouTube video private (privacy change) | `-f slug=S -f canal=<c> -f donde=youtube -f modo=retirar -f cita="<N's words>"` | the channel's YouTube OAuth | valve |
| YouTube channel text or images | `-f canal=<c> -f donde=youtube -f modo=perfil -f campo=<banner\|descripcion\|palabras\|marca-de-agua> -f archivo=<repo path> -f cita="<N's words>"` | the channel's YouTube OAuth | valve |
| Dee Dee Facebook Page fields | `-f canal=deedee -f donde=facebook -f modo=perfil -f campo=<fb-about\|fb-description\|fb-foto\|fb-portada> [-f opcion=<letter>] -f cita="<N's words>"` | `DD_INSTAGRAM_TOKEN` (and `DD_PAGINA_TOKEN` for images) | valve, `DD_FB_PAGE_ID` |
| First comment of a piece | `-f slug=S -f canal=<c> -f donde=youtube,instagram -f modo=comentario` | the platform keys | valve |
| Facebook Page post | `-f slug=S -f canal=<c> -f donde=facebook -f modo=publicar` (image or carousel after Instagram; a Reel from Pages) | Dee Dee: `DD_INSTAGRAM_TOKEN`, `DD_PAGINA_TOKEN`. NAOS: `NAOS_FB_TOKEN` | valve; `DD_FB_PAGE_ID` or `NAOS_FB_PAGE_ID` |
| Sara Facebook Page post (N, 15-dic-2026: "Turn the engine on for it") | `-f slug=S -f canal=sara -f donde=instagram,facebook -f modo=publicar`, or `donde=facebook` once Instagram has it. Images and carousels only, after Instagram; the piece needs `"sintetico": true`. The line runs `fb_pagina.py publicar S --marca sara`, then sets Meta's AI label on the post (`POST /{post_id}` `is_ai_generated=true`, Graph API v27.0; Meta takes it only when editing a post, so it goes right after the post is created). If the label call fails, the post is out and recorded, the run fails, and `fb_pagina.py etiquetar S --marca sara --de-verdad` sets it again (or N sets it in Meta Business Suite). The line refuses a sara Reel, Story, profile edit or first comment on Facebook; with `donde` empty, Facebook is left out for those and Instagram goes on | `SARA_INSTAGRAM_TOKEN` (the system user token: `pages_manage_posts`, `pages_read_engagement`, `pages_show_list`; seen in comprobar run 49659204571), `SARA_PAGINA_TOKEN` | `PUBLICAR_SARA`, `SARA_PAGES_REPO`, `SARA_PAGES_BASE`; `SARA_FB_PAGE_ID` optional (default `1566111673246442` from `canales.json`) |
| Check the accounts and tokens | `-f canal=<c> -f modo=comprobar -f seco=false` (read only; no valve). For sara with no account id yet it runs `ig.py --marca sara cuenta`: the token's scopes, its Pages with their linked Instagram account, and the account id | the platform keys | none |

From a session, the same with flags: `--slug`, `--canal`, `--donde`, `--cuando`, `--modo`, `--cita`, `--campo`,
`--archivo`, `--opcion`, `--de-verdad`.

What each platform does underneath (library functions the line calls, not copies):
Each channel's media goes to its own Pages repo only. `accion_reel.py` refuses a Pages repo or base that is NAOS's or another
channel's (the Action passes the other channels' `*_PAGES_REPO` and `*_PAGES_BASE` in the slots `v5` to `v8` for that check).
For any channel other than naos it refuses when it cannot read `canales.json`, since the guards live there.

YouTube `youtube/subir.py` (private with `publishAt`), `aprobar.py mover-fecha`, `agente.bajar_shorts` with
`idiomas.quitar_fecha`, `youtube/canal.py`; Instagram `instagram/accion_reel.py` (`datos`, `pagina`, `publicar`) and
`instagram/ig.py`; Facebook `fb_pagina.py`, `dd_perfil.py`; first comment `comentarios/fijar.py`.

### How "cuando" works per platform

- **YouTube**: native scheduling. The video goes up private with `publishAt` = the time N approved (the row's
  `sale_utc`). `cuando=now` means that approved time. If `cuando` names another time, the line stops: use `modo mover`
  for an uploaded video, or approve again with the new time. `publishAt` must be 15 minutes ahead or more; for "right
  now", approve with a time about 20 minutes ahead.
- **Instagram**: no native scheduling. `modo publicar` posts at once (with `cuando` = an ISO time, it starts at most 10
  minutes early and refuses earlier). For a later time, see section 4. With `modo programar`, `cuando=now` means the
  approved time, plus 5 minutes when the piece also has a Short. For "now": `preparar` and `mesa` refuse a
  `sale_utc` that already passed, so set `pieza.json` `sale_utc` to now plus about 20 minutes before `preparar`, approve,
  then fire `modo publicar` before `sale_utc` plus the grace window (3 hours, `registro.GRACIA`), when the row expires.
- **Facebook**: never scheduled by the line; fire `modo publicar` at the time, as for Instagram.

### A YouTube piece whose video lives outside git (`video_externo`, 4-dic-2026)

GitHub refuses files over 100 MB, so a long video (the almanac long is 3.4 GB) cannot sit in `cola/aprobar/<slug>/`. Its
`pieza.json` names the file instead, and the folder keeps everything else (`pieza.json`, `portada.jpg`, `estado.json`):

```
"canales": ["short"], "formato": "largo", "familia": "<a largo family>",
"video_externo": "/absolute/path/to/the.mp4"
```

- Only `"canales": ["short"]` (the YouTube row; medio and largo use it too), and the path must be absolute. `aprobar.py`
  refuses anything else when it loads the piece.
- `preparar`, `mesa` and the gate hash the bytes of that file (one streamed read; about a minute for 3.4 GB), so N's
  approval is of the file that goes up. Run them in the session that holds the file.
- `publicar.py` sends it to YouTube from that session only. It refuses with `video externo: ...` when `--donde` names
  Instagram or Facebook, when it runs inside the Action (`GITHUB_ACTIONS=true`), and when the session lacks the YouTube
  keys (it never dispatches such a piece to the Action). `accion_reel.py` refuses it too.
- `subir.py` uploads every video by the resumable protocol in 32 MiB parts, one part in memory at a time; after a network
  error, a 5xx or an expired token it asks YouTube how much it holds and resumes there. Before the last part it compares
  the sha256 of what it read with the approved one: if the file changed, the last part is never sent and YouTube creates
  nothing. A file under 32 MiB goes in one PUT, as before.
- A long upload outlasts a 10-minute foreground command: run the live command in the background and read its output.

## 4. Instagram at a time: the self-removing one-off cron

**Decided by N on 25-nov-2026** (SOURCE-OF-TRUTH section 10.3, option B): Instagram at a time N names goes by a one-off
cron file. Never a standing cron. From a session (an Action cannot write workflow files):

```
python3 earn/naos/motor/publicar.py --modo programar --slug S --canal <c> --donde instagram --cuando <ISO|now> --cron --de-verdad
```

It writes `.github/workflows/publicar-una-vez-S.yml`: one cron for that minute, day and month, a guard on the year,
one dispatch of `publicar.yml` (`modo publicar`, `seco=false`), then `gh workflow disable` of itself. It needs no key in
the session: the Action it dispatches holds them. The file fires on the slot's day or up to 3 hours after the slot
(latido can start it after midnight). Lauren commits and pushes it to `main` (a scheduled workflow runs
only from the default branch). GitHub can start a cron a few minutes late; the approval row stays valid for 3 hours after
the approved time. After it fired, Lauren removes it: `python3 earn/naos/motor/publicar.py --quitar-cron S`, then commit
and push.

The run at the time goes through every step again (valve, approval, keys, claim). If N changes his mind before the time,
Lauren removes the file (`--quitar-cron S`) and pushes.

### 4b. Instagram at a time, the session way (proposed 26-nov-2026; N decides)

Found 26-nov-2026: the one-off cron for `deviance-g4a` (16:05Z) had not fired by 16:13Z. GitHub starts scheduled workflows
late and sometimes drops them. The session way does not depend on that:

1. Lauren arms a scheduled message in her own session for the approved minute (the Reel's `cuando`), so the session wakes at the time.
2. At that minute she dispatches `publicar.yml` herself through the GitHub MCP tool (`run_workflow`, `ref` `main`, the inputs the
   dry run printed in its `MCP run_workflow {...}` line, `seco: "false"`), then reads the run with `gh api`.
3. The Action goes through every step again (valve, approval, keys, claim), so a dispatch twice is stopped by the claim.
4. The cron stays as the fallback: `--cron` is still written and pushed. Whichever comes first posts; the other finds the claim
   (`ocupada`) or the piece already out (`ya=true`) and posts nothing. After the piece is out, Lauren removes the cron
   (`--quitar-cron S`), commit, push.

The session dispatches on N's word only, like every live run; the scheduled message is a reminder to Lauren, not a publisher.

### 4c. The hourly check for missed crons (N, 7-dic-2026, la planta, cronh: "Sí")

The one-off crons fired 6 to 8 hours late on 4 to 6 dic, after the 3-hour approval window (dtt-the-aux-cord-theirs was lost
on 6-dic; dtt-i-dont-know-ill-find-out went out on 7-dic only by hand). `earn/naos/motor/revisar_crons.py` runs every
hour: for each `publicar-una-vez-*.yml` whose time passed more than 15 minutes ago (and N's approved time too), with no
instagram.com link for that version in `publicados.csv`, a valid mesa approval (`publicar.compuerta_real`), no Reel claim
(or only one proven dead: over 20 minutes old, taken by a `publicar.yml` run that is over and whose "Save to main" step
succeeded, so its link would be on main; B1, 14-dic-2026) and no live `publicar.yml` run of that slug, it dispatches
`publicar.yml` (`modo publicar`, `cuando now`, `seco false`).
Once the link is in `publicados.csv` it runs `publicar.py --quitar-cron S`, commits and pushes. Expired ones are reported,
never dispatched. Dry by default; `--de-verdad` acts. Tests: `prueba_revisar_crons.py`.
`latido.yml` also runs it every beat as `--solo-sin-reclamo --margen-min 45`: only a piece 45 minutes late that no run
ever claimed (its dispatch was lost); it never takes over a dead run's claim.

### 4d. The daily arming step (N, 15-dec-2026: "Build it, tests first (Recommended)")

Until 10 Dec only `republicar_dia.py` wrote NAOS Reel crons, and it stopped at a hard-coded token date. Nothing else armed
them, so most mesa Reels of 11-15 Dec had no cron. `earn/naos/motor/armar_reels.py` is run once a day from a session on
`main` (no schedule; an Action cannot write workflow files):

```
python3 earn/naos/motor/armar_reels.py                                   # dry: the plan, and publicar.py dry per piece
python3 earn/naos/motor/armar_reels.py --de-verdad --valvula-run <run id> # writes the crons, commits by pathspec, pushes main
```

- It arms every NAOS Reel whose approval in force is via mesa, due in the next 48 hours, not out, with no one-off
  cron yet and with its Short uploaded (or Reel-only). It never arms a reaccion-only piece, a Story, a carousel or
  another brand.
- It goes through `publicar.py --modo programar --cuando <T> --cron` only. T is the first 5-minute mark from N's time
  (plus 5 minutes after the Short) that keeps 30 minutes from every other NAOS Instagram piece (D-513, `separacion_ig.py`),
  20 minutes from every other `publicar.yml` dispatch of any channel (the cron line, the "Wait for" time of the ATC
  files and the `cuando` they pass), 11 NAOS Instagram pieces a UTC day at most, 60 minutes before `vence_utc` and
  before the token's end.
- The token's end is read from `instagram/token_estado.json` (the token issued last), here and in `republicar_dia.py`.
  `--ig-hasta` still overrides it there.
- Alarm: a mesa Reel due within 24 hours that is not out, has no cron and was not armed is printed as `ALARMA`.
  With `--de-verdad` it is written to `earn/naos/medicion/publicar.csv` (`modo` armar, `resultado` alarma), and
  `revisar_crons.py` prints it every hour until the Reel has a cron or is out. Exit 2 when there is an alarm.
- Tests: `prueba_armar_reels.py`.

## 5. What N does by hand (no API)

| What | Where |
|---|---|
| Instagram bio, name, profile photo | Instagram app > Edit profile |
| YouTube profile photo (avatar) | YouTube Studio > Customization > Branding |
| Delete or archive an Instagram post | Instagram app > the post > ... > Archive (or Delete) |
| Delete a Facebook Page post | Meta Business Suite |
| Pin a comment (Instagram or YouTube) | in the app or in Studio; the API only posts the first comment |
| Public or unlisted on YouTube (the line only takes private) | YouTube Studio > Content > Visibility |
| Open the valve, add or rotate a secret | cpe-engine Settings > Secrets and variables > Actions |
| Sara's AI-generated profile label | Instagram app > Edit profile > AI-generated profile. Instagram asks this of profiles that feature an AI-generated person (Instagram creators blog, 31-aug-2026). There is no API for it |
| Sara's Stories: AI disclosure | The line sends Meta's AI label (`is_ai_generated`, from `"sintetico": true`) on Reels, images and carousels (on her Facebook Page too, by editing the post right after it is created), and for sara also on the Story container. The Story label is not verified live: if Meta rejects it, the container fails and nothing posts. The first sara Story goes as a dry run that N approves before the live one. Stories of naos and deedee still go without it. Proposed, not built: write the IPTC field DigitalSourceType `trainedAlgorithmicMedia` into every sara image and video file before it goes to her Pages repo, so the files themselves say they are AI made |
| Refresh the NAOS Instagram token (its end is in `instagram/token_estado.json`; the one issued 11-dic ends 2027-02-09) | `python3 earn/naos/motor/instagram/ig.py refrescar`, from a session, with N's go |

## 6. Known limits today

- NAOS YouTube from the Action stops at the keys step: `GOOGLE_OAUTH_*` are not cpe-engine secrets. The session command
  sends it from the session, so this only matters when someone dispatches the Action by hand.
- sara is not in the daily measurement (`canales.json` `"medir": false`): `medir.yml` holds no `SARA_*` key and `medir.py`
  reads only naos and mercury. A later PR.
- Comments and DMs for sara are not built. `comentarios/comentarios.py` knows only `naos` and `dd`.
- Facebook is off for naos and deedee in `canales.json` (`activo: false`, org v3); turning one on is one line there, by PR,
  on N's word. NAOS has no Page id and `NAOS_FB_TOKEN` failed its probe on 23-nov. For sara it is on since 15-dic-2026
  (N: "Turn the engine on for it"), images and carousels only. Her Reels on Facebook, her Page's profile fields
  (`dd_perfil.py` edits only Hallucinated Alpha's Page) and first comments there are not built. Her Page posts share
  `instagram/fb-publicados.csv` with Dee Dee (one slug, one post); `medir.py` reads only `dd-*` slugs from it, so they are
  not measured yet. `fb_pagina.py` refuses a sara piece on the NAOS or Hallucinated Alpha Page (slug and `pieza.json`
  `marca` rules, and her Page id can never be another brand's), and `fb_ronda.py` never takes a sara piece.
- Sara's Facebook AI label is not verified live. Facebook has no AI-label parameter when a Page photo or post is
  created; since Graph API v27.0 (4-nov-2026) `is_ai_generated` exists only when editing a Page post, so the line posts
  and then edits. Between those two calls the post is out without the label for about a second. The first live sara
  Facebook post: check the label on the post before the next one.
- A piece whose `pieza.json` `canales` has both `short` and `reel`: the code still requires the Short to be uploaded
  before the Reel (an old rule, PROD-08.7, that org v3 section 5 lists as stripped; the code removal is not fully
  ported yet). `accion_reel.py datos` needs the Short's `url_short` in `publicados.csv` (on `main`, for the Action).
  On NAOS a Short that is not public only prints a warning and the Reel posts (N, 22-dic-2026: "Post it anyway"); on
  other channels `ig.py` still refuses it. The one command uses `modo programar --cuando now --cron`: YouTube at
  `sale_utc`, Instagram 5 minutes later. On Dee Dee, `modo publicar --donde youtube,instagram` on such a piece stops at
  the Instagram checks (the Short is still private). Instagram and YouTube at the same minute need two pieces: one with
  `canales` `["short"]` and one with `["reel"]`, each approved by N.
- `aprobar.py mesa` needs the piece in `por-aprobar`: `aprobar.py preparar` writes it with no issue (section 2).
- The gate (`registro.verificar`) still accepts old VP and agent rows (`es_auto`) when `subir.py`, `ig.py` or
  `accion_reel.py` are called directly. `publicar.py` refuses any row that is not via mesa. Call the platform scripts only
  through the line.
- The first comment (`fijar.py`) still checks the issue's preview comment, so it refuses pieces approved only via mesa
  until that check is ported.
- Comments (read, reply), voice, music and render stay where they are; they do not post pieces. Measurement is one
  daily read-only run for both channels, `.github/workflows/medir.yml` (decided by N, 25-nov-2026), which replaced
  `dd-medir.yml` and `naos-ig-salud.yml` (archived).
- Dispatching from a session needs `gh` with permission to run workflows on cpe-engine. If the session's proxy refuses
  it, the line prints the GitHub MCP spec (section 7) and exits 4.

## 7. From a session whose proxy blocks the Actions API

Found 26-nov-2026: the Claude session proxy answers 403 on `actions/variables` (the valve) but lets `gh api` read runs
and job logs. Lauren's GitHub MCP tools can dispatch (`actions_run_trigger`, `run_workflow`) and list runs. So:

1. **Valve.** Run the session command dry. When the valve is unknown it prints `MCP run_workflow {...}` with `seco: "true"`.
   Lauren pastes that JSON into the MCP tool, takes the run id from the MCP run list, and runs the same command again with
   `--valvula-run <run id>`. The line reads that run's log itself (read only): the Action prints
   `valvula: PUBLICAR_NAOS=<value> (repo variable, read by this Action run)`. The run must be `publicar.yml`, dispatched on
   `main`, finished, of the same channel, and at most 3 hours old; nobody types the value. A live run writes a `valvula`
   row in `medicion/publicar.csv` with the run's link. Before this change reaches `main`, the old `ok  valvula` check line
   is read the same way, but only when the piece is on `main` (the line prints checks after it finds the piece).
2. **Dispatch.** Every dispatch step prints its `MCP run_workflow {...}` line next to the `gh workflow run` command: owner,
   repo, `workflow_id` `publicar.yml`, `ref` `main`, and the inputs of `publicar.yml` as strings. Live, if `gh` is refused,
   the line exits 4, writes `despacho-pendiente` in the ledger and prints the spec with `seco: "false"`. Lauren pastes it
   into the MCP tool on N's word, then records the run:
   `python3 earn/naos/motor/publicar.py --anotar-despacho <run id> --slug S --canal naos --donde instagram --modo publicar`
   (it checks the run is the live `publicar.yml` run of that piece; it posts nothing).
3. **NAOS YouTube** still runs from the session (`GOOGLE_OAUTH_*` are not cpe-engine secrets). If N adds the three
   secrets to cpe-engine, the whole piece can go through the MCP dispatch.

