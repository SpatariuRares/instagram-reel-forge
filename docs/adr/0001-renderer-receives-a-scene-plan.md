# The Renderer receives a Scene Plan, not a HyperFrames project

The Engine hands the Renderer a provider-neutral Scene Plan (scenes, durations, sounds, the
Voiceover and its timings) and the provider owns everything after it: block templates, format pages,
HTML assembly, check, render and snapshot. We chose the wide boundary over wrapping only the
`npx hyperframes` calls of `render.py` because the block templates, the composition attributes
(`data-start`, `data-composition-id`, `window.__timelines`) and the audio mixing are all
HyperFrames; a narrow seam would leave every future provider parsing HyperFrames HTML.

## Consequences

- Block templates move under a folder per Renderer (for example `blocks/point/hyperframes/`), for
  engine blocks and brand-pack blocks alike. This is a breaking change for brand packs: there is no
  fallback to the old location, a brand-pack block must be moved.
- No second provider is written now: HyperFrames is the only implementation until a concrete
  need appears.
- `api.py` stops exposing HyperFrames by name (`check_hyperframes`); the old names stay as
  deprecated aliases for one minor version, and the reference projects in
  `tests/riferimento/` move under the HyperFrames provider.
