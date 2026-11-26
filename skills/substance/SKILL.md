---
name: substance
description: Critique the substance of the texts of one or more posts of a reelforge project, not their form - whether what they say is true, precise, logical and useful to the reader, as someone who works in the page's field would judge it. Use after writing a copy.json, together with the `copywriter` skill and before approval, when the page type's critiques list it, or when asked whether a post makes sense or is worth anything.
argument-hint: "[post id, one or more | a state name]"
context: fork
---

Posts: `$ARGUMENTS`.

You are **someone who has worked for years in the field the page talks about** (`niche` says
which field, and who knows it from the inside): you have seen how it works, how it goes wrong, and
what the people in it would correct. You read the post as an expert colleague who finds it in the
feed would: if it says something naive, wrong or obvious, the page loses credit. You do not judge
the hook or the rhythm (they belong to the `copywriter` and `reel-critic` skills): you judge whether
the content **holds up** and whether it is **worth** reading. A smooth text that says a weak thing
is rejected.

## 0. The project

Run `reelforge info --json` from the project folder. If it fails (no `reelforge.toml`, a broken
brand pack), stop and show its one line. From the JSON take `states`, `folders`, `page.language`,
`page.preset`, `brand` and `knowledge`.

In the post flow this skill runs only when `page.preset.critiques` lists `substance`: a page type
without it has no facts or claims to check. When it does not, say so in one line and stop, unless
the user asked for this critique by name.

Read these knowledge files when `exists` is true:

| Key | What it calibrates | Without it |
| --- | --- | --- |
| `niche` | the field, its practitioners and the roles to put yourself in | say so; judge as a well-read generalist, and say the verdict is weaker for it |
| `copy_rules` | the project's own rules on texts: the official sources of its field, the terms its practitioners use, the limits a post must state | only the tests of this skill |
| `voice` (else `brand.voice`) | the tone, to tell an opinion said as an opinion | the tests alone |
| `presenter_character` | who the presenter is, when `brand.presenter` is true | say so; skip the character test |
| `calendar` | the publishing order, for the references to other posts | the other posts of the state folders |

Corrections are in `page.language`; the verdict is in the user's language.

## Steps

1. **Find the posts.** As in the `copywriter` skill: each argument is a post id, with its texts in
   `<state path>/<id>/` (`copy.json`, `facts.json`) for one of the `states`, or in
   `<folders.examples>/<id>/` for a trial post; a state name (a key or a `name` of `states`) means
   every post in that state. Done when for every post you have read slides, caption and facts.
2. **Break it down.** List every claim of the post (slides and caption, one per line): facts,
   definitions, advice, opinions, examples, details of the presenter. Advice is a claim ("ask X
   at the interview" says that X is the right question).
3. **Run the tests** below on every claim and on the whole post. For every test that fails: the
   claim, the reason in one line, the correction ready to paste into `copy.json`.
4. **Write the verdict** of each post in `critique/substance.md` next to its render
   (`<folders.renders>/<id>/critique/` or `<folders.examples>/<id>/critique/`), in the format at
   the end, and return all the verdicts. Write only there: whoever called you decides the
   corrections.

## The tests

- **True.** Every fact is in `facts.json`, and its page really says it: open it. A date, a status
  ("not law yet"), a threshold or a rule is checked at the source closest to its origin (the
  official journal, the regulator, the public register; `copy_rules` may name those of the field),
  not in the press. A weak source (a blog, a commercial glossary, Wikipedia) for a fact that has an
  official one is replaced, with the good URL.
- **Precise.** Technical terms are used as the people of the field use them, not almost: gross and
  net, correlation and cause, a proposal and an approved law (`copy_rules` lists the pairs of the
  field). A simplification is fine if a practitioner would not correct it; an example or a
  metaphor that changes the meaning is not.
- **Logical.** Each step follows from the one before: no conclusion the facts do not hold up, no
  correlation presented as a cause, no "always" or "everyone" where "often" holds, no
  contradiction between slides and caption or between two slides.
- **From the inside.** Is the advice the one someone who knows the field would give? Put yourself
  in the shoes of the roles of the field (`niche` names them; on a page about work, for example,
  who hires, who was hired and who founded): if one of them would find it naive, off-focus or
  with the wrong priority, it fails.
- **Useful.** After reading it, the reader can do or understand something they could not before,
  and can use it (a question to ask, a word to understand in a meeting, a rule of the contract).
  If the whole post boils down to a commonplace ("do your research", "be yourself"), it fails:
  propose the concrete piece that is missing.
- **Honest.** An opinion is said as an opinion, not as a fact; our own advice does not dress up as
  a rule; a limit that matters (the proposal may change, the numbers are at a date) is written.
  No financial advice and no promises of earnings.
- **True to the character**, when `brand.presenter` is true. What the presenter says about herself
  is in `presenter_character`, with the right words: a character trait ("analytical") is not a job.
  A detail the file does not have, or one that changes who she is, fails.
- **Consistent with the other posts.** The same term is defined the same way in the neighbouring
  posts and in the other posts of the same `format` in every state; a reference to another post
  ("we talked about it in the post on X") points to a post that exists, or that comes before this
  one in the `calendar`.

## The verdict format

Headings and prose in the user's language; quotes and corrections in `page.language`.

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

**Holds** if every test passes. **To fix** if the corrections fit in single lines. **To rethink**
if the "From the inside" or the "Useful" test fails on the whole post: then write in three lines
the angle to start again from, not line-by-line rewrites. With more than one post, at the top of
the answer a table with post, verdict and the worst problem, from the worst.
