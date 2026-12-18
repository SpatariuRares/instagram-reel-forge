"""The Three.js models of the brand pack ([three] of brand.toml, reelforge/three) and the scene3d
block that places them: the catalog is read and checked, a slide's instances are checked against
it before the render (slide, instance and field in every message), and the fill stages the models
and the runtime only for a post with a 3D scene, so a 2D post is written as before."""

import contextlib
import html
import io
import json
import re
from unittest import mock

from reelforge import brand, renderer
from reelforge.blocks.scene3d import seconds
from reelforge.hyperframes import HyperFrames

from .examples import run_cli
from .test_delivery import JpegRenderer
from .test_handoff import HandoffProjectTest

THREE = """
[three]
folder = "brand/three"
library = "brand/three/lib/three.module.min.js"
stage = "studio/lights"

[three.imports]
"studio/lights" = "lights.mjs"
"""
ROBOT = {
    "id": "robot",
    "revision": 3,
    "label": "Robot",
    "source": "robot.mjs",
    "defaults": {"expression": "neutro", "gaze": 0, "antenna": True, "face": {"pupil": 50}},
    "limits": {"gaze": [-30, 30], "face.pupil": [0, 100]},
    "values": {"expression": ["neutro", "felice", "sorpreso"]},
}
STAMP = {"id": "stamp", "revision": 1, "source": "stamp.mjs", "defaults": {"inked": False}}
SCENE = {
    "kind": "scene3d",
    "title": "Il robot",
    "at": 0.5,
    "instances": [
        {
            "id": "hero",
            "model": "robot",
            "position": [-200, 0, 0],
            "controls": {"expression": "neutro", "face": {"pupil": 80}},
            "keyframes": [
                {"time": 0, "controls": {"gaze": -15}},
                {"time": 1, "controls": {"gaze": 15}},
            ],
        },
        {"id": "sidekick", "model": "robot", "scale": 0.8, "controls": {"expression": "felice"}},
        {"id": "seal", "model": "stamp", "rotation": [0, 30, 0]},
    ],
}


class ThreeTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("carousel", "reel"))
        self.models = self.brand_dir / "three"
        (self.models / "lib").mkdir(parents=True)
        (self.models / "lib/three.module.min.js").write_text("export const REVISION = '170'\n")
        (self.models / "node_modules/three").mkdir(parents=True)
        (self.models / "node_modules/three/package.json").write_text("{}")
        for name in ("robot.mjs", "stamp.mjs", "lights.mjs"):
            (self.models / name).write_text(f"// {name}\n")
        self.catalog([ROBOT, STAMP])
        self.declare(THREE)

    def catalog(self, entries: list[dict]) -> None:
        (self.models / "catalog.json").write_text(json.dumps(entries))
        brand.current.cache_clear()

    def declare(self, toml: str) -> None:
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text() + toml)
        brand.current.cache_clear()

    def post(self, scene: dict | None = None, **overrides: object) -> None:
        """The explainer `skydive` with the 3D scene `scene` as its third slide."""
        folder = self.write_explainer("skydive", slide_count=5, **overrides)
        copy = json.loads((folder / "copy.json").read_text())
        if scene is not None:
            copy["slides"][2] = scene
        (folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))

    def fill(self) -> None:
        with mock.patch.dict(renderer.ADAPTERS, {"hyperframes": HyperFrames}):
            printed, code = run_cli("fill", "skydive")
        self.assertEqual(code, 0, printed)

    def page(self, format: str) -> str:
        return (self.root / "out/skydive" / format / "index.html").read_text()


class CatalogTest(ThreeTest):
    def test_the_catalog_is_read_with_the_controls_of_each_model(self) -> None:
        models = brand.current().three.models
        self.assertEqual(list(models), ["robot", "stamp"])
        self.assertEqual(
            models["robot"].controls(), ("expression", "gaze", "antenna", "face.pupil")
        )
        self.assertEqual(models["robot"].limits["gaze"], (-30, 30))
        self.assertEqual(models["robot"].source, "robot.mjs")

    def test_a_broken_catalog_stops_every_command_with_the_model_and_the_field(self) -> None:
        for entry, message in (
            (dict(ROBOT, source="missing.mjs"), "model «robot» source: "),
            (dict(ROBOT, limits={"gaze": [30, -30]}), "model «robot»: limits maps each number"),
            (dict(ROBOT, defaults={"gaze": 99}), "model «robot»: defaults.gaze: 99 is outside"),
            (dict(ROBOT, id="Robot"), "model 1: id is lower case letters"),
            (dict(ROBOT, revision=None), "model «robot»: revision is missing"),
        ):
            with self.subTest(message=message):
                self.catalog([entry])
                printed, code = run_cli("check", "skydive")
                self.assertIn(message, str(code))
        self.catalog([ROBOT, ROBOT])
        self.assertIn("model «robot» twice", str(run_cli("check", "skydive")[1]))

    def test_a_shared_module_outside_the_folder_or_an_unknown_stage_stops(self) -> None:
        file = self.brand_dir / "brand.toml"
        toml = file.read_text()
        outside = toml.replace('"studio/lights" = "lights.mjs"', '"studio/lights" = "../x.mjs"')
        file.write_text(outside)
        (self.brand_dir / "x.mjs").write_text("")
        brand.current.cache_clear()
        self.assertIn("is outside three.folder", str(run_cli("check", "skydive")[1]))
        file.write_text(toml.replace('stage = "studio/lights"', 'stage = "studio/none"'))
        brand.current.cache_clear()
        self.assertIn(
            "three.stage «studio/none» is not a name of three.imports",
            str(run_cli("check", "skydive")[1]),
        )


class SceneCheckTest(ThreeTest):
    def test_a_scene_with_the_models_of_the_catalog_passes(self) -> None:
        self.post(SCENE)
        self.assertEqual(run_cli("check", "skydive"), ("skydive: the rules hold\n", 0))

    def test_an_unknown_model_or_a_value_out_of_range_names_slide_instance_and_field(self) -> None:
        hero, sidekick, seal = (dict(instance) for instance in SCENE["instances"])
        hero["keyframes"] = [
            {"time": 0, "controls": {"gaze": -15}},
            {"time": 1, "controls": {"gaze": 40}},
        ]
        sidekick["controls"] = {"expression": "triste", "face": {"pupil": 120}, "ears": 1}
        seal["model"] = "box"
        self.post(dict(SCENE, instances=[hero, sidekick, seal]))
        printed, code = run_cli("check", "skydive")
        for expected in (
            "slide 3 (Il robot): instance «hero», keyframes[1].controls.gaze: 40 is outside "
            "-30..30",
            "slide 3 (Il robot): instance «sidekick», controls.expression: «triste» is not one of "
            "neutro, felice, sorpreso",
            "slide 3 (Il robot): instance «sidekick», controls.face.pupil: 120 is outside 0..100",
            "slide 3 (Il robot): instance «sidekick», controls.ears: «robot» has no control ears",
            "slide 3 (Il robot): instance «seal», model: unknown «box», the catalog has robot, "
            "stamp",
        ):
            self.assertIn(expected, str(code))
        printed, code = run_cli("render", "skydive")
        self.assertIn("instance «seal», model: unknown «box»", str(code))
        self.assertFalse((self.root / "out/skydive/carousel").exists())

    def test_instances_keyframes_and_times_are_checked(self) -> None:
        hero = dict(
            SCENE["instances"][0],
            keyframes=[{"time": 1, "controls": {}}, {"time": 0.5, "controls": {}}],
            position=[0, 0],
            scale=0,
        )
        twin = dict(SCENE["instances"][1], id="hero")
        self.post(dict(SCENE, instances=[hero, twin], at=-1, seconds=40, sound="x"))
        code = str(run_cli("check", "skydive")[1])
        for expected in (
            "instance «hero», keyframes[1].time: 0.5 comes after 1, keyframes go in order",
            "instance «hero», position: three numbers, x, y and z",
            "instance «hero», scale: a number above 0",
            "instance «hero», id: twice in the scene",
            "slide 3 (Il robot): at is a number of seconds from 0",
            "slide 3 (Il robot): seconds goes from 1 to 20",
            "slide 3 (Il robot): «scene3d» has no sound",
        ):
            self.assertIn(expected, code)

    def test_without_the_three_table_the_block_says_what_is_missing(self) -> None:
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text().replace(THREE, ""))
        brand.current.cache_clear()
        self.post(SCENE)
        self.assertIn(
            "slide 3 (Il robot): «scene3d» places the Three.js models of the brand pack, and "
            "brand.toml has no [three] table",
            str(run_cli("check", "skydive")[1]),
        )

    def test_the_scene_lasts_its_seconds_or_its_last_keyframe_plus_one(self) -> None:
        self.assertEqual(seconds(SCENE, {}), 4)
        late = {"instances": [{"keyframes": [{"time": 6, "controls": {}}]}]}
        self.assertEqual(seconds(late, {}), 7)
        self.assertEqual(seconds(dict(late, seconds=2.5), {}), 2.5)


class SceneFillTest(ThreeTest):
    def test_the_fill_stages_the_models_and_writes_the_scene_of_each_format(self) -> None:
        self.post(SCENE)
        self.fill()
        for format, still in (("carousel", True), ("reel", False)):
            with self.subTest(format=format):
                page = self.page(format)
                self.assertIn('"three": "./assets/three/three.module.js"', page)
                self.assertIn('"studio/lights": "./assets/three/brand/lights.mjs"', page)
                self.assertIn('<script type="module" src="./assets/three/runtime.mjs">', page)
                self.assertIn("window.__hf.buildReady.reelforgeThree", page)
                found = re.findall(r'<canvas[^>]*data-scene="([^"]*)"', page)
                self.assertEqual(len(found), 1)
                scene = json.loads(html.unescape(found[0]))
                self.assertEqual(scene["still"], still)
                self.assertEqual(scene["at"], 0.5)
                self.assertEqual(scene["stage"], "studio/lights")
                self.assertEqual(
                    [(i["id"], i["model"], i["module"]) for i in scene["instances"]],
                    [
                        ("hero", "robot", "./assets/three/brand/robot.mjs"),
                        ("sidekick", "robot", "./assets/three/brand/robot.mjs"),
                        ("seal", "stamp", "./assets/three/brand/stamp.mjs"),
                    ],
                )
                self.assertEqual(scene["instances"][0]["defaults"], ROBOT["defaults"])
                staged = self.root / "out/skydive" / format / "assets/three"
                self.assertEqual(
                    sorted(p.relative_to(staged).as_posix() for p in staged.rglob("*.*js")),
                    [
                        "brand/lib/three.module.min.js",
                        "brand/lights.mjs",
                        "brand/robot.mjs",
                        "brand/stamp.mjs",
                        "runtime.mjs",
                        "three.module.js",
                    ],
                )
                self.assertFalse((staged / "brand/node_modules").exists())

    def test_a_2d_post_is_written_as_without_the_three_table(self) -> None:
        self.post()
        self.fill()
        with_three = {format: self.page(format) for format in ("carousel", "reel")}
        self.assertNotIn("importmap", with_three["carousel"])
        self.assertFalse((self.root / "out/skydive/carousel/assets/three").exists())
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text().replace(THREE, ""))
        brand.current.cache_clear()
        self.fill()
        for format, page in with_three.items():
            self.assertEqual(self.page(format), page, format)

    def test_a_later_2d_fill_removes_the_staged_models(self) -> None:
        self.post(SCENE)
        self.fill()
        self.post()
        self.fill()
        self.assertFalse((self.root / "out/skydive/reel/assets/three").exists())
        self.assertNotIn("importmap", self.page("reel"))


class ThreeDeliveryTest(ThreeTest):
    """A change of a model, a shared module, a texture or the library renders the post again,
    even with the models outside the brand folder; installed packages change nothing."""

    def setUp(self) -> None:
        super().setUp()
        moved = self.root / "models3d"
        self.models.rename(moved)
        self.models = moved
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text().replace('"brand/three', '"models3d'))
        brand.current.cache_clear()
        patch = mock.patch.dict(renderer.ADAPTERS, {"hyperframes": JpegRenderer})
        patch.start()
        self.addCleanup(patch.stop)
        JpegRenderer.captures = []
        JpegRenderer.size = (1080, 1350)
        self.post(SCENE)

    def deliver(self) -> dict:
        with contextlib.redirect_stderr(io.StringIO()):
            raw, code = run_cli("deliver", "skydive", "--json")
        self.assertEqual(code, 0, code)
        return json.loads(raw)

    def test_a_changed_model_or_texture_or_library_renders_again(self) -> None:
        self.deliver()
        self.assertTrue(self.deliver()["reused"])
        (self.models / "node_modules/three/package.json").write_text('{"changed": true}')
        self.assertTrue(self.deliver()["reused"])
        for changed in ("robot.mjs", "lights.mjs", "textures/clay.png", "lib/three.module.min.js"):
            with self.subTest(changed=changed):
                file = self.models / changed
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(f"// {changed} changed\n")
                self.assertIn("carousel", self.deliver()["rendered"])


class ThreeCommandTest(ThreeTest):
    def test_three_check_lists_each_model_with_its_revision_and_controls(self) -> None:
        printed, code = run_cli("three", "check")
        self.assertEqual(code, 0, printed)
        self.assertIn(
            "  robot (revision 3, robot.mjs): expression, gaze, antenna, face.pupil\n", printed
        )
        self.assertIn("  stamp (revision 1, stamp.mjs): inked\n", printed)

    def test_three_preview_checks_the_controls_before_the_render(self) -> None:
        with mock.patch("reelforge.hyperframes.three_preview") as preview:
            printed, code = run_cli("three", "preview", "robot", "gaze=45", "face.pupil=x")
            self.assertIn("controls.gaze: 45 is outside -30..30", str(code))
            self.assertIn('controls.face.pupil: "x" is not a number', str(code))
            self.assertIn("unknown model «box»", str(run_cli("three", "preview", "box")[1]))
            preview.assert_not_called()

    def test_three_preview_writes_the_png_of_the_model(self) -> None:
        def preview(folder, name, controls):
            folder.mkdir(parents=True)
            (folder / "frame-00.png").write_bytes(repr(controls).encode())
            return folder / "frame-00.png"

        with mock.patch("reelforge.hyperframes.three_preview", preview):
            printed, code = run_cli(
                "three", "preview", "robot", "expression=felice", "gaze=15", "face.pupil=80"
            )
        target = self.root / "out/three/robot.png"
        self.assertEqual((printed, code), (f"{target}\n", 0))
        self.assertEqual(
            target.read_text(), repr({"expression": "felice", "gaze": 15, "face": {"pupil": 80}})
        )

    def test_without_the_three_table_the_commands_say_so(self) -> None:
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text().replace(THREE, ""))
        brand.current.cache_clear()
        self.assertIn("brand.toml has no [three] table", str(run_cli("three", "check")[1]))
