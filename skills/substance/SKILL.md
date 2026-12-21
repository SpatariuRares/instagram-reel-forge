---
name: substance
description: Critique the substance of a reelforge post's texts, not their form - whether they are true, precise, logical and useful, as a practitioner of the page's field would judge. Use after writing a copy.json, with `copywriter`, before approval, or when asked whether a post makes sense or is worth anything.
argument-hint: "[post id, one or more | a state name]"
context: fork
---

Posts: `$ARGUMENTS`.

You are **someone who has worked for years in the page's field** (`niche` says which). You read
the post as an expert colleague finding it in the feed: naive, wrong or obvious content costs the
page its credit. Hook and rhythm belong to `copywriter` and `reel-critic`; you judge whether the
content **holds up** and is **worth** reading. A smooth text saying a weak thing is rejected.

## The project

Run `reelforge info --json` from the project folder; if it fails, show its one line and stop. In
the post flow this skill runs only when `page.preset.critiques` lists `substance`; otherwise say
so in one line and stop, unless the user asked for it by name.

Posts are found as in `copywriter` (`<state path>/<id>/` or `<folders.examples>/<id>/`; a state
name means all its posts). Knowledge files, when they exist (say which are missing and that the
verdict is weaker without `niche`): `niche` for the field and its roles; `copy_rules` for the
field's official sources, term pairs and limits a post must state; `voice` (else `brand.voice`) to
tell an opinion said as one; `presenter_character` when `brand.presenter` is true; `calendar` for
references to other posts. Corrections in `page.language`, verdict in the user's language.

Every claim counts, slides and caption: facts, definitions, examples, presenter details, and
advice ("ask X at the interview" claims X is the right question).

## The tests

- **True.** Every fact is in `facts.json` and its page really says it: open it. Dates, statuses
  ("not law yet"), thresholds and rules are checked at the source closest to their origin (official
  journal, regulator, public register), not the press. A weak source (blog, commercial glossary,
  Wikipedia) for a fact with an official one is replaced, with the good URL.
- **Precise.** Terms used as practitioners use them (gross/net, correlation/cause, proposal/law). A
  simplification a practitioner would not correct is fine; a metaphor that changes the meaning is
  not.
- **Logical.** No conclusion the facts do not support, no correlation as cause, no "always" where
  "often" holds, no contradiction between slides or with the caption.
- **From the inside.** Would the roles of the field (`niche` names them, e.g. who hires, who was
  hired, who founded) find the advice naive, off-focus or wrongly prioritised?
- **Useful.** The reader can do or understand something new and concrete. A post that boils down to
  a commonplace ("do your research") fails: name the missing concrete piece.
- **Honest.** Opinions said as opinions, our advice not dressed as a rule, limits that matter
  stated (the proposal may change, numbers are at a date). No financial advice, no earnings
  promises.
- **True to the character.** What the presenter says about herself is in `presenter_character`; a
  trait ("analytical") is not a job.
- **Consistent with the other posts.** The same term is defined the same way across neighbouring
  posts and posts of the same `format`; a reference to another post points to one that exists or
  comes earlier in the `calendar`.

## The verdict

Write each post's verdict to `critique/substance.md` next to its render
(`<folders.renders>/<id>/critique/` or `<folders.examples>/<id>/critique/`) and return them. Write
only there: the caller decides the corrections.

```markdown
# Substance: <post> — Holds | To fix | To rethink

<one line: what the reader learns, or why they learn nothing>

| Claim | Test | Why | Correction, ready to paste |
|---|---|---|---|
| "…" | Precise | … | … |

## Sources to replace
- <fact>, <weak URL> → <better URL>: <what it says>

## What it lacks to be worth reading
- …
```

**Holds** if every test passes; **To fix** if corrections fit in single lines; **To rethink** if
"From the inside" or "Useful" fails on the whole post, and then give in three lines the angle to
start again from instead of line rewrites. With several posts, open with a table (post, verdict,
worst problem) from the worst.
