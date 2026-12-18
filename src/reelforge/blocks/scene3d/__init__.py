"""Scena 3D («scene3d»): the Three.js models of the brand pack ([three] of brand.toml, described in
reelforge/three) placed by id, under an optional title on one line. The slide holds only data:

    {"kind": "scene3d", "title": "Il robot", "at": 0.5,
     "instances": [
       {"id": "hero", "model": "robot", "position": [-200, 0, 0], "rotation": [0, 15, 0],
        "scale": 0.8, "controls": {"expression": "neutro", "face": {"pupil": 80}},
        "keyframes": [{"time": 0, "controls": {"gaze": -15}},
                      {"time": 1, "controls": {"gaze": 15}}]}]}

Each instance is a model of its own: the same model can appear more than once, and what one
shows never changes another. `position` is in pixels from the centre of the scene, y up;
`rotation` in degrees around x, y and z; `scale` multiplies the model. The controls are those of
the catalog, checked against its limits and values. `keyframes` (time in seconds from the start
of the scene, increasing) change controls over time: numbers move in a straight line between two
keyframes, other values switch at theirs.

In the reel the scene plays its keyframes and lasts `seconds` (from 1 to 20), or the last
keyframe plus one second, at least 4. In the carousel and in the standalone image the slide is a
still: the frame at `at` seconds (0 if absent). As the first slide it is the cover, like the
image block: the post tag small, with the brand, and in the carousel the swipe hint."""

import html
import json
import re

from reelforge import brand, three
from reelforge.language import text
from reelforge.texts import too_long, unknown_numbers

from .. import SLOT, Block, Check, Fill, slot_html, with_theme

WORDS = {"tag": 3, "title": 5}
TITLE_CHARS = 20
FIELDS = ("kind", "title", "tag", "theme", "instances", "at", "seconds")
INSTANCE_FIELDS = ("id", "model", "position", "rotation", "scale", "controls", "keyframes")
MAX_INSTANCES = 8
SECONDS = 4
MAX_SECONDS = 20
# Where the staged models are, from the page: hyperframes.staged_three puts them there.
STAGED = "assets/three"
SCENE = re.compile(r'data-scene="\{\}"')
COVER_ONLY = re.compile(r"[ \t]*<!-- cover -->.*?<!-- /cover -->\n?", re.DOTALL)


def scene_problems(slide: dict, check: Check) -> list[str]:
    """The rules of a 3D scene: models of the brand pack's catalog, each instance with its id,
    its place and controls within the catalog's limits, keyframes in time order; the title on one
    line with figures only from the research facts, and no other field. Every message names the
    slide, the instance and the field."""
    where = check.where
    pack = brand.current()
    if pack.three is None:
        return [
            f"{where}: «scene3d» places the Three.js models of the brand pack, and brand.toml "
            "has no [three] table"
        ]
    problems = too_long(slide, where, WORDS, check.names)
    if len(slide.get("title", "")) > TITLE_CHARS:
        problems.append(f"{where}: «title» over {TITLE_CHARS} characters, it does not fit a line")
    extra = [name for name in slide if name not in FIELDS]
    if extra:
        problems.append(f"{where}: «scene3d» has no {', '.join(extra)}")
    for name in ("at", "seconds"):
        if name in slide and not three.is_number(slide[name]):
            problems.append(f"{where}: {name} is a number of seconds")
    if three.is_number(slide.get("at")) and slide["at"] < 0:
        problems.append(f"{where}: at is a number of seconds from 0")
    if three.is_number(slide.get("seconds")) and not 1 <= slide["seconds"] <= MAX_SECONDS:
        problems.append(f"{where}: seconds goes from 1 to {MAX_SECONDS}")
    instances = slide.get("instances")
    if not isinstance(instances, list) or not instances:
        return [*problems, f"{where}: instances missing, the list of the models it shows"]
    if len(instances) > MAX_INSTANCES:
        problems.append(f"{where}: {len(instances)} instances, at most {MAX_INSTANCES}")
    seen: set[str] = set()
    for n, instance in enumerate(instances, start=1):
        problems += instance_problems(instance, n, where, seen, pack.three)
    unknown = unknown_numbers({"title": slide.get("title", "")}, check.research)
    if unknown:
        problems.append(f"{where}: {', '.join(unknown)} is not in the research facts")
    return problems


def instance_problems(
    instance: object, n: int, where: str, seen: set[str], models: three.Three
) -> list[str]:
    if not isinstance(instance, dict):
        return [f"{where}: instance {n} is an object with id and model"]
    name = instance.get("id")
    if not isinstance(name, str) or not three.ID.match(name):
        return [f"{where}: instance {n}, id: lower case letters, digits and dashes, e.g. hero"]
    at = f"{where}: instance «{name}»"
    if name in seen:
        return [f"{at}, id: twice in the scene"]
    seen.add(name)
    found = []
    extra = [key for key in instance if key not in INSTANCE_FIELDS]
    if extra:
        found.append(f"{at}: no {', '.join(extra)}, an instance has {', '.join(INSTANCE_FIELDS)}")
    for key in ("position", "rotation"):
        value = instance.get(key, [0, 0, 0])
        if not (isinstance(value, list) and len(value) == 3 and all(map(three.is_number, value))):
            found.append(f"{at}, {key}: three numbers, x, y and z")
    scale = instance.get("scale", 1)
    if not three.is_number(scale) or scale <= 0:
        found.append(f"{at}, scale: a number above 0")
    model = models.models.get(instance.get("model"))
    if model is None:
        known = ", ".join(models.models) or "none"
        return [
            *found,
            f"{at}, model: unknown «{instance.get('model')}», the catalog has {known}",
        ]
    found += three.control_problems(model, instance.get("controls", {}), f"{at}, controls")
    keyframes = instance.get("keyframes", [])
    if not isinstance(keyframes, list):
        return [*found, f"{at}, keyframes: a list of {{time, controls}}"]
    before = -1.0
    for k, keyframe in enumerate(keyframes):
        field = f"{at}, keyframes[{k}]"
        if not isinstance(keyframe, dict) or set(keyframe) != {"time", "controls"}:
            found.append(f"{field}: an object with time and controls")
            continue
        time = keyframe["time"]
        if not three.is_number(time) or time < 0:
            found.append(f"{field}.time: a number of seconds from 0")
        elif time <= before:
            found.append(f"{field}.time: {time:g} comes after {before:g}, keyframes go in order")
        else:
            before = time
        found += three.control_problems(model, keyframe["controls"], f"{field}.controls")
    return found


def seconds(slide: dict, post: object) -> float:
    """How long the scene lasts in the reel: `seconds`, or its last keyframe plus one second, at
    least SECONDS."""
    if three.is_number(slide.get("seconds")):
        return slide["seconds"]
    last = max(
        (
            keyframe.get("time", 0)
            for instance in slide.get("instances", [])
            for keyframe in instance.get("keyframes", [])
        ),
        default=0,
    )
    return max(SECONDS, last + 1)


def scene_data(slide: dict, format: str) -> dict:
    """What the runtime draws: each instance with its module and the model's defaults, the
    frame of a still (`at`), and the module that lights the scene."""
    pack = brand.current().three
    instances = []
    for instance in slide["instances"]:
        model = pack.models[instance["model"]]
        instances.append(
            {
                "id": instance["id"],
                "model": model.id,
                "revision": model.revision,
                "module": f"./{STAGED}/brand/{model.source}",
                "defaults": dict(model.defaults),
                "position": instance.get("position", [0, 0, 0]),
                "rotation": instance.get("rotation", [0, 0, 0]),
                "scale": instance.get("scale", 1),
                "controls": instance.get("controls", {}),
                "keyframes": instance.get("keyframes", []),
            }
        )
    return {
        "still": format != "reel",
        "at": slide.get("at", 0),
        "stage": pack.stage,
        "instances": instances,
    }


def fill(source: str, slide: dict, fill: Fill) -> str:
    """The scene in the fragment (data-scene, read by the runtime), with the title, the tag and
    the background; the swipe hint only on the cover."""
    cover = slide.get("cover", False)
    tag = slide.get("tag") or (fill.post.get("tag_hook", text("tag_hook")) if cover else "")
    shown = dict(slide, tag=tag, title=slide.get("title", ""))
    source = SLOT.sub(lambda slot: slot_html(slot[1], shown, slot[2]), source)
    data = html.escape(json.dumps(scene_data(slide, fill.format), ensure_ascii=False), quote=True)
    source = SCENE.sub(lambda _: f'data-scene="{data}"', with_theme(source, slide), count=1)
    if cover:
        return source.replace("<!-- cover -->", "").replace("<!-- /cover -->", "")
    return COVER_ONLY.sub("", source)


BLOCK = Block(
    name="scene3d",
    opens=True,
    check=scene_problems,
    fill=fill,
    seconds=seconds,
)
