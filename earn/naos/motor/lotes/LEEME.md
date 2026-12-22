# Line banks: Cella and Sara answer in context with no model call

N, 22 Dec 2026: Sara "flirtier, more contextual, better"; a recurring job that checks comments and messages every hour or less
and answers from predefined texts, as personalised as possible. Two separate jobs:

| | answering | writing |
|---|---|---|
| What | reads new comments and messages and replies | writes the lines the answering job picks from |
| Where | GitHub Actions: `cella.yml` and `responder-sara.yml` | a scheduled Claude Code session |
| How often | every 30 minutes (their own cron, and `latido.yml` starts both too; one run at a time) | once a week |
| Model | none | the session itself |
| Secrets | the channel's Instagram token | none |
| Posts or messages anyone | yes | never |

## The weekly writing job

It needs no secret, calls no Meta endpoint and changes no code, mode file or `PUBLICAR` setting.

1. `git pull --rebase`, then `cd earn/naos/motor/lotes`.
2. `python3 validar.py --faltan` lists the NAOS and Sara posts of the next 10 days that have no lines of their own, with their
   captions (from `earn/naos/cola/aprobar/*/pieza.json`). A sparse checkout with `earn/naos/motor` and those files is enough.
3. Write `sara/posts-<today>.json` and `cella/posts-<today>.json` for them, in the shape of the existing ones:
   `{"version": 1, "desde": ..., "hasta": ..., "posts": [{"slug", "sale_utc", "caption", "es": {"*": [..]}, "en": {"*": [..]}}]}`.
   - `caption` is copied from `pieza.json`: the answering job finds the post by how its caption starts.
   - `"*"`: two short lines per language about that post (they answer praise, emoji, greetings and flirting).
   - Sara may add `"open"` (one line that asks back about what the post asked) and `"vote"` when the post asks to choose. Her lines
     have at most 10 words and no wink: the code adds it. `"sin_guino": true` on a post where people tell a fear or a loss.
   - Cella may add `"what"`, `"who"`, `"when"`, `"where"` or `"music"` when the post invites that question, and `"open"` (lines for
     any answer) when it asks people something. `"sin_comodin": true` on a post that asks them to name what hurts or what they
     let go of: only comments understood in full are answered there.
   - A post edited after its lines were written keeps matching while its first 80 letters stay the same.
4. Now and then refresh `sara/general.json` and `cella/general.json` (openers, middles, closers), so people do not meet the same
   lines for weeks. Keep every language and category that is there.
5. `python3 validar.py` until it says 0 problems, then `python3 prueba_lotes.py`.
6. Commit by path (`git add earn/naos/motor/lotes/sara earn/naos/motor/lotes/cella`), then push. The answering job uses the new
   lines on its next run.

## Voice and limits

- **Cella:** the `SISTEMA` prompt in `../comentarios/escritora.py` (weird, cat logic, one or two short sentences, no sign-off:
  the code adds "· Cella"). No health, money or legal advice, no links, no asking for anything.
- **Sara:** short and flirty (N, 22 Dec 2026: "shorter but also always the go to the link wink"): one idea per line, a playful
  tease, a compliment that notices something or a question back. Every reply ends with a wink; about 3 in 5 also name the link in
  her bio; a bad day and a boundary get neither. Spanish is paisa with voseo. Never sexual or about bodies, never declaring love
  or feelings, never claiming to be human, never asking for money, gifts, numbers or meetings, no guilt or urgency, and she says
  she is virtual only when asked. `../responder_sara/LEEME.md` wins when it is stricter. The code adds the bio tag and the wink,
  so post lines carry neither.
- Lines may use `{nombre}` only in the openers made for it. No other blank in post lines.

## How a reply is chosen

1. The classifiers and guards decide whether to answer at all. For Sara that gate is `../responder_sara/seguro.py`: only a whole message from its closed lists gets a line (its LEEME). Cella with no writer places what `banco_cella.py` understands in
   full (praise, thanks, first, part 2, emoji, a plain question about the post, greeting, casual tiredness, "are you AI"). A
   short comment it does not understand gets a playful catch-all that commits to nothing (N: "answer more"): only when EVERY word
   is on the everyday list in `banco_cella.py` (English or Spanish), only a top-level comment on a post it knows, never in messages.
   One unfamiliar word means silence, so a veiled "one last moon for me" gets nothing; add words there with care. Crisis keeps its approved text; anything
   that could be a minor, abuse, distress, grief, legal or hate gets nothing and goes to the GitHub issue; spam, hostility and
   delicate subjects get silence. Roofs, bridges, "me voy", becoming a star and waiting on the moon get nothing, from the bank or the writer.
2. The most personal middle that fits: a topic the person mentioned (fixed list, their words are never repeated back), a line of
   that post, then the general ones. Sara falls back to `replies.json`.
3. Around it: an opener (first name only when the username or display name is on the list in `lotes.py`; whether she has answered
   them before). Cella may add a closer by time of day. Sara adds only her wink, with or without the bio; where she is comes from
   `calendario.json` inside the lines that name it.
4. Never a line of the last 30 replies, never the same middle twice to one person, and the channel's output control runs on the
   finished line. The history is read back from Instagram and the ledger; no state file and no names in git or in logs.

## Turning it off

Delete or rename a channel's `general.json`: that channel behaves as before (Sara answers from `replies.json`, Cella only with a
writer). The mode files and `PUBLICAR` switches work as before.
