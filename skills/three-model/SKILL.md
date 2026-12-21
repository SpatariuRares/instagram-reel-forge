---
name: three-model
description: Create or register a Three.js model in a reelforge brand pack so scene3d slides can place it by id - module, catalog entry (revision, controls, defaults, limits) and an eye-checked preview. Use for a 3D object, character or prop in covers, carousels or reels, or when `reelforge check` says brand.toml has no [three] table.
argument-hint: "[model id]"
---

# Three.js model

Model: `$ARGUMENTS` (if empty, ask for a lowercase-dashed id).

The README's "Three.js models of the brand pack" section documents the `[three]` table, the
catalog and the `scene3d` slide. The model's code lives in the brand pack; a post only names it and
sets its controls. `reelforge three check` validates the table and catalog; `reelforge three
preview <id> [control=value …]` renders a PNG.

Constraints the engine relies on:

- `[three]` has `folder` (ask the owner, default `brand/three`) and `library`, which must point at
  one ES module file (e.g. `node_modules/three/build/three.module.min.js` after `npm install three`
  in that folder): node_modules is never copied into a render. Bare-name imports shared by models
  (`studio/shared`) go in `[three.imports]`, each a file of `folder`; a module exporting
  `illuminate(scene)` can light every scene as `stage`.
- `<folder>/<id>.mjs` exports `createModel(controls)` returning `{root, update(controls)}`. `update`
  takes a partial set of controls. Nothing may depend on a clock, `requestAnimationFrame` or the
  previous frame: any frame must draw on its own. One unit is one pixel of the scene.
- An existing model built for a studio page that embeds modules (data: URLs, generated presets)
  needs each import as a file of `folder`, mapped in `[three.imports]`.
- `<folder>/catalog.json` (a list) entry: `id`, `revision` (bump at every visual change),
  `source`, `defaults` (every control; one nesting level allowed, e.g. `face`), `limits`
  (`[min, max]` per number, nested as `face.pupil`), `values` (fixed-choice controls). Keep keys
  the brand's own tools use.

Iterate until `reelforge three check` lists the model with its controls, then preview the poses
or expressions that matter and show each PNG to the owner; fix the module until they approve. A
value refused by preview is outside the catalog limits: widen them only if the owner wants that
range.

Finish by giving the id, its controls, and one `scene3d` slide for the carousel (with `at`) and
one for the reel (with `keyframes`), adapted from the README.
