---
name: to-briefs
description: Turn a batch of posts (a `plan-posts` Batch plan, or one agreed in conversation) into one Post brief per post and per shared resource, so `prepare-post` can make each. Also reports which briefs are ready, blocked or done ("where does the batch stand").
argument-hint: "[batch plan path | status] [--example]"
---

# To briefs

Request: `$ARGUMENTS`. A Batch plan path (or the newest plan in `<renders>/plans/` when that is the
batch meant) is the input. `status`, or "what is ready?", only reports the frontier (section 4).

This skill records decisions, it does not make them: if a brief needs something never agreed (a
hook, formats), ask. Talk in the owner's language; angles and hooks in the page's content language.

## 0. The project

Run `reelforge info --json`; if it fails, show its line and stop. Briefs live at
`<renders>/<id>/brief.md`, or `<examples>/<id>/brief.md` for a test batch (`--example`; later
commands take `--example` too).

## 1. The batch

**From a Batch plan**: each **Chosen** subsection is a post brief (its "Needs" become
`blocked_by`), each **Shared resources** subsection a resource brief; **Discarded** is not
written. Set `plan = "plans/<date>.md"`, relative to the briefs' folder.

**From the conversation**: collect each agreed post's id, type (`post_types`), formats
(`page.formats`), angle, hook, facts with sources and model, then the shared resources two or more
posts need. Resources block the posts that need them; posts never block each other.

Ids are kebab-case and must not collide with any post in any `states.<state>.path`, in
`folders.examples` or among existing briefs (re-check: posts may have been made since the plan).
A post's acceptance criteria are the critiques in `page.preset.critiques`, one line each ("passes
`copywriter`"); a resource's are what the owner asked of it.

## 2. Show the list and wait

Show the numbered briefs, resources first, one line each with what blocks them:

```
1. winter-outfit (resource): the presenter's winter outfit sheet. Blocked by: none
2. rent-or-buy (explainer, reel + carousel): "Renting is not throwing money away". Blocked by: winter-outfit
```

Write nothing until the owner approves the list.

## 3. Write the briefs

Never overwrite an existing `brief.md`: show it and ask. Each brief opens with a TOML header
between `+++` lines:

```markdown
+++
id = "rent-or-buy"
kind = "post"
type = "explainer"
formats = ["reel", "carousel"]
blocked_by = ["winter-outfit"]
status = "ready"
plan = "plans/2026-12-01.md"
+++

## Angle

<one paragraph, content language>

## Hook

<the hook, content language>

## Facts to use

- <fact> (<source URL>)

## Model

explainer

## Acceptance criteria

- passes `copywriter`
- passes `substance`

## Log

<departures from this brief, appended by `prepare-post`, with the reason>
```

`kind` is `post` or `resource`; a resource has no `type` or `formats` and a body with what to
make, its acceptance criteria and the log. `blocked_by = []` for none; `status` is `ready`,
`in-progress` or `done` (new briefs are `ready`); `plan = ""` when the batch came from the
conversation. With a reader test, a post brief may end its header with a `[reader_test]` table
(such as `variants = 3`; keys in the README's "Reader test" section), only when the owner asks.

## 4. The frontier

Run the frontier script on the briefs' folder, or on one Batch plan to see only that batch
(Python 3.11+; plain `python3` works too):

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/scripts/frontier.py <renders or examples folder> [--json]
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/scripts/frontier.py <renders/plans/<date>.md> [--json]
```

It lists each brief as ready, blocked (with what blocks it), in progress or done, and one line per
header problem (exit 0 clean, 1 with problems, 2 when the path does not exist). `--json` gives
`briefs` (`id`, `kind`, `status`, `state`, `waiting_on`, `path`) and `problems`.

Fix the problems in the briefs you wrote, show the frontier, and say which ready post to start
with `/prepare-post <id>`, one session per post. When the owner has a resource (made by hand or
with `images`), mark it done and re-run the frontier to show what it freed:

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/scripts/brief_status.py <renders>/<id>/brief.md done
```
