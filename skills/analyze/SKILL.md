---
name: analyze
description: Read published post metrics via `reelforge report`, cross-reference them with each post's creative choices and critiques, and update `knowledge.lessons` with evidence-backed lessons and one experiment. Use weekly or when asked what is working on the page. Never calls Instagram APIs.
argument-hint: "[checkpoint day, e.g. 2, 7 or 28; default 7]"
---

# Analyze

Checkpoint day: `$0` (default `7`).

You read the numbers of published posts and say what to repeat and what to test next, never
claiming more than the data supports. The Engine computes the rates; you interpret them against
each post's creative choices and critiques.

## The environment

`reelforge info --json` (if it fails or `reelforge` is missing, show the line and stop) gives:

- `page.language`: the language of the lessons file (reply to the user in theirs);
- `page.preset.metric`: the page's main metric, brand overrides already merged;
- `knowledge.lessons`: the file to update (`path`, `exists`). If `lessons` is not declared in `[knowledge]` of `brand.toml`, stop and ask the user to declare it (e.g. `lessons = "brand/knowledge/lessons.md"`); never invent a path;
- `folders.renders` (each post's `critique/` folder) and `states` (each post's `copy.json` at `<states.<state>.path>/<post>/`, or `<folders.content>/<post>/` in a flat layout).

`reelforge report <day> [--json]` prints one row per published item: `post`, `kind`, `model`,
`published`, `weekday`, `hour`, `reading`, `hook`, `outfit`, `slides`, `views`, `reach`, `saved`,
`shares`, `interactions`, `saved_pct`, `shares_pct`, `avg_watch_s`, `skip_pct`, `follows`,
`profile_visits`, `reader_score`, `reader_below`. With no rows at day 7 (or `$0`), run
`reelforge report` without a day for the latest reading per item and note each row's `reading`.
Still empty: explain that no `insights.json` readings exist; reelforge never calls Instagram APIs,
the project's external publishing app writes `insights.json` beside published posts. A row with an
empty `model` was made outside the Engine: its `hook` is the caption's first line and it has no
`copy.json`.

## What to look at

- Read the top 3 and bottom 3 posts of each `kind` by `page.preset.metric` (as a rate of `reach`):
  their `copy.json` (hook, slides, caption) to classify the hook formula, and their
  `critique/` files (`copy.md`, `substance.md`, `critique.md`) to see whether pre-publish critiques
  were confirmed or contradicted.
- Compare reels against reels and carousels/images against carousels/images, keeping different
  `model`/`slides` formats apart; never pool kinds. Use rates, not raw `views`/`reach`, which drift
  with followers: `saved_pct`, `shares_pct`, and for reels `skip_pct` (the hook) and `avg_watch_s`.
- Group within a kind by hook formula, `model`, `slides`, `outfit`, `weekday`, `hour`.
- With `reader_score`, say whether the simulated readers' scores tracked the real metric, and how
  `reader_below` texts fared; simulated readers stay a signal until 5 or more posts agree.

## Evidence prudence

- A group with fewer than 5 posts (`<5`) is a signal, never a trend; 5+ in the same direction is a
  trend. One outlier is not a trend: report it apart.
- Never invent causal stories or unmeasured reasons: state what changed, by how much against the
  kind's baseline, and which post IDs show it. "No clear pattern yet" is a valid result.
- Use aggregate post metrics, `copy.json` and critiques only: never read, quote or store handles, profiles, individual names or comments.

## Update `knowledge.lessons`

Rewrite only that file, in `page.language`, as direct guidance for the skills that prepare and
critique posts, not an analytics report.

- If it existed, test each prior lesson: keep (and refresh) one the new data still supports, drop one the new data contradicts, and say what you dropped and why.
- A header with the update date (`YYYY-MM-DD`), the checkpoint day used (noting a fallback), and item counts per kind.
- At most 3 evidence-backed lessons, each one actionable line with its confidence (`signal` or `trend`) and the post IDs and metric values against the baseline; fewer if fewer hold up.
- 1 concrete experiment: the one variable to change, on how many posts, and which metric at which checkpoint day decides it.

```markdown
# What works on the page

Updated YYYY-MM-DD · checkpoint day <N> · <X> reels, <Y> carousels

## Lessons

1. **<One-line actionable rule for the next post>** (signal | trend). <Evidence: post IDs, metric values at day <N> vs. the kind's baseline.>

## Next experiment

<What to change, on how many posts, and which metric at day <N> decides whether the signal holds.>
```

Reply in the user's language with a table of the top 3 and bottom 3 per kind (main metric, the
retention or save/share rates, `reading`, `hook`), the lessons and how they changed, and the
experiment. Never commit: edit only `knowledge.lessons`; the owner reviews before committing.
