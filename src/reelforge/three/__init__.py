"""The Three.js models of the brand pack: the `[three]` table of brand.toml and its catalog.

    [three]                                    # optional: the 3D models of the brand pack
    folder = "brand/three"                     # the models and the modules they share, copied
                                               # whole (but node_modules) into the render
    catalog = "catalog.json"                   # optional, relative to folder: the models
    library = "brand/three/node_modules/three/build/three.module.min.js"  # Three.js, one file
    stage = "studio/lights"                    # optional: a module of `imports` whose
                                               # illuminate(scene) lights the scene
    [three.imports]                            # optional: the bare names the modules import,
    "studio/lights" = "lights.mjs"             # each a file of folder

The catalog is a JSON list with one entry per model. The engine reads only these keys and keeps
the others for the brand's own tools:

    {"id": "robot",                  # lower case, digits and dashes; the slides name it
     "revision": 3,                  # bump it when the model changes how it looks
     "source": "robot.mjs",          # the module, relative to the catalog's folder
     "defaults": {"gaze": 0, "expression": "neutro", "face": {"pupil": 50}},
     "limits": {"gaze": [-30, 30], "face.pupil": [0, 100]},   # numbers: [min, max]
     "values": {"expression": ["neutro", "felice"]}}           # the values a control can take

The module exports `createModel(controls)`, which returns `{root, update(controls)}`: `root` a
THREE.Object3D, `update` takes a partial set of controls and changes the model to match them.
The model has no clock of its own: what it shows depends only on the controls it was given, so
any frame of a reel can be drawn on its own. A control is a key of `defaults` (one nesting level:
`face.pupil`), `limits` or `values`.

A slide places the models with the `scene3d` block (blocks/scene3d): the code of the models stays
in the brand pack, the post holds only data.
"""

import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from reelforge.config import ConfigError

ID = re.compile(r"^[a-z][a-z0-9-]*$")
# What staging leaves out of the folder of the models: installed packages and tool caches.
SKIPPED = ("node_modules", "__pycache__", ".*")
RUNTIME = Path(__file__).with_name("runtime.mjs")


class ThreeError(ConfigError):
    """The [three] table or the catalog of the brand pack does not hold."""


@dataclass(frozen=True)
class Model:
    id: str
    revision: int | str
    # The module, relative to the folder of the models.
    source: str
    defaults: Mapping[str, object]
    limits: Mapping[str, tuple[float, float]]
    values: Mapping[str, tuple]

    def controls(self) -> tuple[str, ...]:
        """Every control of the model, flattened (`face.pupil`), in a stable order."""
        known = dict.fromkeys(flat(dict(self.defaults)))
        known.update(dict.fromkeys(self.limits))
        known.update(dict.fromkeys(self.values))
        return tuple(known)


@dataclass(frozen=True)
class Three:
    folder: Path
    catalog: Path
    library: Path
    imports: Mapping[str, str]
    stage: str | None
    models: Mapping[str, Model]

    def files(self) -> list[Path]:
        """The files whose change must render the posts again: the library and every file of the
        folder that staging copies."""
        return [self.library, *staged_files(self.folder)]


def flat(controls: Mapping, prefix: str = "") -> dict[str, object]:
    """The controls with one nesting level flattened: {"face": {"pupil": 80}} → face.pupil."""
    found: dict[str, object] = {}
    for key, value in controls.items():
        if isinstance(value, dict) and not prefix:
            found.update(flat(value, f"{key}."))
        else:
            found[prefix + key] = value
    return found


def staged_files(folder: Path) -> list[Path]:
    """The files of the folder of the models that go into a render, in a stable order."""
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file()
        and not any(
            part in ("node_modules", "__pycache__") or part.startswith(".")
            for part in path.relative_to(folder).parts
        )
    )


def load(file: Path, data: object, root: Path) -> Three | None:
    """The [three] table of brand.toml `file`, with paths relative to the project root."""
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ThreeError(f"{file}: three is a table with folder and library")

    def path(key: str, base: Path, required: bool = True) -> Path | None:
        value = data.get(key)
        if value is None and not required:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ThreeError(f"{file}: three.{key} is missing, a path")
        found = base / value
        if not found.is_file() and key != "folder":
            raise ThreeError(f"{file}: three.{key}: {found} does not exist")
        return found

    extra = sorted(set(data) - {"folder", "catalog", "library", "imports", "stage"})
    if extra:
        raise ThreeError(
            f"{file}: three has no {', '.join(extra)}; "
            "its keys are folder, catalog, library, imports and stage"
        )
    folder = path("folder", root)
    if not folder.is_dir():
        raise ThreeError(f"{file}: three.folder: {folder} is not a folder")
    library = path("library", root)
    catalog = folder / (data.get("catalog") or "catalog.json")
    if not catalog.is_file():
        raise ThreeError(f"{file}: the catalog of the models {catalog} does not exist")
    imports = data.get("imports", {})
    if not isinstance(imports, dict) or not all(
        isinstance(value, str) for value in imports.values()
    ):
        raise ThreeError(f'{file}: three.imports maps names to files, e.g. "studio/x" = "x.mjs"')
    for name, value in imports.items():
        if name == "three" or name.startswith("reelforge/"):
            raise ThreeError(f"{file}: three.imports: «{name}» is a name of the engine")
        inside(file, folder, folder / value, f"three.imports «{name}»")
    stage = data.get("stage")
    if stage is not None and stage not in imports:
        raise ThreeError(f"{file}: three.stage «{stage}» is not a name of three.imports")
    return Three(
        folder=folder,
        catalog=catalog,
        library=library,
        imports=MappingProxyType(dict(imports)),
        stage=stage,
        models=MappingProxyType(models(catalog, folder)),
    )


def inside(file: Path, folder: Path, found: Path, what: str) -> None:
    """Stops unless `found` is a file inside the folder of the models, which staging copies."""
    if not found.is_file():
        raise ThreeError(f"{file}: {what}: {found} does not exist")
    if not found.resolve().is_relative_to(folder.resolve()):
        raise ThreeError(f"{file}: {what}: {found} is outside three.folder {folder}")


def models(catalog: Path, folder: Path) -> dict[str, Model]:
    """The models of the catalog, by id, each entry checked."""
    try:
        entries = json.loads(catalog.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ThreeError(f"{catalog}: not valid JSON ({error})") from error
    if not isinstance(entries, list):
        raise ThreeError(f"{catalog}: a list of models, one object each")
    found: dict[str, Model] = {}
    for n, entry in enumerate(entries, start=1):
        model = model_of(catalog, folder, n, entry)
        if model.id in found:
            raise ThreeError(f"{catalog}: model «{model.id}» twice")
        found[model.id] = model
    return found


def model_of(catalog: Path, folder: Path, n: int, entry: object) -> Model:
    where = f"{catalog}: model {n}"
    if not isinstance(entry, dict):
        raise ThreeError(f"{where}: an object with id, revision, source and defaults")
    model_id = entry.get("id")
    if not isinstance(model_id, str) or not ID.match(model_id):
        raise ThreeError(f"{where}: id is lower case letters, digits and dashes, e.g. robot")
    where = f"{catalog}: model «{model_id}»"
    revision = entry.get("revision")
    if isinstance(revision, bool) or not isinstance(revision, (int, str)) or revision == "":
        raise ThreeError(f"{where}: revision is missing, a number or a string")
    source = entry.get("source")
    if not isinstance(source, str) or not source.endswith((".mjs", ".js")):
        raise ThreeError(f"{where}: source is the model's module, a .mjs file")
    inside(catalog, folder, catalog.parent / source, f"model «{model_id}» source")
    defaults = entry.get("defaults")
    if not isinstance(defaults, dict):
        raise ThreeError(f"{where}: defaults is an object with the initial controls")
    limits = entry.get("limits", {})
    if not isinstance(limits, dict) or not all(
        isinstance(pair, list)
        and len(pair) == 2
        and all(is_number(bound) for bound in pair)
        and pair[0] < pair[1]
        for pair in limits.values()
    ):
        raise ThreeError(f"{where}: limits maps each number control to [min, max], min < max")
    values = entry.get("values", {})
    if not isinstance(values, dict) or not all(
        isinstance(choices, list) and choices for choices in values.values()
    ):
        raise ThreeError(f"{where}: values maps each control to the list of its values")
    model = Model(
        id=model_id,
        revision=revision,
        source=(catalog.parent / source).resolve().relative_to(folder.resolve()).as_posix(),
        defaults=MappingProxyType(defaults),
        limits=MappingProxyType({key: (pair[0], pair[1]) for key, pair in limits.items()}),
        values=MappingProxyType({key: tuple(choices) for key, choices in values.items()}),
    )
    wrong = control_problems(model, defaults, "defaults")
    if wrong:
        raise ThreeError(f"{where}: {'; '.join(wrong)}")
    return model


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def kind_of(value: object) -> str:
    if isinstance(value, bool):
        return "true or false"
    if is_number(value):
        return "a number"
    if isinstance(value, str):
        return "a string"
    return "a list or an object"


def control_problems(model: Model, controls: object, where: str) -> list[str]:
    """What is wrong with `controls` for `model`: an unknown control, a number outside its limits,
    a value outside its list, a value of another kind than its default. Each message names the
    control after `where` (`instance «hero», controls.gaze: …`)."""
    if not isinstance(controls, dict):
        return [f"{where}: an object of controls"]
    defaults = flat(dict(model.defaults))
    known = model.controls()
    found = []
    for name, value in flat(controls).items():
        field = f"{where}.{name}"
        if name not in known:
            found.append(
                f"{field}: «{model.id}» has no control {name}, they are {', '.join(known)}"
            )
            continue
        if name in model.values:
            if value not in model.values[name]:
                choices = ", ".join(str(choice) for choice in model.values[name])
                found.append(f"{field}: «{value}» is not one of {choices}")
            continue
        if name in model.limits:
            low, high = model.limits[name]
            if not is_number(value):
                found.append(f"{field}: {json.dumps(value)} is not a number")
            elif not low <= value <= high:
                found.append(f"{field}: {value:g} is outside {low:g}..{high:g}")
            continue
        if name in defaults and kind_of(value) != kind_of(defaults[name]):
            found.append(f"{field}: {json.dumps(value)} is not {kind_of(defaults[name])}")
    return found
