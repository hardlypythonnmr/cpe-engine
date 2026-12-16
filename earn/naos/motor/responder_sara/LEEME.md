# responder_sara: Sara answers the comments on her own posts

N, 16-dic-2026: "have her start answering ... now"; then: "do whatever you have to so she answers".

| file | what it is |
|---|---|
| `responder_sara.py` | the runner: reads her posts' top-level comments, picks a line, posts it as a reply (`POST /{comment-id}/replies`) |
| `responder.py`, `replies.json` | the sorting rules and the bank of lines (Spanish and English, flirty, generic endearments, all pointing to the link in the bio). Copies: the source is n-system `earn/sara/responder/`; change it there, then copy |
| `modo.txt`, `modo_dm.txt` | `apagado`, `simulacro` or `enviar`: one switch for comments, one for direct messages (the Action also takes a `modo` input for comments) |
| `prueba_responder_sara.py` | 31 checks with a simulated Instagram: `python3 prueba_responder_sara.py` |
| `.github/workflows/responder-sara.yml` | runs it every two hours (07:23 to 23:23 Medellin) and by hand |

## What it will and will not do

- No model reads or writes anything: every reply is a bank line, so a comment cannot instruct her. Spam, links, insults, negativity and anything the rules cannot place with confidence are left alone.
- Honest by construction: "are you real / AI / bot / fake" gets the AI-generated virtual creator line, always (the output control rejects a `real_ai` line that does not say AI).
- Never romantic, never declares feelings, never asks for money, gifts, numbers or meetings. Money, gifts, numbers and meeting asks get a polite no and the link in the bio.
- Money, minors, threats, legal and extortion words are never answered: they go to N as permalinks in one GitHub issue (no third-party text), label `sara-responder`.
- Limits in code: only top-level comments 10 minutes to 72 hours old, on posts from the last 14 days; nothing under a thread she already answered; one reply per person per 24 h; at most 8 per run and 40 per 24 h (counted from her own replies on Instagram, so there is no state file); 20 to 60 seconds between replies.
- No likes (the Instagram API has no like endpoint), no follows, no mentions.
- Direct messages (N, 16 Dec 2026: "answer comments and messages"): the token has `instagram_manage_messages`, so the same runner also answers DMs through the Page (`GET /{page}/conversations?platform=instagram`, `POST /{page}/messages`, `messaging_type RESPONSE`). Own switch: `modo_dm.txt` (`apagado` | `simulacro` | `enviar`; `enviar` also needs `PUBLICAR_SARA` = on). Only when the person wrote last, 5 minutes to 24 hours ago (Meta's reply window), with text; one automated answer per conversation per 24 hours and none if she or N already wrote in the thread; same bank and sorting (in a DM "the comments" becomes "here"); money, minors, threats and legal words go to N as one issue (conversation ids only). It never prints what people wrote. Needs "Allow access to messages" on in the Instagram app (Settings, Messages and story replies, Message controls, Connected tools).

## Switches

- `modo.txt` = `enviar` and the repo variable `PUBLICAR_SARA` = `on`: posts. If the variable is not `on`, the run falls back to `simulacro`.
- `modo.txt` = `simulacro`: reads for real and prints what it would answer, posts nothing.
- `modo.txt` = `apagado`: does nothing. That is the brake.
- A Meta permission, token or limit error turns the run red.

## What the token needs

`SARA_INSTAGRAM_TOKEN` (Facebook Login) needs `instagram_manage_comments` on top of the publish permissions. If it lacks it, the first run fails with class `PERMISO`; N generates a new token with that permission and updates the secret.

## Changing what she says

Edit `replies.json` in n-system `earn/sara/responder/`, run `python3 responder.py --selftest` there, copy `replies.json` and `responder.py` here, run `prueba_responder_sara.py` (it checks that every line points to the bio, carries no link or mention, and declares no feelings).
