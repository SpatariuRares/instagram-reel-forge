# instagram-reel-forge

Turns the copy and the research of a post into Instagram reels, carousels and single images, in the
voice and look of a brand pack, with the AI services the project chose.

## Language

### The system

**Engine**:
instagram-reel-forge itself: the rules, models, blocks and commands shared by every project.
_Avoid_: framework, the tool

**Page Type**:
What kind of page a project runs (one of the Engine's Page Type Presets: `educational`, `meme`,
`news-recap` or `promotional`), chosen in `[page] type`; the third level between the Engine and the brand
pack, it decides what gets produced.
_Avoid_: page kind, niche, category

**Page Type Preset**:
The Engine data of one Page Type: its default model, formats and post type, the critiques that
run, the copy rules, the main metric and a one-line description; `reelforge info --json` gives it
resolved as `page.preset`.
_Avoid_: profile, template, page config

**Scene Plan**:
The provider-neutral description a **Renderer** uses to make a post: one static frame for a
single image, ordered slides for a carousel, or timed scenes, sounds and **Voiceover** for a reel.
_Avoid_: composition, timeline, HyperFrames project

**Handoff**:
The self-contained, versioned contract (`handoff.json`, `handoff_version: 1`) written by
`reelforge render` in a post's render folder with its identity, stripped caption, media paths, reel
cover timing and creative choices, so an external publishing app can consume rendered posts without
importing Engine code.
_Avoid_: queue manifest, bundle

**Series**:
The editorial series a post belongs to (`series` of `copy.json`, a nonblank string the project
names), independent of its model and formats; kept by `variants pick`, carried by the **Handoff**,
never shown to the blind reader.
_Avoid_: model, format, category

**Mark**:
The logo of a brand pack (`[identity] mark`, an SVG with its viewBox), shown in the brand slot of
every block beside the name. Optional: without it the brand slot shows the name only.
_Avoid_: icon, placeholder logo

**Batch plan**:
The overview of a batch of posts agreed with the owner, written by the `plan-posts` skill as one
Markdown file per batch, `plans/<date>.md` in the renders folder, with three sections: the posts
chosen (id, post type, formats, angle, hook, facts, model), the shared resources they need, and
the candidates discarded with the reason. It records decisions and holds no brief; `to-briefs`
turns it into one **Post brief** per post and per shared resource, each pointing back to it.
_Avoid_: batch spec, content calendar, schedule

**Post brief**:
The decisions already made for one post of a batch, written by the `to-briefs` skill as
`brief.md` in the post's work folder in the renders folder: a TOML header between `+++` lines
(`id`, `kind` post or resource, `type`, `formats`, `blocked_by`, `status` ready, in-progress or
done, `plan`) and a body with the angle, hook, facts to use, model, acceptance criteria (the
critiques of the **Page Type Preset**) and a log of departures. A shared resource, such as a new
outfit sheet, is a brief of kind `resource` that blocks the posts needing it.
_Avoid_: ticket, task, post spec

**Insights**:
The `insights.json` file written beside a published post by an external publishing app (with each
published kind's timestamp and reading checkpoints) and read by `reelforge report` to join
performance metrics with creative choices, with no Instagram API calls inside the Engine.
_Avoid_: analytics API, Meta stats

### AI services

**Provider**:
An external service the Engine delegates one kind of work to; the project chooses one per kind.
_Avoid_: backend, vendor, integration

**Speech Provider**:
The Provider that turns a script into spoken audio (for example ElevenLabs).
_Avoid_: voice AI, voice model, TTS

**Speech Model**:
A setting of a Speech Provider: which of its models performs the script (for example `eleven_v3`).
_Avoid_: voice model, provider

**Voice**:
The presenter's voice as one Speech Provider knows it; part of the brand's identity.
_Avoid_: voice id, speaker

**Voiceover**:
The spoken audio of one post, made in its Voice from the post's script, with the time each block
of the script starts.
_Avoid_: voice, track, narration

**Transcription Provider**:
The Provider that writes down what it hears in spoken audio, to check it against the script.
_Avoid_: Whisper, speech-to-text

**Script Guide**:
How to write a script for one Speech Provider and Speech Model: its expressive tags and their use.
_Avoid_: prompt guide, tag list

**Renderer**:
The **Provider** that turns a **Scene Plan** into a reel video, carousel slide images or a
standalone image.
_Avoid_: video engine, engine, motore video

**Image Provider**:
The Provider that generates illustrations and images from a prompt and reference images:
`codex`, `agy` or `openai-compatible`. A project may declare several in order of preference; the
first draws unless a command picks another declared one for its run.
_Avoid_: image AI, image generator

**Talking pose**:
A pose of the presenter, listed per outfit in the brand pack, that has mouth patches and a fit
file, so the **Engine** can move her mouth over it while the **Voiceover** plays.
_Avoid_: animated pose, speaking pose

**Mouth sheet**:
The image of one **Talking pose**'s head with the neutral mouth and six mouths, from which the
mouth patches of that pose are cut.
_Avoid_: viseme sheet, face sheet

**Eyelid sheet**:
The image of one **Talking pose**'s head twice, eyes open and eyes closed, from which the eyelid
patch of that pose is cut. A **Talking pose** with an eyelid patch blinks.
_Avoid_: blink sheet, eye sheet

**Presenter track**:
The file the presenter track step writes next to `voice.wav` once the **Voiceover** is final:
one viseme per frame, the talking bob, the blink times and the pose changes (`poses`), which
`render` reads to lip sync each **Talking pose**, make it blink (if it has an eyelid patch) and
switch it to the other talking poses of the outfit.
Without it the presenter stays still.
_Avoid_: lip sync file, mouth track, viseme file
