"""Optional project audio through the example init/fill interface; no tracked audio fixtures."""

import json
import math
import re
import shutil
import struct
import subprocess
import unittest
import wave

from .test_init import EXAMPLES, POST, Project


class OptionalAudioTest(Project):
    def setUp(self) -> None:
        super().setUp()
        done = self.init_example()
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.reelforge("facts", "explainer", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        shutil.copy(EXAMPLES / "posts" / POST / "copy.json", self.root / "content/drafts" / POST)
        self.project = self.root / "out" / POST / "reel"

    def test_unconfigured_audio_produces_no_audio_elements_or_placeholder_files(self) -> None:
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("<audio", (self.project / "index.html").read_text())
        self.assertFalse(list((self.root / "out").rglob("*.mp3")))
        self.assertFalse((self.project / "assets/sfx").exists())

    def supply_effects(self) -> None:
        folder = self.root / "brand/effects"
        folder.mkdir()
        # A generated, audible fixture, outside the repository; arbitrary project filenames.
        with wave.open(str(folder / "my-chime.wav"), "wb") as track:
            track.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            track.writeframes(
                b"".join(
                    struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * n / 48000)))
                    for n in range(48000)
                )
            )
        config = self.root / "brand/brand.toml"
        config.write_text(
            config.read_text().replace("[style]\n", '[style]\nsfx = "brand/effects"\n')
            + '\n[style.sfx_roles]\nsticker = "my-chime.wav"\ncut = "my-chime.wav"\n'
        )

    def test_explicit_arbitrary_project_effect_roles_keep_timing_and_volume(self) -> None:
        self.supply_effects()
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        source = (self.project / "index.html").read_text()
        audio = re.findall(r"<audio[^>]+>", source)
        self.assertEqual(len(audio), 4)  # Sticker and three cuts, no implicit music.
        self.assertTrue(all('src="assets/sfx/my-chime.wav"' in tag for tag in audio))
        sticker = next(tag for tag in audio if 'id="sfx-sticker"' in tag)
        cut = next(tag for tag in audio if 'id="whoosh-1"' in tag)
        self.assertIn('data-start="2.2"', sticker)
        self.assertIn('data-duration="0.72"', sticker)
        self.assertIn('data-volume="0.7"', sticker)
        self.assertIn('data-start="2.75"', cut)
        self.assertIn('data-duration="0.57"', cut)
        self.assertIn('data-volume="0.8"', cut)
        self.assertEqual(
            (self.project / "assets/sfx/my-chime.wav").read_bytes(),
            (self.root / "brand/effects/my-chime.wav").read_bytes(),
        )

    def test_legacy_effect_folder_warns_until_role_table_is_explicit(self) -> None:
        self.supply_effects()
        config = self.root / "brand/brand.toml"
        config.write_text(config.read_text().split("[style.sfx_roles]")[0])
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(
            "built-in effects are omitted until explicit [style.sfx_roles] entries", done.stderr
        )
        self.assertNotIn("<audio", (self.project / "index.html").read_text())
        config.write_text(config.read_text() + "\n[style.sfx_roles]\n")
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("built-in effects are omitted", done.stderr)

    def test_bad_explicit_mapping_stops_with_its_configuration_key(self) -> None:
        self.supply_effects()
        config = self.root / "brand/brand.toml"
        original = config.read_text()
        for value in ('"missing.wav"', '"../mark.svg"', "42", '""'):
            with self.subTest(value=value):
                config.write_text(
                    original.replace('sticker = "my-chime.wav"', f"sticker = {value}")
                )
                done = self.reelforge("fill", POST)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("style.sfx_roles.sticker", done.stderr)

    def test_effect_roles_must_be_a_table_not_a_silently_ignored_value(self) -> None:
        config = self.root / "brand/brand.toml"
        config.write_text(config.read_text().replace("[style]\n", "[style]\nsfx_roles = 42\n"))
        done = self.reelforge("fill", POST)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("style.sfx_roles", done.stderr)

    def test_removing_audio_configuration_removes_previously_staged_effects(self) -> None:
        config = self.root / "brand/brand.toml"
        original = config.read_text()
        self.supply_effects()
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        config.write_text(original)
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.project / "assets/sfx").exists())
        self.assertNotIn("<audio", (self.project / "index.html").read_text())

    def test_refill_preserves_user_replacements_and_unowned_collisions(self) -> None:
        self.supply_effects()
        effects = self.project / "assets/sfx"
        effects.mkdir(parents=True)
        clip = effects / "my-chime.wav"
        clip.write_bytes(b"project-owned")
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(clip.read_bytes(), b"project-owned")
        clip.unlink()
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        clip.write_bytes(b"user replacement")
        config = self.root / "brand/brand.toml"
        config.write_text(
            config.read_text().replace('sfx = "brand/effects"\n', "").split("[style.sfx_roles]")[0]
        )
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(clip.read_bytes(), b"user replacement")

    def test_refill_replaces_an_empty_staged_subdirectory_with_a_project_clip(self) -> None:
        self.supply_effects()
        source = self.root / "brand/effects"
        clip = source / "my-chime.wav"
        original = clip.read_bytes()
        nested = source / "transition.wav"
        nested.mkdir()
        clip.rename(nested / "old.wav")
        config = self.root / "brand/brand.toml"
        config.write_text(config.read_text().replace("my-chime.wav", "transition.wav/old.wav"))
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        effects = self.project / "assets/sfx"
        self.assertEqual((effects / "transition.wav/old.wav").read_bytes(), original)
        unowned = effects / "project-directory"
        unowned.mkdir()

        (nested / "old.wav").unlink()
        nested.rmdir()
        nested.write_bytes(original)
        config.write_text(config.read_text().replace("transition.wav/old.wav", "transition.wav"))
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((effects / "transition.wav").is_file())
        self.assertEqual((effects / "transition.wav").read_bytes(), original)
        self.assertIn('src="assets/sfx/transition.wav"', (self.project / "index.html").read_text())
        self.assertTrue(unowned.is_dir())

    def test_custom_block_explicit_sound_source_is_not_reinterpreted_as_a_role(self) -> None:
        self.supply_effects()
        config = self.root / "brand/brand.toml"
        config.write_text(
            config.read_text().split("[style.sfx_roles]")[0]
            + '\n[blocks]\nfolder = "brand/blocks"\n\n[models]\n'
            'folder = "brand/models"\nclosing = "chiusura"\n'
        )
        (self.root / "brand/models").mkdir()
        block = self.root / "brand/blocks/chiusura"
        shutil.copytree(EXAMPLES.parent / "tests/fixture/brand/blocks/chiusura", block)
        code = block / "__init__.py"
        code.write_text(
            code.read_text().replace(
                '"", 0.72, 0.7, at=0.4, role="sticker"',
                '"assets/sfx/role:literal.wav", 0.72, 0.7, at=0.4',
            )
        )
        effects = self.project / "assets/sfx"
        effects.mkdir(parents=True)
        clip = effects / "role:literal.wav"
        clip.write_bytes((self.root / "brand/effects/my-chime.wav").read_bytes())
        (effects / "linked.wav").symlink_to(clip)
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        audio = re.findall(r"<audio[^>]+>", (self.project / "index.html").read_text())
        self.assertEqual(len(audio), 1)
        self.assertIn('src="assets/sfx/role:literal.wav"', audio[0])
        self.assertIn('id="sfx-end"', audio[0])
        for configured in (True, False):
            if not configured:
                config.write_text(config.read_text().replace('sfx = "brand/effects"\n', ""))
            done = self.reelforge("fill", POST)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(
                clip.read_bytes(), (self.root / "brand/effects/my-chime.wav").read_bytes()
            )
            self.assertTrue((effects / "linked.wav").is_symlink())
            self.assertIn(
                'src="assets/sfx/role:literal.wav"', (self.project / "index.html").read_text()
            )

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
    def test_short_music_reports_baseline_diagnostic_without_placeholder(self) -> None:
        self.supply_effects()
        music = self.root / "brand/music"
        music.mkdir()
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                self.root / "brand/effects/my-chime.wav",
                music / "short.mp3",
            ],
            check=True,
        )
        config = self.root / "brand/brand.toml"
        config.write_text(
            config.read_text().replace("[style]\n", '[style]\nmusic = "brand/music"\n')
        )
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"{POST}: no track in {music}, the reel stays silent\n", done.stderr)
        self.assertFalse((self.project / "assets/music.mp3").exists())
        self.assertNotIn('id="bgm"', (self.project / "index.html").read_text())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
    def test_project_music_and_voiceover_mix_and_are_removed_when_no_longer_supplied(self) -> None:
        self.supply_effects()
        music = self.root / "brand/music"
        music.mkdir()
        track = music / "arbitrary-project-track.mp3"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                self.root / "brand/effects/my-chime.wav",
                "-t",
                "60",
                track,
            ],
            check=True,
        )
        config = self.root / "brand/brand.toml"
        original = config.read_text()
        config.write_text(original.replace("[style]\n", '[style]\nmusic = "brand/music"\n'))
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        source = (self.project / "index.html").read_text()
        bgm = next(tag for tag in re.findall(r"<audio[^>]+>", source) if 'id="bgm"' in tag)
        self.assertIn('data-volume="0.8"', bgm)
        self.assertIn('data-start="0"', bgm)
        self.assertIn('data-fade-in="0.2"', bgm)
        self.assertIn('data-fade-out="1.2"', bgm)
        duration = re.search(r'id="root"[^>]*data-duration="([^"]+)"', source)[1]
        self.assertIn(f'data-duration="{duration}"', bgm)
        self.assertEqual((self.project / "assets/music.mp3").read_bytes(), track.read_bytes())
        voices = self.root / "content/drafts" / POST / "voices"
        voices.mkdir()
        shutil.copy(self.root / "brand/effects/my-chime.wav", voices / "voice.wav")
        (voices / "timings.json").write_text(json.dumps([{"start": 0}]))
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        source = (self.project / "index.html").read_text()
        self.assertRegex(source, r'id="bgm"[^>]*data-volume="0.3"')
        self.assertRegex(source, r'id="voiceover"[^>]*data-duration="1"[^>]*data-volume="1"')
        config.write_text(original)
        (voices / "voice.wav").unlink()
        (voices / "timings.json").unlink()
        done = self.reelforge("fill", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.project / "assets/music.mp3").exists())
        self.assertFalse((self.project / "assets/voice.wav").exists())
        source = (self.project / "index.html").read_text()
        self.assertNotIn('id="bgm"', source)
        self.assertNotIn('id="voiceover"', source)
