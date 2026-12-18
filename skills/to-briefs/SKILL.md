---
name: to-briefs
description: Turn a batch of posts (a Batch plan written by `plan-posts`, or one decided in the conversation) into one Post brief per post and one per shared resource (a new outfit sheet, a meme template), each with its decisions, its acceptance criteria and what blocks it, so that each post can then be prepared on its own with `prepare-post`. Also answers which briefs are ready, which are blocked and by what, and which are done. Use when the owner has agreed several posts to make and wants them written down, or asks where the batch stands.
argument-hint: "[batch plan path | status] [--example]"
---

# To briefs

Request: `$ARGUMENTS`. With the path of a Batch plan (or when the newest plan in `<renders>/plans/`
is the batch the owner means), the plan is the input (section 1). With `status` (or a question such
as "what is ready?"), only report the frontier (section 4) and stop.

This skill records decisions; it does not make new ones. Everything a brief holds was agreed with
the owner, in the Batch plan or in this conversation: if something a brief needs was never decided
(the hook of a post, its formats), ask, do not invent it. Talk to the owner in their language;
write every text that will reach the post (angle, hook) in the content language of the page.

## 0. The project

Run `reelforge info --json` from the project. If it fails (no `reelforge.toml`, a broken brand
pack), show its one line and stop. If `reelforge` is not on PATH, say to install it at the
plugin's version and stop. From the JSON keep `folders` (`renders`, `examples`), `states`,
`page.language`, `page.formats`, `page.preset` and `post_types`.

The briefs live in the work folder of each post, next to `plan.md` and `critique/`:
`<renders>/<id>/brief.md`. For a test post (`--example`, or when the owner says the batch is a
test) the folder is `<examples>/<id>/brief.md` instead, and every later command takes
`--example`.

## 1. The batch

**From a Batch plan** (written by the `plan-posts` skill under `<renders>/plans/`, or
`<examples>/plans/` for a test batch): read it instead of the conversation. Each subsection of
**Chosen** is a post brief (its id, type, formats, angle, hook, facts and model, and the resources
under "Needs" become its `blocked_by`); each subsection of **Shared resources** is a resource
brief; **Discarded** is not written. Every brief then has `plan` set to the plan's path relative to
the folder that holds the briefs (`"plans/2026-12-01.md"`). Check the ids again, as below: a post
may have been made since the plan was written. Anything the plan leaves open, ask.

**From the conversation**, when there is no plan: collect the posts agreed: for each, its id, post
type (a key of `post_types`), formats (from `page.formats`), angle, hook, the facts to use (with
their sources) and the model (the post type's model, or another one agreed). Then the shared
resources: anything two or more posts need that must be made once and first, such as a new
presenter outfit sheet (made with the `images` skill) or a meme template. Each resource is its own
brief, of kind `resource`, and blocks the posts that need it. Posts never block each other.

Ids are short kebab-case names. **An id must not collide with any existing post in any state**:
look for `<id>/` in the folder of every state (`states.<state>.path`), in `folders.examples` and in
the briefs already in the renders folder. On a collision, propose another id.

The acceptance criteria of a post are the critiques of the Page Type Preset
(`page.preset.critiques`), each as one line: "passes `copywriter`", "passes `substance`" and so
on. A resource's acceptance criteria are what the owner asked of it (for example "a front and a
three-quarter pose, same face as the brand presenter").

## 2. Show the list and wait

Show the numbered list of briefs, resources first, one line each:

```
1. winter-outfit (resource): the presenter's winter outfit sheet. Blocked by: none
2. rent-or-buy (explainer, reel + carousel): "Renting is not throwing money away". Blocked by: winter-outfit
3. emergency-fund (explainer, reel): "Three months is a myth". Blocked by: none
```

**Write nothing until the owner approves the list.** Apply their changes and show it again.

## 3. Write the briefs

For each brief, create `<renders>/<id>/brief.md` (or under `<examples>`). It opens with a TOML
header between two `+++` lines, then the body:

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

Header fields: `id` (the folder name), `kind` (`post` or `resource`), `type` and `formats` (posts
only), `blocked_by` (ids of other briefs, `[]` for none), `status` (`ready`, `in-progress` or
`done`; a new brief is `ready`) and `plan` (the Batch plan the brief came from, relative to the
folder of the briefs, such as `"plans/2026-12-01.md"`; `""` when it came from the conversation). A
resource brief has the same header without `type` and `formats`, and a body with what to make, its
acceptance criteria and the log.

With a reader test (`reader_test` of `reelforge info --json`), a post brief may end its header
with a `[reader_test]` table for this post alone, such as `profiles = ["dev-junior"]` or
`variants = 3`: the profiles that read it and the page values it changes (the README's "Reader
test" section has the keys). Write it only when the owner asks for it.

Never overwrite an existing `brief.md`: if one is there, show it and ask.

## 4. The frontier

After writing, and whenever the owner asks where the batch stands, run the frontier script next to
this file, from the project, on the folder that holds the briefs. It needs a Python of at least
3.11 and nothing else:

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/scripts/frontier.py <renders or examples folder> [--json]
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/scripts/frontier.py <renders/plans/<date>.md> [--json]
```

(`python3 …/frontier.py …` works as well when `python3` is 3.11 or later.)

Given a folder, it lists every brief in it. Given a Batch plan under `<renders>/plans/` (or
`<examples>/plans/`), it reads the briefs of that folder and lists only those whose `plan` names
that plan, the view of one batch; briefs of other batches still block and free them, and the
problems of every brief are still printed.

It lists each brief as `ready` (all its blockers done, itself not done), `blocked` (with the ids
still blocking it), `in progress` or `done`, and prints one line per problem of a header, naming
the brief (its folder) and the field (a missing required field, an unknown kind or status, an `id`
that is not the folder name or that two briefs share, a `blocked_by` that names no brief, a
cycle). A brief whose header cannot be read is one problem; the briefs it blocks stay blocked by
it. Exit code 0 without problems, 1 with problems, 2 when the folder or plan does not exist.
`--json` gives
`{"briefs": [{"id", "kind", "status", "state", "waiting_on", "path"}], "problems": [{"brief",
"field", "message"}]}`, with `state` one of `ready`, `blocked`, `in-progress`, `done`.

Fix every problem it reports in the briefs you wrote, then show the owner the frontier and say
which ready post they can start with `/prepare-post <id>`, one session per post. A resource is
made by hand or by the skill that makes it (`images` for an outfit sheet). Once the owner has it,
set the resource brief to `done` with the status script next to this file (it changes only the
`status` line of the header), then run the frontier again to show the posts it freed:

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/scripts/brief_status.py <renders>/<id>/brief.md done
```

It prints `<id>: <old> -> <new>`; it also takes `ready` and `in-progress`.
