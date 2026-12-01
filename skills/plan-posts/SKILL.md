---
name: plan-posts
description: Plan a batch of posts of a reelforge project in one go. Proposes about twice as many candidate posts as asked for, each with post type, format, a one-line angle and a hook, drawn from the facts, the swipe file of `viral`, the lessons of `analyze`, the hook examples and the niche, and different from recent posts and from each other. The owner picks; the skill writes one Batch plan with the posts chosen, the resources they share and the candidates discarded, with the reason. Use when the owner wants several posts at once ("a batch of five posts", "plan five posts in one go"); when they get published is not its job. It writes no brief: `to-briefs` turns the plan into briefs, then `prepare-post` makes each post.
argument-hint: "<number of posts> [post types] [formats] [--example]"
---

# Plan posts

Request: `$ARGUMENTS`: the number of posts wanted (ask when missing), and optionally the post
types and formats to use. With `--example` (or when the owner says the batch is a test) it is a
test batch under the examples folder.

This skill gives the overview of a batch and records the decisions taken with the owner. It
proposes, the owner chooses: the plan holds only what was agreed together, never a choice the
owner did not see. Talk to the owner in their language; write every text that will reach a post
(angles, hooks) in the content language of the page, `page.language`. **Write no brief**: that is
the `to-briefs` skill's job, and it starts from the plan this skill writes.

## 0. The project

Run `reelforge info --json` from the project. If it fails (no `reelforge.toml`, a broken brand
pack), show its one line and stop; a missing configuration is the `init` skill's job. If
`reelforge` is not on PATH, say to install it at the plugin's version and stop. From the JSON keep
`folders` (`content`, `renders`, `examples`), `states`, `page.language`, `page.formats`,
`page.preset`, `post_types` and `knowledge`.

Read the knowledge files that exist, and say in one line which of these are declared but missing
(`exists: false`) or not declared, then go on with what there is; a young project can still plan
a batch:

- `niche`: who the page talks to and the field; every candidate must speak to it.
- `swipe`: the hook formulas that work now in the niche, written by the `viral` skill.
- `lessons`: what the page's own numbers say, written by the `analyze` skill. **Our numbers beat
  other people's**: where a lesson and the swipe file disagree, follow the lesson.
- `hook_examples`: good and bad hooks of the page.
- `copy_rules`: what a post never says and what a type must hold; a candidate that breaks a rule
  is not proposed.
- `prepare_post`: the project's rules for the post flow (where the facts come from, its sources);
  its rules win over any idea of this skill.

## 1. What is already there

- **The facts**: what the project offers to write about, from the sources `prepare_post` names
  (a facts folder, a facts command of a post type in `post_types.<type>.facts_command`, the web).
  Every candidate rests on facts the owner can check; note their sources.
- **The existing posts, in every state**: the `<id>/` folders under each `states.<state>.path` and
  under `folders.examples`, and the briefs and plans already in `<renders>/` (`<id>/brief.md`,
  `plans/`). Their ids are taken. Read the `copy.json` of the most recent ones (the last ten or
  so, newest first) for their angle and hook, and the chosen and discarded posts of earlier
  Batch plans.

## 2. The candidates

Propose about **twice as many candidates as the posts asked for** (at least one more), numbered,
one line each:

```
1. rent-or-buy · explainer · reel + carousel · Renting is not throwing money away · "You've been told renting is throwing money away. Here's the math."
2. emergency-fund · explainer · reel · Three months of savings is a rule of thumb, not a law · "Three months of savings? Says who?"
```

Each candidate has:

- an **id**: short kebab-case, valid as a folder name, and **never the id of an existing post in
  any state**, of an example, of a brief or of another candidate;
- a **post type**: a key of `post_types` (those the owner asked for, when they did);
- its **formats**: from `page.formats` (those asked for, when they did), by default the formats of
  `page.preset`;
- an **angle** in one line and a **hook**, both in `page.language`.

Draw them from the facts, the formulas of the swipe file, the lessons and the hook examples, and
vary them: **no two candidates share an angle or a hook formula, and none repeats the angle or
the hook formula of a recent post**. Under the list, say in one line which source each candidate
comes from when it is not obvious (a lesson, a formula of the swipe file).

Then ask the owner to pick the posts, and to change any angle, hook, type or format they want.
Apply the changes and show the chosen ones again until the owner agrees. If the owner wants
candidates of a different kind, propose new ones; never fill the batch on your own.

## 3. Shared resources

With the chosen posts agreed, ask what they need that does not exist yet and that more than one
post would use, so it is made once and first: a new presenter outfit sheet (made with the
`images` skill), a meme template, a voice setting. Name each resource with an id (same rules as a
post id) and the posts that need it. Propose only what the chosen posts clearly need; the owner
confirms. A batch may have none.

## 4. Write the Batch plan

Write one file, `<renders>/plans/<YYYY-MM-DD>.md` with today's date, in a `plans/` folder of the
renders folder (`<examples>/plans/` for a test batch). If a plan of that date exists, never
overwrite it: add `-2`, `-3` and so on. It has three sections, in this order:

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
- Asked of it: <what the owner asked, for example a front and a three-quarter pose>

## Discarded

- side-hustle-tax · explainer · reel · <angle> · "<hook>": too close to the hook of a recent post
```

Under **Chosen**, one subsection per post with what was agreed: type, formats, angle, hook, the
facts to use with their sources, the model (the post type's model unless another was agreed) and
the shared resources it needs (`none` when none). Under **Shared resources**, one subsection per
resource (write `None.` when there is none). Under **Discarded**, every candidate not chosen, in
its one-line form, with **the reason** the owner gave or the one agreed (repeats a recent post,
not for now, weak facts), so a later batch can reuse it.

Then show the path of the plan and say that `/to-briefs <plan path>` turns it into one brief per
post and per shared resource.
