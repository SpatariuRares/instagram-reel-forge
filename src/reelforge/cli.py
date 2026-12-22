"""The engine command line: the commands that make a post, from the configuration (reelforge.toml,
found by walking up from the current folder) and from the brand pack, with nothing of the
publishing (queue, calendar, studio, which belong to the project). `reelforge <command>` (or
`python -m reelforge <command>`); a project extends it with its own commands (run, options).

    init [answers…]         # a new project here: reelforge.toml and a brand pack skeleton from
                            # the answers (flags or --answers <file.json>, reelforge/init.py);
                            # on a configured project it prints the configuration, writes nothing
    info [--json]           # the resolved project: root, folders, states, page, post types,
                            # brand pack and the [knowledge] files, for people or for skills
    provider                # each kind of work with its Provider and the ones the engine knows
    provider set <kind> <name>  # changes the Provider of a kind in [providers] of reelforge.toml:
                            # changes the line of that kind or adds it, and leaves the rest of
                            # the file byte-identical; stops, writing nothing, on an unknown kind
                            # or name or on settings the new Provider needs and the project lacks;
                            # a new Speech Provider says which section the voice file needs
    facts <type> <id>       # facts.json of the post from the source of its type (post_types of
                            # reelforge.toml), among the drafts or in the folder of its state
    sync                    # preview each model's example in the configured formats, in
                            # <renders>/preview/<model>/
    reference               # rewrite folders.reference with example projects for page.formats
    check <name>            # the rules on copy.json and facts.json, without composing, then any
                            # project checks declared in [checks] of reelforge.toml; also the
                            # formats of the post, the carousel assets ([[assets.required]] of
                            # brand.toml, assets.json of the post), and that the caption and the
                            # slide sources never cite facts.json `inspiration`, e.g.
                            #   skydive: slide 3 needs logos/alter.png, which is missing in …
    presenter-track <name>  # (extra dependencies) after the final audio: voice.wav analysed once
                            # into voices/presenter-track.json (visemes, talking bob, pose
                            # changes on the word timings of timings.json), which
                            # render reads to lip sync the talking poses; without it she stays
                            # still; run it again when the audio is redone
    montage assemble <name>  # a montage reel: the cuts of <post>/cuts.json (clip, in, out,
                            # zoom, focus) from the footage folder (`footage` of copy.json,
                            # relative to the project root) burned into
                            # <renders>/<name>/montage/footage.mp4 (1080x1920, 30 fps, H.264,
                            # punch-ins, 12 ms audio fades at each cut, HDR tone-mapped to SDR)
                            # and the cut audio, cleaned, as <post>/voices/voice.wav; encodes
                            # again only when cuts.json, a clip or the engine version change;
                            # stops on a missing clip, in >= out, out past the clip's end
    montage silences <name> [--json]  # the speech ranges of each clip of the footage folder
                            # (silencedetect -38 dB, 0.32 s), the raw material of a cuts.json;
                            # writes nothing
    fill <name>             # projects in <renders>/<name>/ for page.formats (reel, carousel, image)
                            # or, if copy.json has it, the `formats` of the post, e.g.
                            # {"formats": ["carousel"]} for a carousel-only post
    render <name>           # fill, check and render page.formats or the post formats (reel.mp4,
                            # post-N.jpg or post-N.mp4 for an animated
                            # slide, image.jpg);
                            # always write caption.txt and handoff.json
                            # reel audio at social level; stops if the reel is slow; then the
                            # [checks] after_render commands on <renders>/<name>/
    render <name> reel|carousel|image|caption  # only that piece, even when not configured;
                            # refresh handoff.json; immagine = image in this position
    deliver <name> [--force] [--json]  # a delivery to open with one command: check, render
                            # again only what changed (texts, facts, logos, brand pack, templates,
                            # engine version) or is missing, check order, number and size of the
                            # slides against the template, then <renders>/<name>/delivery/ with
                            # slides/01.jpg… (an animated one .mp4), caption.txt,
                            # preview.html (one page) and
                            # <name>.zip; prints the preview and the zip, --json every absolute
                            # path; --force renders everything again. Example:
                            #   reelforge deliver skydive && open out/skydive/delivery/preview.html
    variants check <name> [--json]  # the reader test ([reader_test] of reelforge.toml, the
                            # brief's [reader_test] over it): the effective settings, the text
                            # variants in <renders>/<name>/variants/NN/copy.json checked (the
                            # rules of check, exact duplicates), for each one the JSON its reader
                            # sees and the request to a fresh reader per profile, the readings
                            # still missing; e.g. variant 03: to read by dev-junior
    variants record <name> <id> <profile> <answer.json|-> [--opinion]  # one reader's answer,
                            # checked (the story, a score per criterion on the scale, the doubt
                            # and its slide) and kept with the text it read as its next reading
                            # (`readings` of the profile, 1 by default); a reading that does not
                            # hold is not kept, one more than asked stops: --opinion keeps it,
                            # shown by rank, never counted
    variants rank <name> [--json]  # the finalists, strictly above the threshold of every
                            # profile (the readings of a profile combined by its `aggregate`),
                            # by the lowest score then the id, with what each reader understood
                            # and the opinions, and finalists.zip; none: the recurring problems,
                            # exit 1
    variants pick <name> <id> [--prune] [--below "<reason>"] [--by <name>]  # the finalist
                            # chosen into the post's copy.json among the drafts (never an
                            # approved post), with the decision in choice.json (who, when, the
                            # scores, the finalists); --below picks a variant every reader read
                            # that is not a finalist, with the author's reason; an earlier choice
                            # goes to variants/choices/; `check` and `render` then stop if its
                            # visible text changes; --prune removes the other variants, their
                            # readings and the zip. Examples:
                            #   reelforge variants pick skydive 04
                            #   reelforge variants pick astra 05 --below "the new cover"
    variants unpick <name>  # the choice undone (kept in variants/choices/), copy.json as it is
    three check             # the Three.js models of the brand pack ([three] of brand.toml, the
                            # catalog): each model with its revision and its controls
    three preview <model> [control=value…]  # a still of one model (the catalog's defaults for
                            # the controls not given, `face.pupil=80` for a nested one),
                            # checked against the catalog, as <renders>/three/<model>.png.
                            # Example: reelforge three preview robot expression=felice gaze=15
    approve <name>          # after the texts are approved: from the drafts to the approved, with
                            # commit and push in the content repo (when content/ is not a git
                            # repo of its own, it just moves and says nothing was committed)
    mark-published <name>   # the published post among the published, with commit and push
                            # (the same without a repo of its own)
    record <name> --url=<permalink> --date=YYYY-MM-DD [--account=<handle>] [--formats=a,b]
                            # [--json]: a post already published by hand, recorded locally:
                            # publication.json (permalink, date, account, formats; account from
                            # page.account and formats from the post without them) and the folder
                            # moved to the published, every file kept; no network, no commit or
                            # push, no Instagram; the same record again does nothing, other data
                            # stops and keeps the original. Example:
                            #   reelforge record skydive --url https://www.instagram.com/p/EXAMPLE/
                            #     --date 2026-12-16 --account=my.page
    handoff <post> [--json]  # live Handoff contract for one post, with state, its formats and
                            # readiness; `problems` names each missing, empty or extra slide
    handoff --approved [--json]  # live Handoff contract for every approved post
    motion <reel.mp4>       # still stretches, beats and thresholds of a reel
    loudness <reel.mp4>     # the loudness of a reel (LUFS and peak), as it is
    illustration <name> "<subject>"  # the illustration of a slide with the project's Image
                            # Provider, among the drafts of the brand pack; in the post only
                            # once approved
    image <kind> <name> <prompt.txt> [references…]  # any image with the project's Image
                            # Provider, among the drafts of the brand pack: sheets (of the
                            # presenter), memes or illustrations
                            # illustration and image take --provider=<name>: another Image
                            # Provider declared in providers.images, for this run only
    outfit <sheet> <name>   # (extra dependencies) from the 3×2 sheet the cut-out poses
    expressions <sheet> <outfit> <1-4>  # the six half-length expressions of sheet n
    mouths <sheet> <outfit> <pose>  # (extra dependencies) from the 4×2 mouth sheet the six
                            # mouth patches of a talking pose and its fit file
    eyelids <sheet> <outfit> <pose>  # (extra dependencies) from the 2×1 eyelid sheet the
                            # eyelid patch of a talking pose, into its fit file: she blinks
    import-mascot <mascot folder> <outfit> [--force]  # (extra dependencies) a Talking
                            # Explainer mascot as an outfit: its poses, the mouths and the
                            # eyelids of its talking poses with their fit files, its faces
                            # as expressions, its fx stickers in fx/ beside the presenter,
                            # its sources in <outfit>-source/, the Talking Explainer license
                            # with each; prints the [presenter] values to paste; stops,
                            # writing nothing, on an existing outfit folder unless --force
                            # (which replaces it); no Image Provider
    hook-check              # (the Claude Code plugin hook) `check` on the post of the file in
                            # the PostToolUse payload on stdin; exit 2 with broken rules or
                            # failing checks, exit 0 with stderr if extra checks could not run
    --help, -h              # this list, from any folder; `<command> --help` too, except init
                            # and provider, which have their own

With `--example` texts and renders all live in <examples>/<name>/, never with the real posts;
with `--content=<dir>` and `--out=<dir>` the chosen content and renders in place of the project's.

The names of the first release still work as aliases: riferimento (reference), livello
(loudness), illustrazione (illustration), immagine (image, with the kinds fogli, meme and
illustrazioni), espressioni (expressions), render parts carosello, immagine and didascalia,
and --esempio.
"""

import contextlib
import json
import re
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from . import (
    assets_check,
    blocks,
    brand,
    checks,
    delivery,
    eyelids,
    handoff,
    hook,
    hyperframes,
    images,
    import_mascot,
    info,
    init,
    loudness,
    media_probe,
    montage_media,
    motion,
    mouths,
    outfit,
    paths,
    post_formats,
    provider,
    publication,
    reader_test,
    series,
    states,
    three,
    visemes,
)
from .config import ConfigError, project
from .content import composed
from .facts import FactsError
from .facts import write as write_facts
from .models import all_models
from .reference import write as write_reference
from .render import CAPTION, PARTS, prepare, preview, render

USAGE = __doc__
# The help options, as the first argument or right after the command: the help of the command
# line or of the command, before any configuration is read. Further on they are arguments.
HELP = ("--help", "-h")
# The commands the command list names, the first word of each of its lines: those whose help it is.
COMMANDS = set(re.findall(r"^ {4}(\w[\w-]*)", USAGE, re.MULTILINE))
# The engine options: the trial post and the chosen folders; `--esempio` is the older spelling.
EXAMPLE = ("--example", "--esempio")
FOLDERS = ("--content=", "--out=")
# The option of the image commands that picks the Image Provider of the run.
PROVIDER = "--provider="
# The commands that draw images, the only ones that take it.
DRAWING = ("illustration", "image")
# The older command names, mapped to the English ones.
ALIASES = {
    "riferimento": "reference",
    "livello": "loudness",
    "illustrazione": "illustration",
    "immagine": "image",
    "espressioni": "expressions",
}


def ready() -> None:
    """Reads reelforge.toml, the brand pack, its blocks and its models before any command: without
    them, with a missing field or with a block or a model in an older layout, the command stops
    with one line and writes nothing."""
    try:
        project()
        blocks.catalog_of(brand.current())
        all_models()
    except ConfigError as error:
        sys.exit(str(error))


def options(argv: list[str]) -> tuple[list[str], Path, Path]:
    """The arguments without the engine options, and the content and renders folders they say:
    the project's, examples/ for a trial post (`--example`), or the chosen ones (a tool working
    from a worktree can point at the main checkout). The options it does not know stay among the
    arguments."""
    example = any(arg in EXAMPLE for arg in argv)
    content, out = (paths.EXAMPLES, paths.EXAMPLES) if example else (None, None)
    chosen = [arg for arg in argv if arg.startswith(FOLDERS)]
    for arg in chosen:
        name, _, path = arg.removeprefix("--").partition("=")
        content, out = (Path(path), out) if name == "content" else (content, Path(path))
    rest = [arg for arg in argv if arg not in EXAMPLE and arg not in chosen]
    return rest, paths.CONTENT if content is None else content, paths.OUT if out is None else out


def checked(cf: str, content: Path, out: Path | None = None) -> str:
    """`check`: the rules on copy.json and facts.json of the post, without composing the projects,
    followed by any project check commands in [checks]; stops with the reason if any fail.
    The formats of the post (`formats` of copy.json) and its series (`series`) are checked with
    them, and the assets of its carousel (assets_check) if it has one."""
    post = composed(cf, content)
    try:
        series.of(post)
    except series.SeriesError as error:
        sys.exit(f"{cf}: {error}")
    if "carousel" in (post_formats.required(cf, content) or ()):
        assets_check.required(cf, post, content)
    _chosen_text(cf, content, paths.OUT if out is None else out)
    config = project()
    if config.checks:
        report = checks.run(config.checks, cf, config.root)
        if report.failures:
            sys.exit(report.failure_message(cf))
        if report.unavailable:
            print(report.unavailable_message(cf), file=sys.stderr)
            sys.exit(checks.UNAVAILABLE)
    return f"{cf}: the rules hold"


def run(args: list[str], content: Path, out: Path) -> bool:
    """The engine command in `args`, on `content` and `out`; False if it is not an engine
    command."""
    if args:
        args = [ALIASES.get(args[0], args[0]), *args[1:]]
    # The Image Provider of this run only, among those of providers.images. The commands of the
    # project keep their own arguments.
    provider = {}
    if args and args[0] in COMMANDS and (given := [a for a in args if a.startswith(PROVIDER)]):
        if args[0] not in DRAWING:
            sys.exit(
                f"{PROVIDER}<name> is only for the commands that draw images: {', '.join(DRAWING)}"
            )
        if len(given) > 1:
            sys.exit(f"{PROVIDER}<name> is given twice: give it once")
        provider = {"provider": given[0].removeprefix(PROVIDER)}
        args = [arg for arg in args if arg != given[0]]
    match args:
        case ["info"] | ["info", "--json"]:
            info.main(as_json=args[1:] == ["--json"])
        case ["sync"]:
            preview()
        case ["reference"]:
            try:
                print(write_reference())
            except ConfigError as error:
                sys.exit(str(error))
        case ["facts", post_type, post_id]:
            try:
                print(write_facts(project(), post_type, post_id, brand.current().facts))
            except FactsError as error:
                sys.exit(str(error))
        case ["check", cf]:
            print(checked(cf, content, out))
        case ["variants", *rest]:
            _variants(rest, content, out)
        case ["three", *rest]:
            _three(rest, out)
        case ["presenter-track", cf]:
            print(visemes.presenter_track(cf, content))
        case ["montage", *rest]:
            _montage(rest, content, out)
        case ["fill", cf]:
            prepare(cf, content, out)
        case ["render", cf]:
            prepare(cf, content, out)
            render(cf, content, out)
            print(out / cf)
        case ["render", cf, part] if part in PARTS:
            # The caption comes from copy.json and facts.json: no projects to compose.
            piece = PARTS[part]
            if piece != CAPTION:
                prepare(cf, content, out, formats=(piece,))
            render(cf, content, out, [piece])
            print(out / cf)
        case ["approve", name]:
            _state(states.approve, name, content)
        case ["mark-published", name]:
            _state(states.mark_published, name, content)
        case ["deliver", cf, *rest] if not cf.startswith("-") and set(rest) <= {
            "--force",
            "--json",
        }:
            _deliver(cf, content, out, force="--force" in rest, as_json="--json" in rest)
        case ["record", name, *rest] if not name.startswith("-"):
            _record(name, rest, content, out)
        case ["handoff", "--approved"] | ["handoff", "--approved", "--json"]:
            _handoff(None, as_json=args[2:] == ["--json"], content=content, out=out)
        case ["handoff", cf] | ["handoff", cf, "--json"] if not cf.startswith("-"):
            _handoff(cf, as_json=args[2:] == ["--json"], content=content, out=out)
        case ["motion", reel]:
            print(motion.report(media_probe.FFMPEG.motion(Path(reel))))
        case ["loudness", reel]:
            print(loudness.report(media_probe.FFMPEG.loudness(Path(reel))))
        case ["illustration", name, subject]:
            print(images.illustration(name, subject, **provider))
        case ["image", kind, name, prompt, *references] if kind in images.KINDS:
            drawn = [Path(r) for r in references]
            target = images.drafts() / images.folder_of(kind)
            print(images.generate(Path(prompt).read_text(), drawn, name, target, **provider))
        case ["outfit", sheet, name]:
            outfit.outfit(Path(sheet), name)
        case ["expressions", sheet, name, number] if number in ("1", "2", "3", "4"):
            outfit.expressions(Path(sheet), name, int(number))
        case ["mouths", sheet, name, pose]:
            mouths.mouths(Path(sheet), name, pose)
        case ["eyelids", sheet, name, pose]:
            eyelids.eyelids(Path(sheet), name, pose)
        case ["import-mascot", folder, name]:
            import_mascot.import_mascot(Path(folder), name)
        case ["import-mascot", folder, name, "--force"]:
            import_mascot.import_mascot(Path(folder), name, force=True)
        case _:
            return False
    return True


def main(argv: list[str] | None = None) -> None:
    """The entry point of the engine, the `reelforge` command: a command (without arguments,
    those of the command line), or the list of the commands."""
    argv = sys.argv[1:] if argv is None else argv
    # The plugin hook finds its project from the edited file, not from the current folder.
    if argv == ["hook-check"]:
        hook.main()
    # init makes the configuration the other commands read: it runs without one.
    if argv[:1] == ["init"]:
        init.main(argv[1:])
        return
    # The help, as the command or its first option, needs no project.
    if any(arg in HELP for arg in argv[:2]):
        print_help(ALIASES.get(argv[0], argv[0]))
        return
    # provider reads and changes only reelforge.toml: it runs without the brand pack, so a wrong
    # Provider choice can be put right with it.
    if argv[:1] == ["provider"]:
        provider.main(argv[1:])
        return
    ready()
    args, content, out = options(argv)
    if not run(args, content, out):
        sys.exit(USAGE)


def print_help(command: str) -> None:
    """The help of `command` (or of the command line, for a help option): provider has its own,
    the command list is that of the engine commands; it needs no project. An unknown command stops
    with the command list, as it does without the help."""
    if command == "provider":
        print(provider.USAGE)
    elif command in HELP or command in COMMANDS:
        print(USAGE)
    else:
        sys.exit(USAGE)


def _state(command: Callable[[str, Path], states.Move], name: str, content: Path) -> None:
    """`approve` or `mark-published`: one line on what happened. A wrong state, or a move not
    saved in the content repo, stops the command with the reason."""
    try:
        move = command(name, content)
    except states.StateError as error:
        sys.exit(str(error))
    if move.unsaved:
        sys.exit(move.note(name))
    print(move.note(name))


def _chosen_text(cf: str, content: Path, out: Path) -> None:
    """Stops when the post's visible text is not the variant picked in the reader test."""
    try:
        reader_test.guard(cf, content, out)
    except reader_test.ReaderTestError as error:
        sys.exit(str(error))


def _montage(args: list[str], content: Path, out: Path) -> None:
    """`montage assemble|silences`: the footage of a montage reel (montage_media.py)."""
    match args:
        case ["assemble", cf]:
            folder, copy = _montage_post(cf, content)
            try:
                done = montage_media.assemble(project().root, folder, out, copy)
            except montage_media.MontageError as error:
                sys.exit("\n".join(f"{cf}: {line}" for line in str(error).splitlines()))
            print(f"{done.footage}\n{done.voice}\n{done.seconds:.2f} s")
        case ["silences", cf] | ["silences", cf, "--json"]:
            _, copy = _montage_post(cf, content)
            try:
                footage = montage_media.footage_folder(project().root, copy)
            except montage_media.MontageError as error:
                sys.exit(f"{cf}: {error}")
            found = []
            for clip in montage_media.clips(footage):
                speech = montage_media.silences(clip)
                seconds = montage_media.clip_seconds(clip)
                found.append({"clip": clip.name, "seconds": seconds, "speech": speech})
            if args[2:] == ["--json"]:
                print(json.dumps([f | {"speech": [list(r) for r in f["speech"]]} for f in found]))
                return
            for item in found:
                print(f"{item['clip']} ({item['seconds']:.2f} s): {len(item['speech'])} ranges")
                for start, end in item["speech"]:
                    print(f"  {start:.2f}-{end:.2f}  {end - start:.2f} s")
        case _:
            sys.exit("montage assemble <name>, montage silences <name> [--json]")


def _montage_post(cf: str, content: Path) -> tuple[Path, dict]:
    """The folder and copy.json of the montage post `cf`; stops without copy.json."""
    folder = paths.post_folder(cf, content)
    try:
        return folder, json.loads((folder / "copy.json").read_text())
    except FileNotFoundError:
        sys.exit(f"{cf}: {folder / 'copy.json'} is missing")
    except ValueError as error:
        sys.exit(f"{cf}: copy.json is not JSON ({error})")


def _three(args: list[str], out: Path) -> None:
    """`three check|preview`: the Three.js models of the brand pack (reelforge/three)."""
    models = brand.current().three
    if models is None:
        sys.exit("brand.toml has no [three] table: the brand pack has no Three.js models")
    match args:
        case ["check"]:
            print(f"{models.catalog}: {len(models.models)} models")
            for model in models.models.values():
                controls = ", ".join(model.controls()) or "no controls"
                print(f"  {model.id} (revision {model.revision}, {model.source}): {controls}")
        case ["preview", name, *pairs]:
            model = models.models.get(name)
            if model is None:
                sys.exit(f"unknown model «{name}», the catalog has {', '.join(models.models)}")
            controls = three_controls(pairs)
            problems = three.control_problems(model, controls, "controls")
            if problems:
                sys.exit("\n".join(problems))
            folder = out / "three"
            png = hyperframes.three_preview(folder / name, name, controls)
            target = folder / f"{name}.png"
            shutil.copyfile(png, target)
            print(target)
        case _:
            sys.exit("three check, three preview <model> [control=value…]")


def three_controls(pairs: list[str]) -> dict:
    """The controls of `three preview`, `name=value` each: a JSON value (a number, true, false)
    or else a string; `face.pupil=80` nests."""
    found: dict = {}
    for pair in pairs:
        name, equals, raw = pair.partition("=")
        if not equals or not name:
            sys.exit(f"«{pair}»: a control is name=value, e.g. gaze=15")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            value = raw
        head, dot, tail = name.partition(".")
        if dot:
            found.setdefault(head, {})[tail] = value
        else:
            found[name] = value
    return found


def _variants(args: list[str], content: Path, out: Path) -> None:
    """`variants check|record|rank|pick`: the reader test of one post (reader_test.py)."""
    try:
        match args:
            case ["check", cf] | ["check", cf, "--json"]:
                state = reader_test.status(cf, content, out)
                if args[2:] == ["--json"]:
                    print(json.dumps(reader_test.check_json(state, cf, out), indent=2))
                else:
                    print(reader_test.check_report(state, cf))
            case ["record", cf, variant, profile, answer] | [
                "record",
                cf,
                variant,
                profile,
                answer,
                "--opinion",
            ]:
                text = sys.stdin.read() if answer == "-" else Path(answer).read_text()
                opinion = args[5:] == ["--opinion"]
                print(reader_test.record(cf, variant, profile, text, content, out, opinion=opinion))
            case ["rank", cf] | ["rank", cf, "--json"]:
                state, ranked, finalists = reader_test.rank(cf, content, out)
                if args[2:] == ["--json"]:
                    data = reader_test.rank_json(cf, out, state, ranked, finalists)
                    print(json.dumps(data, ensure_ascii=False, indent=2))
                else:
                    print(reader_test.rank_report(cf, out, state, ranked, finalists))
                if not finalists:
                    sys.exit(1)
            case ["pick", cf, variant, *flags]:
                options = _pick_options(flags)
                print(reader_test.pick(cf, variant, content, out, **options))
            case ["unpick", cf]:
                print(reader_test.unpick(cf, content, out))
            case _:
                sys.exit(
                    "variants check|rank <name> [--json], variants record <name> <id> <profile> "
                    "<answer.json|-> [--opinion], variants pick <name> <id> [--prune] [--below "
                    '"<reason>"] [--by <name>], variants unpick <name>'
                )
    except reader_test.ReaderTestError as error:
        sys.exit(str(error))


def _pick_options(flags: list[str]) -> dict:
    """The options of `variants pick`: --prune, --below "<reason>", --by <name>."""
    options: dict = {}
    rest = list(flags)
    while rest:
        flag = rest.pop(0)
        if flag == "--prune" and "prune" not in options:
            options["prune"] = True
        elif (
            flag in ("--below", "--by")
            and rest
            and not rest[0].startswith("--")
            and flag[2:] not in options
        ):
            options[flag[2:]] = rest.pop(0)
        else:
            sys.exit(
                f"variants pick: «{flag}» is not an option, they are --prune, "
                '--below "<reason>", --by <name>'
            )
    return options


def _deliver(cf: str, content: Path, out: Path, *, force: bool, as_json: bool) -> None:
    """`deliver`: the rules first (as `check`), then the delivery; stops with its problems."""
    checked(cf, content, out)

    def again(parts: tuple[str, ...]) -> None:
        media = tuple(part for part in parts if part != CAPTION)
        if media:
            prepare(cf, content, out, formats=media)
        render(cf, content, out, parts)

    try:
        with contextlib.redirect_stdout(sys.stderr):
            done = delivery.deliver(cf, content, out, render=again, force=force)
    except delivery.DeliveryError as error:
        sys.exit(f"{cf}: the delivery is not ready\n{error}")
    print(json.dumps(done.as_dict(), ensure_ascii=False, indent=2) if as_json else done.text())


# The options of `record`, each as --name=value or --name value.
RECORD_OPTIONS = ("url", "date", "account", "formats")


def _record(name: str, argv: list[str], content: Path, out: Path) -> None:
    """`record`: the local record of a post published by hand; one line, or JSON with --json.
    Wrong options or data stop with `<name>: <reason>` before anything moves."""
    given: dict[str, str] = {}
    as_json = False
    rest = list(argv)
    while rest:
        arg = rest.pop(0)
        key, has_value, value = arg.removeprefix("--").partition("=")
        if arg == "--json":
            as_json = True
        elif arg.startswith("--") and key in RECORD_OPTIONS and key not in given:
            if not has_value:
                if not rest:
                    sys.exit(f"{name}: --{key} needs a value")
                value = rest.pop(0)
            given[key] = value
        else:
            sys.exit(f"{name}: record does not know {arg}")
    if "url" not in given or "date" not in given:
        sys.exit(f"{name}: record needs --url=<permalink> and --date=YYYY-MM-DD")
    formats = given.get("formats")
    try:
        done = publication.record(
            name,
            given["url"],
            given["date"],
            account=given.get("account"),
            formats=None if formats is None else [f.strip() for f in formats.split(",")],
            content=content,
            out=out,
        )
    except publication.PublicationError as error:
        sys.exit(f"{name}: {error}")
    if as_json:
        found = {"post": name, "folder": str(done.folder.resolve()), "done": done.done}
        print(json.dumps(found | {"publication": done.publication}, ensure_ascii=False, indent=2))
    else:
        print(done.note(name))


def _handoff(cf: str | None, *, as_json: bool, content: Path, out: Path) -> None:
    """Prints the live Handoff contract for one post or approved posts as text or JSON."""
    try:
        if cf is None:
            found = handoff.approved(content, out)
            output = (
                json.dumps(found, ensure_ascii=False, indent=2)
                if as_json
                else handoff.approved_text(found)
            )
        else:
            item = handoff.inspect(cf, content, out)
            output = (
                json.dumps(item, ensure_ascii=False, indent=2) if as_json else handoff.text(item)
            )
    except handoff.HandoffError as error:
        sys.exit(str(error))
    print(output)
