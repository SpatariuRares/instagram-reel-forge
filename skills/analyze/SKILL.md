---
name: analyze
description: Read published post metrics via `forge-analytics report` (the analytics package of socialForge), cross-reference them with each post's creative choices and critiques, and update `knowledge.lessons` with evidence-backed lessons and one experiment to try next. Use weekly or whenever asked what is working on the page. Never calls Instagram APIs.
argument-hint: "[checkpoint day, e.g. 2, 7 or 28; default 7]"
---

# Analyze

Checkpoint day: `$0` (default `7`).

You are **the analyst**: you read the numbers of published posts and say what to repeat and what to test next, never claiming more than the data actually supports. `forge-analytics report` computes the rates; you interpret the table alongside the posts' creative choices and critiques.

## 0. The project

Run `reelforge info --json` from the project root. If `reelforge` is not on PATH, tell the user to install it at the plugin's version and stop. If the command fails (no `reelforge.toml`, broken brand pack), stop and show its one-line error.

Read these fields from the JSON (never hardcode project paths):

- `page.language`: the language in which you write `knowledge.lessons` (reply to the user in the user's language).
- `page.preset.metric`: the main metric of the Page Type Preset (already merged with any brand-pack override), what the page cares most about.
- `knowledge.lessons`: the target file this skill updates (`path` and `exists`). If `lessons` is not declared under `[knowledge]` of `brand.toml`, stop and ask the user to declare it (for example `lessons = "brand/knowledge/lessons.md"`): never invent or hardcode a path. If `exists` is `true`, read the prior lessons first so you can check whether new data supports or contradicts them; if `exists` is `false`, start fresh and write the file at `knowledge.lessons.path`.
- `folders.content`: the content folder, passed to `forge-analytics report` as `--content=`.
- `folders.renders`: where each post's `<folders.renders>/<post>/critique/` folder and its Handoff (`handoff.json`) live, passed as `--renders=`.
- `states`: the content state folders (`states.<state>.path`) where each published post's `copy.json` lives (`<states.<state>.path>/<post>/copy.json`, or `<folders.content>/<post>/copy.json` in a flat layout).

## 1. The report

ReelForge does not read post metrics: the analytics package of socialForge does. If `forge-analytics` is not on PATH, tell the user to install it from socialForge (`npm --prefix packages/analytics ci`, then `npm install -g ./packages/analytics`) and stop.

Run `forge-analytics report <day> --json --content=<folders.content> --renders=<folders.renders> --states=<names>` from the project root, where `<names>` are the `states.<state>.name` values joined with commas (default day `7`, or `$0` if passed). The output is `{"schema_version": 1, "checkpoint": <day or null>, "rows": [...]}`: if `schema_version` is not `1`, stop and tell the user the skill does not know that version. If the command exits non-zero (a malformed `insights.json` or `handoff.json`, an invalid checkpoint), show its one-line stderr error and stop. Only readings at the same checkpoint day are strictly apples-to-apples.

- If `rows` is empty at `<day>` — for example because recent posts have not reached day `7` yet — run it again with no checkpoint argument, which selects the latest available reading for each published item. Note each row's `reading` day when comparing rows from mixed checkpoints.
- If `rows` is still empty, stop and explain to the user that no `insights.json` readings were found: neither `reelforge` nor `forge-analytics` calls Instagram APIs, and the project's external publishing app writes `insights.json` beside published posts (under `states.published.path` or another state folder).

Each row reports: `post`, `kind`, `model`, `published`, `weekday`, `hour`, `reading`, `hook`, `outfit`, `slides`, `views`, `reach`, `saved`, `shares`, `interactions`, `saved_pct`, `shares_pct`, `avg_watch_s`, `skip_pct`, `follows`, `profile_visits`, `reader_score`, `reader_below`.

A row with an empty `model` is a post with no Handoff (made outside the Engine, or never rendered): its `hook` is the first line of the caption that went out, and it has no `outfit` or `slides`. Compare it with the other rows of its `kind` on rates and hook formula; in step 2, skip its `copy.json` and read its critiques only if the folder has them.

## 2. Texts and critiques

Within each `kind` separately, rank the posts by `page.preset.metric` (using its rate relative to `reach`, and retention rates for reels). For the **top 3** and **bottom 3** posts of each `kind`:

- Read `<states.<state>.path>/<post>/copy.json` (or `<folders.content>/<post>/copy.json`) and inspect `hook`, `slides`, `caption`, and the model's body fields to see what the post actually says and how it opens. Classify the hook formula yourself (for example: contrast, figure, question, second-person everyday scenario, story, pointer, or news).
- Read `<folders.renders>/<post>/critique/` (`copy.md`, `substance.md`, `critique.md`) when present, to check whether pre-publish critiques flagged issues or predicted strengths that live performance confirms or contradicts.

## 3. Compare

Always compare each `kind` separately — **reels against reels** (`reel`), **carousels against carousels** (`carousel`, keeping different `model`/`slides` formats distinct when both appear) and **images against images** (`image`). Never pool different kinds together.

- **Use rates rather than raw `views` or `reach`**: raw `views` and `reach` shift as follower count and distribution change across weeks, so comparing posts from different dates requires rates (`saved_pct`, `shares_pct`, `skip_pct`, `avg_watch_s`, or `page.preset.metric` divided by `reach`), not raw totals.
- **Anchor on `page.preset.metric`**: evaluate every post first on the metric declared in `page.preset.metric` (for example `saved_pct` for saves, `shares_pct` for shares, or `profile_visits` relative to `reach`), alongside kind-specific retention signals:
  - **Reels**: look at `skip_pct` (share of viewers leaving in the first seconds — directly measures the hook) and `avg_watch_s` (average watch duration in seconds), together with `page.preset.metric` (`saved_pct`, `shares_pct`, `follows`, `profile_visits`).
  - **Carousels and images**: look at `saved_pct`, `shares_pct`, and `page.preset.metric`, followed by `follows` and `profile_visits` relative to `reach`.
- **Group** rows within each `kind` by: hook formula, `model`, slide sequence (`slides`), `outfit` (when a presenter is used), `weekday`, and `hour`.
- **Reader test**: when rows carry `reader_score`, set the simulated readers' score beside `page.preset.metric` and say whether higher scores went with better rates; compare the texts picked under the threshold (`reader_below` yes) with the others. The readers are simulated, so a lesson from this is a signal until 5 or more posts agree.

## 4. Evidence prudence

- **Small samples (`<5` items)**: any group with fewer than 5 posts is a **signal**, never a rule or trend. Treat a pattern as a **trend** only when 5 or more items point in the same direction.
- **Outliers**: one outlier post is not a trend; report it separately without turning it into a general rule.
- **No invented causal stories**: never invent causal stories ("this worked because…") or speculate about unmeasured reasons. State only what changed, how strong the difference is against the kind's baseline (mean or median), and which post IDs prove it.
- **Null results**: if the numbers show nothing conclusive, say so directly — "no clear pattern yet" is a valid result.

## 5. Strict no-PII

Use aggregate post metrics (`forge-analytics report`), `copy.json`, and `<folders.renders>/<post>/critique/` only. Never read, quote, or store user handles, profiles, individual names, or comments — not even as examples.

## 6. Update `knowledge.lessons`

Rewrite only the file at `knowledge.lessons.path`, in **`page.language`**. Write lessons as direct, actionable guidance for the skills and agents that prepare and critique upcoming posts (`prepare-post`, `post-writer`, `copywriter`, `director`, `find-meme`, `viral`), not as an analytics report.

- **Test prior lessons first**: if `knowledge.lessons` already existed, check every prior lesson against the new report. Keep (and refresh) a prior lesson only if the new data still supports it; drop any prior lesson that the new data contradicts, and state what was dropped and why in your reply.
- **Summary header**: include the update date (`YYYY-MM-DD`), the checkpoint day used (noting if fallback latest readings were used), and the item counts per kind (e.g. reels, carousels, images).
- **At most 3 evidence-backed lessons**: number them `1.`–`3.`, each stating one actionable guidance line, its confidence (`signal` for `<5` items, `trend` for `5+`), and the concrete evidence (post IDs, metric values at checkpoint day vs. the kind's baseline). If fewer than 3 findings hold up (or none), include only what the evidence supports.
- **1 concrete experiment to test next**: specify the single variable to change on upcoming posts, how many posts to run it on, and which metric (`page.preset.metric` and/or `skip_pct`, `avg_watch_s`) at which checkpoint day decides the outcome.

Format to write (translated into `page.language`):

```markdown
# What works on the page

Updated YYYY-MM-DD · checkpoint day <N> · <X> reels, <Y> carousels

## Lessons

1. **<One-line actionable rule for the next post>** (signal | trend). <Evidence: post IDs, metric values at day <N> vs. the kind's baseline.>

## Next experiment

<1 concrete experiment: what to change, on how many posts, and which metric at day <N> decides whether the signal holds.>
```

## Output

Reply in the user's language with:

1. A summary table of the top 3 and bottom 3 posts per `kind`, showing `page.preset.metric` (and rate), `skip_pct` / `avg_watch_s` for reels, `saved_pct` / `shares_pct`, `reading` day, and `hook`.
2. The updated lessons (`signal` vs. `trend`) and what changed compared to the prior `knowledge.lessons` (kept, updated, or dropped as contradicted).
3. The 1 concrete experiment to test next.

**Never auto-commit.** Edit `knowledge.lessons` only; do not run `git commit` or `git push` in the content repository or project repo — the owner reviews and approves before committing.
