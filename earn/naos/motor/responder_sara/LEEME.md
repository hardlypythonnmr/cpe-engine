# responder_sara: Sara answers the comments on her own posts

N, 16-dic-2026: "have her start answering ... now"; then: "do whatever you have to so she answers".

| file | what it is |
|---|---|
| `responder_sara.py` | the runner: reads her posts' top-level comments, picks a line, posts it as a reply (`POST /{comment-id}/replies`) |
| `seguro.py` | what she may answer at all, on every channel and with or without banks (the narrow gate, below). Tests: `prueba_seguro.py` |
| `memoria.py` | who gets nothing (blocked for good, or held) and the notes for N |
| `debate.py`, `debate.json`, `modo_debate.txt` | replies to comments on the debate posts and the private-message invite (below). Tests: `prueba_debate.py` |
| `responder.py`, `replies.json`, `calendario.json` | the sorting rules, the bank of lines (see Voice below) and where she is by date. Copies: the source is n-system `earn/sara/responder/`; change it there, then copy all three |
| `modo.txt`, `modo_dm.txt`, `modo_imagen.txt`, `modo_fb.txt`, `modo_like.txt` | `apagado`, `simulacro` or `enviar`: one switch for Instagram comments (and the master brake), one for Instagram direct messages, one for photos in direct messages (Instagram and Messenger), one for both Facebook rounds (the Action also takes a `modo` input for comments), one for the likes on the comments she answers (Instagram and Facebook) |
| `imagenes.py`, `banco_imagenes.json` | the photo for a DM: 27 photos N passed, cut 4:5, served from the sara-site Pages host (`https://hardlypythonnmr.github.io/sara-site/assets/respuestas/`); the files are not in this repo. `python3 imagenes.py` checks the bank |
| `prueba_responder_sara.py` | 170 checks with a simulated Instagram and Facebook Page: `python3 prueba_responder_sara.py` |
| `.github/workflows/responder-sara.yml` | runs it every 30 minutes, all day (:23 and :53; `latido.yml` starts it too), and by hand |

## What she answers: the narrow gate (22 Dec 2026)

This section wins over anything older below (categories, fallbacks, Close Friends, the 72 hour and 14 day windows).

### What the owner sets up before turning her on

1. **`SARA_LISTA_SAL`** (repository secret): a random text of **16 characters or more**, spaces and invisible characters not
   counted. Required to send. Set it once and never change it: it is the key of the block list's codes.
2. **Private notes (recommended, optional):**
   - Create a **private** repository (for example `owner/sara-notas`), with Issues on. Watch it, so GitHub tells you of new notes.
   - Create a fine-grained token limited to that repository, with **Issues: read and write** and nothing else.
   - In this repository add the secrets **`SARA_NOTAS_REPO`** (`owner/name`) and **`SARA_NOTAS_TOKEN`** (that token). Set both or
     neither. Cella uses the same two.
   - With them, every note and block code goes there. If it cannot be used (one secret missing, token expired, repository not
     private, a failed read or write), **nothing is sent** and the run turns red. Cella is the one exception: her crisis help
     line still goes out, and one public issue says the private notes are failing. Renew the token before it expires.
3. The mode files and the valve (`PUBLICAR_SARA=on`), as below. `modo.txt` turns on every channel whose own mode file says
   `enviar`: comments, Instagram messages, Facebook comments, Messenger, likes and photos.

### Rules

- **A reply goes out only when the whole message is** affection emoji (hearts, loving faces, flowers, fire, sparkles, applause),
  exactly one entry of the closed lists in `seguro.py` (compliments, flirty compliments, greetings and holiday greetings, how are
  you, where are you from, the open story questions), or a sincere "are you real?", which gets the truth: she is virtual (a
  puzzled face with it is fine; "real?" or "bot?" alone count only with the question mark). A digit, a link, a mention, another
  script, any other emoji or one word outside: silence. Asking where she is gets nothing.
- **Risk** (possible minor, self-harm, abuse, violence, threat, sexual disclosure, money or legal): no reply, and that person gets
  nothing more. A risk signal in a DM silences their comments too, because every channel is read before anything is sent.
  Instagram shares the handle between comments and messages; Facebook comments and Messenger give different ids and cannot be linked.
- **What is written down about it:**
  - With the private repository: a note there for every flag, from comments and messages, with the channel, the time, the post's
    link for a comment, and keyed codes that block the person for good. No text, name or handle. Nothing in this public repository.
  - Without it: a flag from a **private message** is noted here, as before (channel, time, keyed codes). A flag from a **comment
    writes nothing anywhere**: no note, no code, no count, no log line. The person stays silenced while the comment is on a post of
    the last 90 days (it is read again on every run); if it is deleted or the post gets older, the block is gone. **N is not told.**
- **Listening:** every run reads the comments and replies, every page, of all posts of the last 90 days that have comments. She only
  answers on the first page of posts (the latest 40 on Instagram, 30 on Facebook) and the first page of comments of each, as before.
  Conversations are read with their latest 20 messages, following every page back to 90 days.
- **Anything else unrecognised:** that person gets nothing while that message is among what is read, however old it is. A sincere
  question from them too.
- **All or nothing:** if any read fails on any channel that is on (error, rate limit, missing permission, no Page id, a mode file
  with a typo, more pages than the limit), that run sends nothing on any channel, likes included, and turns red. What was heard is
  still recorded as above. A permission that is missing for one channel therefore keeps her silent everywhere until it is granted,
  or that channel's mode file says `apagado` (it is then no longer listened to either).
- **The block list** is the keyed codes in the issues labelled `sara-responder` (here and, if set, in the private repository). If it
  cannot be read or written, or the key changed, nothing is sent. To unblock someone, delete the `sara-no:` lines of the note that
  reported them (the codes do not say which line is whose, so a note about several people unblocks them together).
  **Never remove the `sara-clave:` lines, and never delete those issues, without asking the owner: either one unblocks everyone.**
  If the key changed by mistake, put the old `SARA_LISTA_SAL` back.
- **The public log** shows what was read and sent, and errors by class. No count of what was flagged or skipped, and no text, name,
  handle or id.
- **Off:** the Close Friends replies (`CLOSE_FRIENDS`), the fallback line for unclear comments (`TODOS`), votes, thanks, music,
  whereabouts.
- **Adding to a list:** add the whole message to `seguro.py`, never a word; run `prueba_seguro.py`.

## Debate comments and the private-message invite (22 Dec 2026)

Her posts carry takes about men and women. `debate.py` widens the narrow gate for **comments only** (Instagram and Facebook), never
for private messages. Risk is still escalated first, and what matches nothing is still silence.

- Kinds: agrees, disagrees ("not all men"), "women do it too", a light story of their own, asks her opinion. 8 lines each in
  `debate.json`, Spanish and English, each ending in a question, never with the link in bio. Any other language: nothing.
- Escalated on every channel, never answered: violence, abuse, harassment, assault, stalking, control, fear, deep distress
  (patterns in `seguro.py`; they lean towards escalating). Signs of being under 18, insults, hate, manosphere talk, politics,
  cheating and breakups, and long comments get nothing.
- Her question invites a follow-up. Replies inside a thread she answered are not answered, and a follow-up off the lists holds that
  person like any other unrecognised message. **N reads the follow-ups.**
- The invite: about 1 in 4 replies to praise, greetings, "how are you" and debate "what do you think" is instead a line that says her
  private messages are open. Once per account, never under a comment that is escalated or skipped, never where the name or the
  text has a sign of being under 18. Age cannot be checked. What that person then writes in private goes through the narrow gate.
- Switch: `modo_debate.txt`, `enviar` or `apagado`. `apagado` turns off both, leaving the narrow gate as it was.
- These files and the additions to `seguro.py` live here first; n-system `earn/sara/responder/` holds a copy of `debate.py` and
  `debate.json`.

## Voice, sorting and story (N, 21 Dec 2026)

- **Line banks (N, 22 Dec 2026):** `banco_sara.py` composes each reply from `../lotes/sara/` (opener, middle about the post or
  topic, wink), short and flirty, personalised by code with no model call; `replies.json` is the fallback. Every reply ends with
  a wink and about 3 in 5 name the bio (N: "shorter but also always the go to the link wink"), so in this mode the rule below that
  every line names the bio does not hold; a bad day and a boundary get neither, link and content questions always name the bio. A
  possible minor, or something sensitive earlier in a message thread, gets no reply. A weekly session writes the lines: `../lotes/LEEME.md`.
- Lines: paisa Spanish (voseo) and English for every category; Arabic, Hebrew, Russian and Japanese only for greeting, praise, real_ai, whereabouts and ask_needs, and only for short messages with no negation. Anything else in those, and any other script, gets no reply. None of the four was checked by a native speaker.
- Categories: praise, flirty, emoji, greeting, how_are_you, morning, night, wish, good_day, bad_day, miss_you, whereabouts, origin, plans, ask_needs, compute, outfit, link_ask, content_ask, christmas, new_year, vote, money_or_gifts, meet_or_contact, boundary (explicit asks), real_ai, the story threads, privado (DM only) and open (no rule placed it: a neutral question back).
- Her link: every line names the bio except bad_day, boundary and open (`sin_bio`); the output control enforces both directions.
- `calendario.json`: `tramos` fill `{donde}` and `{plan}` by Medellín time, from the content plan of 23 Dec to July. `hilos` answer story questions (red notebook, box, ring, L) only inside their window. If the plan is not armed as written, edit or delete them. Stories in Arabic, Hebrew, Russian and Japanese are not answered.
- Photos: a photo tagged with a place (`sitio` in `banco_imagenes.json`) only goes out while the calendar says she is there.
- Questions back invite answers. This runner answers a comment thread once and a DM conversation once in 24 h, so N reads the follow-ups.

## What it will and will not do

- No model reads or writes anything: every reply is a bank line, so a comment cannot instruct her. Anything not on the closed lists is left alone.
- Honest by construction: "are you real / AI / bot / fake" and "am I talking to a real person" get the AI-generated virtual creator line (the output control rejects a `real_ai` line that does not say AI), with no wink in the banked lines. It is the one exception to one reply per person per 24 h, once, when nothing she said that day told them; a possible minor or a crisis still goes to N instead.
- Never romantic, never declares feelings, never asks for money, gifts, numbers or meetings. Money, gifts, numbers and meeting asks get no reply.
- Minors, crisis, self-harm, abuse, threats, sexual disclosures, loneliness, grief, serious illness, legal and money words are never answered: see the narrow gate above.
- Limits in code: only top-level comments 10 minutes to 72 hours old, on posts from the last 14 days; nothing under a thread she already answered; one reply per person per 24 h; at most 8 per run and 40 per 24 h (counted from her own replies on Instagram, so there is no state file); 20 to 60 seconds between replies.
- She likes every comment she answers, right before the reply (see Likes below). No follows, no mentions.
- Direct messages (N, 16 Dec 2026: "answer comments and messages"): the token has `instagram_manage_messages`, so the same runner also answers DMs through the Page (`GET /{page}/conversations?platform=instagram`, `POST /{page}/messages`, `messaging_type RESPONSE`). Own switch: `modo_dm.txt` (`apagado` | `simulacro` | `enviar`; `enviar` also needs `PUBLICAR_SARA` = on). Only when the person wrote last, 5 minutes to 24 hours ago (Meta's reply window), with text; one automated answer per conversation per 24 hours and none if she or N already wrote in the thread; same bank and sorting (in a DM "the comments" becomes "here"); money, minors, threats and legal words go to N (see the narrow gate). It never prints what people wrote. Needs "Allow access to messages" on in the Instagram app (Settings, Messages and story replies, Message controls, Connected tools).

## Photos in direct messages

N, 16 Dec 2026: "Sara should be posting as well as answering messages even answering messages with images we have created and passed this or are properly cut".

- After the kind text to a DM whose category is praise, flirty, greeting, emoji, link_ask, outfit, whereabouts or content_ask (how_are_you, morning and night use the greeting photos; origin and plans the whereabouts ones), she sends one photo from `banco_imagenes.json` (`POST /{page}/messages`, `recipient {id}`, `message {"attachment": {"type": "image", "payload": {"url": ...}}}`, `messaging_type RESPONSE`). Never for money_or_gifts, meet_or_contact, real_ai, vote, unsure or sensitive messages.
- Which photo: among the photos tagged with the reply's category, a hash of the person's id plus the UTC day number. The same person sees the same photo all day and another one the next day; no model chooses.
- Honest: since 16 Dec (N: the profile already says it) a photo in a DM gets no added AI note. "Are you real" still gets the AI truth, and never a photo.
- Limits: one photo per conversation per 24 h (it rides on the one automated answer, which never goes to a thread she wrote in within 24 h); at most 4 a run (the workflow has 15 minutes for comments and DMs together); at most 30 in 24 h, counted with no state file as the conversations she wrote in during the last 24 h among the 30 most recent (it over-counts text-only answers and N's own, and would under-count if more than 30 conversations moved in a day); 3 to 8 seconds between a text and its photo, 20 to 60 seconds between conversations. If the text fails, the photo is not sent. Never to her own ids. Only https URLs on the sara-site host under `assets/respuestas/`, jpeg or png.
- Not in public comments: the comment reply endpoint (`POST /{comment-id}/replies`) takes a `message` text only, so a comment reply cannot carry an image through the API.
- Private replies to comments (a DM to the commenter, `recipient {comment_id}`): left out. Meta's page for Instagram private replies documents text only (`message {"text": ...}`), one message per comment, within 7 days; it says nothing about images, so a photo there would be a guess.
- Switch: `modo_imagen.txt` = `enviar` (default) | `simulacro` | `apagado`. `enviar` also needs `PUBLICAR_SARA` = on and `modo_dm.txt` = `enviar`; otherwise photos run as simulacro, which prints the photo id and its URL (never a person's id, name or words) and sends nothing.
- To stop the photos: set `modo_imagen.txt` to `apagado`. The texts keep going, without the AI photo note.

Documented by Meta, not yet tested live (the DM edge returns 0 conversations today, a Meta-side setting): the attachment body above, jpeg or png up to 8 MB (the 27 photos are 195 to 412 KB, measured 16 Dec 2026), `messaging_type RESPONSE` for a message sent inside the 24 h window. Meta's pages do not say in so many words that a second message (the photo) in the same window is allowed; they say a response is any message sent in the window and recommend "a few separate messages instead of one long one". The first live run will show it; a refusal lands as an error line and the text has already gone. Sources: developers.facebook.com/docs/messenger-platform/instagram/features/send-message, /send-messages, /policy/policy-overview, /instagram/features/private-replies (read 16 Dec 2026).

## Facebook: comments on her Page and Messenger

N, 16 Dec 2026: "Haz el resto para dejar todo esto listo y armado con respuestas a comentarios y mensajes". Sara posts a lot on her Facebook Page (Sara Salazar, 1566111673246442; `SARA_FB_PAGE_ID` overrides `canales.json`), so after the Instagram rounds the same run answers there too. Both rounds use the Page token derived from `SARA_INSTAGRAM_TOKEN` (`_page_token`), the same classifier, bank and output control.

- Comments (`ronda_fb`): one read, `GET /{page}/posts` (30 most recent, the Page's own posts) with `comments.filter(toplevel).limit(50){id,message,created_time,from,can_comment,comment_count,comments.limit(25){id,from,created_time,message}}`. Reply: `POST /{comment-id}/comments` with `message` only (text; a public comment reply carries no photo). Left alone: comments by the Page, threads the Page already replied in, comments with no `from` (Meta shows the writer only to a Page token; without it the per-person rule cannot hold), threads with more replies than were read, `can_comment` false, comments younger than 10 minutes or older than 72 hours, posts older than 14 days. One reply per person per 24 h (by the person's id). Own caps, apart from Instagram's: at most 8 a run and 40 in 24 h, counted from the Page's own replies under the comments it reads (no state file). 20 to 60 s between replies. Sensitive goes to N (see the narrow gate); everything off the lists is left alone.
- Messenger (`ronda_dm` with `plataforma="messenger"`): `GET /{page}/conversations?platform=messenger`, the same rules as Instagram DMs (the person wrote last, 5 minutes to 24 hours ago, with text; one automated answer per conversation per 24 h and none if the Page already wrote in the thread within 24 h; never to the Page's own id), reply `POST /{page}/messages`, `messaging_type RESPONSE`. The same one-photo hook (`imagenes.py`: category gating, the person's id plus the UTC day). When Messenger shows 0 conversations, one GET-only line says whether the Page answers and which permission names are missing (`pages_manage_metadata`, `pages_messaging`, `pages_read_engagement`).
- Photo caps are shared with Instagram: 30 photos in 24 h and 4 a run across both platforms. Messenger counts what Instagram's DM round already counted in this run (its conversations with her in 24 h plus its photos now), then its own.
- Output: language, category and counts only. The Facebook summaries never print a person's name, what they wrote or the planned line.
- Errors: a Meta error on a read skips that round cleanly with the error class in the summary; a Facebook problem never turns the run red (the Instagram comment round still does).
- Switch: `modo_fb.txt` = `enviar` (default) | `simulacro` | `apagado`, for both rounds. `enviar` also needs `PUBLICAR_SARA` = on, otherwise both run as `simulacro`. Photos in Messenger also follow `modo_imagen.txt`. `modo.txt` = `apagado` still stops the whole run, Facebook included.
- To stop Facebook only: set `modo_fb.txt` to `apagado`.

Documented by Meta, not yet tested live: the Page Feed reference (`pages_read_engagement`, `pages_read_user_content`; user info only with a Page token; up to 100 posts a request), the comments reference (reply as the Page with `pages_manage_engagement`; `filter=toplevel`; `can_comment`), the conversations reference for Messenger (it lists `pages_manage_metadata`, `pages_read_engagement` and `pages_messaging`; the token's granted list as told on 16 Dec 2026 does not name `pages_manage_metadata`, so the first run may show 0 conversations and the diagnosis line will say it), and the Send API (`POST /{page}/messages`, `RESPONSE` inside the 24 h window, image attachment by URL). Sources: developers.facebook.com/docs/graph-api/reference/page/feed, /object/comments, /page/conversations, /messenger-platform/send-messages (read 16 Dec 2026).

## Likes

N, 16 Dec 2026: "darle like a todos los comentarios que responde".

- What: in `enviar`, each comment the round answers gets a like right before its reply, then a 1 to 3 second pause, then the reply. The set is exactly the replies: classified with confidence, in the age window, one per person, within the caps and the time budget. Sensitive, unsure, spam and skipped comments get no like, because they get no reply. A comment the caps or the time budget leave out gets no like either.
- Instagram: `POST /{ig-user-id}/likes` with `comment_id` (Instagram API with Facebook Login, `ApiIG.like_ig`). Meta asks for `instagram_basic` and `instagram_manage_engagement`; it answers `{"success": true}`; liking something already liked has no effect; content of private accounts cannot be liked; more than 50 requests in 5 seconds locks the account for an hour. At most 8 likes a run (the reply cap), each followed by 1 to 3 s and then the reply, and 20 to 60 s between replies, so that limit cannot be reached.
- Facebook: `POST /{comment-id}/likes` with the Page token (`ApiIG.like_fb`). Meta's Object Likes reference lists Comment among the objects, asks for a Page token of someone with the CREATE_CONTENT task and `pages_manage_engagement` (the token has it), and answers `{"success": true}`. At most 8 a run.
- Soft failure: a like never stops, delays or turns red the reply or the run. A permission, token or limit error, or 3 failed likes in a round, stop likes for the rest of that round and print ONE line, for example `like en Instagram: falta instagram_manage_engagement en la llave (Meta PERMISO, code 200)` (error class and Meta code, never a secret). Any other failed like is skipped and the reply goes out. Each request waits at most 15 seconds.
- The missing permission: the system-user token's permission list, as the run prints it on 16 Dec 2026, does not include `instagram_manage_engagement`. Until N adds it to the token, every run will show that one line for Instagram, and the replies keep going. Facebook likes should work with the current token.
- Summary: the Instagram comments line and the Facebook comments line gain `likes N de M` (M is what the round planned to answer, N what Meta accepted), `fallidos` when some failed, and the note in brackets. Each round's own summary prints `modo_like <modo>: likes N de M`.
- Switch: `modo_like.txt` = `enviar` (as shipped) | `simulacro` | `apagado`, for Instagram and Facebook together; a missing file reads as `apagado`. `enviar` also needs `PUBLICAR_SARA` = on and the comment round itself in `enviar`; otherwise likes run as `simulacro`, which prints counts only and sends nothing.
- To stop the likes: set `modo_like.txt` to `apagado`. The replies keep going.

Documented by Meta, not yet tested live: both like endpoints above, their responses and error codes. Sources: developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/user-likes and developers.facebook.com/docs/graph-api/reference/object/likes (read 16 Dec 2026).

## Time

Every send loop stops before the run's budget, 12 minutes from the start by default (`SARA_PRESUPUESTO_MIN`, 1 to 120, overrides it), so the workflow's 15-minute timeout never cuts a reply in half. A Facebook round that would start with less than 90 seconds left is skipped. What was left shows as "sin tiempo" and waits for the next run (they run every 30 minutes). The rounds go in this order: Instagram comments, Instagram DMs, Facebook comments, Messenger. The run ends with one summary: one line for Instagram, one for Facebook.

## Switches

- `modo.txt` = `enviar` and the repo variable `PUBLICAR_SARA` = `on`: posts. If the variable is not `on`, the run falls back to `simulacro`.
- `modo.txt` = `simulacro`: reads for real and prints what it would answer, posts nothing.
- `modo.txt` = `apagado`: does nothing, on Instagram or Facebook. That is the brake, and no typed `--modo` overrides it. Each of `modo_dm.txt`, `modo_imagen.txt`, `modo_fb.txt` and `modo_like.txt` brakes its own part the same way. A run whose comment mode is not `enviar` sends nothing on the other channels either.
- A Meta permission, token or limit error in the Instagram comment round turns the run red.

## What the token needs

`SARA_INSTAGRAM_TOKEN` (Facebook Login) needs `instagram_manage_comments` on top of the publish permissions. If it lacks it, the first run fails with class `PERMISO`; N generates a new token with that permission and updates the secret.

## Changing what she says

Edit `replies.json` or `calendario.json` in n-system `earn/sara/responder/`, run `python3 responder.py --selftest` there, copy `replies.json`, `calendario.json` and `responder.py` here, run `prueba_responder_sara.py` (it checks the bio rule, no link or mention, no asks, no guilt or urgency, no declared feelings, voseo, and the story dates).

## Public repository (22 Dec 2026)
Nothing here names a person. The notes for N and the Close Friends list carry keyed codes (`close_friends.codigo`). The notes give the
channel, the date (the time too for private messages) and the date of her post: N finds the message in Sara's inbox or comments.
Run logs and issues written before this change may still hold comment or conversation ids.
