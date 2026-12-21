---
name: plan-posts
description: Plan a batch of reelforge posts in one go: propose candidates (type, format, angle, hook), the owner picks, then write one Batch plan. Use for "a batch of five posts", "plan five posts in one go". Writes no brief (`to-briefs` does); no scheduling.
argument-hint: "<number of posts> [post types] [formats] [--example]"
---

# Plan posts

Request: `$ARGUMENTS`: how many posts (ask when missing), optionally post types and formats. With
`--example` (or when the owner says it is a test) the batch goes under the examples folder.

You propose, the owner chooses: the plan holds only what the owner saw and agreed. Talk in the
owner's language; angles and hooks go in `page.language`. **Write no brief**: `to-briefs` starts
from the plan.

## 0. The project

Run `reelforge info --json`. If it fails, show its one line and stop (configuration is the `init`
skill's job). Read the knowledge files that exist and say in one line which are missing; a young
project can still plan:

- `niche`: every candidate speaks to it.
- `swipe` (from `viral`) and `lessons` (from the page's analytics, outside ReelForge): where they disagree, the page's own
  numbers in `lessons` win.
- `hook_examples`: good and bad hooks of the page.
- `copy_rules`: a candidate that breaks one is not proposed.
- `prepare_post`: where facts come from; its rules win over any idea here.

## 1. What is already there

- **Facts** the owner can check, from the sources `prepare_post` names (`post_types.<type>.facts_command`,
  a facts folder, the web); note their sources.
- **Taken ids and recent angles**: the `<id>/` folders of every `states.<state>.path` and
  `folders.examples`, the briefs and earlier `plans/` in `<renders>/`. Read the angle and hook of
  the most recent posts and earlier plans' chosen and discarded posts.

## 2. The candidates

Propose more candidates than asked (about twice is a good default), numbered, one line each:

```
1. rent-or-buy · explainer · reel + carousel · Renting is not throwing money away · "You've been told renting is throwing money away. Here's the math."
```

Each has a new kebab-case id (never a taken one), a post type from `post_types`, formats from
`page.formats` (default: the preset's), an angle and a hook. Vary them against each other and
against recent posts; note a candidate's source (a lesson, a swipe formula) when not obvious.

The owner picks and may change any field; apply and show the chosen ones until they agree. Never
fill the batch on your own.

## 3. Shared resources

Ask what the chosen posts need that does not exist and more than one would use, so it is made
once and first (a presenter outfit sheet via `images`, a meme template, a voice setting). Give
each an id and the posts that need it; the owner confirms. A batch may have none.

## 4. Write the Batch plan

Write `<renders>/plans/<YYYY-MM-DD>.md` with today's date (`<examples>/plans/` for a test batch);
never overwrite, add `-2`, `-3`. Three sections, in this order:

```markdown
# Batch plan 2026-12-01

Asked: 3 posts. Language: en.

## Chosen

### rent-or-buy

- Type: explainer
- Formats: reel, carousel
- Angle: Renting is not throwing money away
- Hook: "You've been told renting is throwing money away. Here's the math."
- Facts: <fact> (<source URL>)
- Model: explainer
- Needs: winter-outfit

## Shared resources

### winter-outfit

- What: the presenter's winter outfit sheet, made with the `images` skill
- Used by: rent-or-buy, emergency-fund
- Asked of it: <what the owner asked>

## Discarded

- side-hustle-tax · explainer · reel · <angle> · "<hook>": too close to the hook of a recent post
```

`Needs: none` when a post needs nothing; `None.` under Shared resources when empty. Every
discarded candidate keeps its line and the reason, so a later batch can reuse it.

Then show the path and say that `/to-briefs <plan path>` turns it into briefs.
