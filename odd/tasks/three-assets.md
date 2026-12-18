# Three.js models of the brand pack

Objective: reusable Three.js models registered once in the brand pack and placed by ID, with
independent instances and keyframes, in covers and inner scenes of carousels and reels.
Branch: `feat/three-assets` (from develop). Delivery: ask-on-risk. Tests: unittest via uv.

## Specs

- S1 (brief, item 1) "Offri un flusso per creare, vedere in anteprima e registrare un modello
  Three.js del brand con ID, revisione, modulo, controlli, valori iniziali e limiti. Permetti di
  importare un modello già presente. Mantieni separati il codice del brand e i dati dichiarativi
  del post."
  Accepted design: `[three]` table of brand.toml (folder, catalog, three library, imports, stage);
  catalog entries `{id, revision, source, defaults, limits, values}`; `reelforge three check` and
  `reelforge three preview <id> [control=value…]`; a skill for creating or importing a model.
- S2 (brief, item 2) "Permetti di istanziare il modello in copertina e nelle scene interne. Ogni
  istanza ha posizione, scala, rotazione e controlli indipendenti. Un modello può comparire più
  volte nella stessa scena."
  Accepted design: engine block `scene3d` (can open the post as the cover) with `instances`.
- S3 (brief, item 3) "Per un carosello statico renderizza il fotogramma scelto. Per reel e slide
  animate valuta i controlli in base al tempo della composizione, anche quando si salta
  direttamente a un fotogramma. Mantieni trasparenza e ordine dei livelli."
  Accepted design: `at` (seconds) picks the still; in the reel the runtime draws from `hf-seek`
  time minus the scene start; numbers interpolate, other values step.
- S4 (brief, item 4) "Integra il controllo dei riferimenti in `check`, la preparazione in `fill`
  e la resa in `render` e `deliver`. Invalida la cache quando cambiano modello, moduli condivisi,
  materiali, texture o configurazione. Conserva il supporto per i post 2D esistenti."
- S5 (acceptance) "Usa un progetto temporaneo. Crea un oggetto nuovo e registra il robot
  esistente. Componi una slide statica e un reel con lo stesso modello. Verifica che il robot
  guardi in direzioni diverse ai due estremi del primo secondo e che il fotogramma intermedio
  coincida con quello della slide allo stesso tempo. Controlla che due istanze non condividano lo
  stato e che una modifica al modello aggiorni la consegna. Per un ID sconosciuto o un valore
  fuori intervallo indica scena, istanza e campo prima del render. Ripeti il controllo con un
  post solo 2D."
- S6 "Documenta un esempio completo per ciascun formato. Lascia intatti i post reali e i
  registri di pubblicazione."

## Tasks

- [x] T1 S1,S4 inline — `[three]` in brand.toml, catalog loading and validation (`three/`),
  `reelforge three check`. Commit cf7169e.
- [x] T2 S2,S3,S4 inline — block `scene3d`: copy.json checks with scene/instance/field messages,
  fill, browser runtime, staging and importmap, only when a post uses it. Commit cf7169e.
- [x] T3 S4 inline — deliver fingerprint covers the three folder and library (RED observed
  without the change). Commit cf7169e.
- [x] T4 S1 inline — `reelforge three preview`, skill `three-model`, README examples per format,
  post-writer. Commits cf7169e and the docs commit.
- [x] T5 S5,S6 inline — acceptance on a temporary project (scratchpad), real HyperFrames; unit
  tests in tests/test_three.py. Real posts and publication records untouched.

## Log

- L1 (2026-12-18) User: "Richiesta da Spati per ReelForge: vogliamo creare e registrare asset
  Three.js riutilizzabili nel brand pack e richiamarli per ID in copertina e nelle scene interne.
  Un modello per oggetto, più istanze indipendenti, parametri e keyframe. Lo stesso robot deve
  poter produrre una slide statica e animare lo sguardo in un reel. Oggi Spati genera PNG statici
  tramite cover.art. Leggi il brief locale /Users/raresspatariu/dev/spAttI/REELFORGE-ASSET-3D.md
  con esempio e criteri di verifica. Conferma la ricezione e proponi come integrarlo nel motore
  preservando i post 2D. Per ora solo analisi, senza modifiche, pubblicazioni o operazioni
  remote."
- L2 Spike (scratchpad): robot.mjs live in a HyperFrames 0.8.204 composition, drawn on `hf-seek`;
  gaze differs 0 s vs 1 s, second instance unchanged, reel 0.5 s = slide 0.5 s, reverse seeks
  identical (RGB diff, SwiftShader). 2 s reel at 30 fps in ~27 s. Needs a real GSAP timeline;
  defaults merged before createModel.
- L3 User: "vabene" then "fallo" — implement the proposal.
- L4 Acceptance (scratchpad/accept, Spati robot + timbro registered, a new `cube` model, real
  fill/render/deliver with HyperFrames 0.8.204): check passes; render passes HyperFrames and
  motion checks; on the reel page (WebGL readPixels) gaze differs 0 s vs 1 s for «protagonista»,
  «spalla» identical, seek back identical, the still at 0.5 equals the reel frame at 0.5; deliver
  reused unchanged, rendered again after robot.mjs changed; unknown model and gaze 45 stop before
  render with slide/instance/field; a 2D post fill is byte-identical to the develop engine.
  Fixes found by it: dynamic imports resolved from the page, canvas `flex: 1 1 0`, room for the
  rotated tag, a deeper stamp so the reel motion check passes. `three preview` writes a
  transparent 1080 PNG. Full suite 954 OK (skipped 38), ruff clean.
- L5 Decisions: scene3d is not in the bundled previews (they have no models), test says why; the
  explainer's kind list now names scene3d. Spati must ship its generated presets as a file
  (`presets.mjs`) and declare face limits as `face.<param>` to register the robot as is.
