"""Il riferimento dei progetti HyperFrames degli esempi (#402): un post d'esempio per modello, con
tutti i blocchi (la spiegazione del motore, reelforge/examples/, e la scheda del brand pack di
prova, tests/fixture/brand/esempi/), rigenerato nei suoi formati e confrontato con la copia
versionata in tests/riferimento/ (`folders.reference` del reelforge.toml della radice). Niente MP4,
niente rete, niente HyperFrames vero.

Prima del confronto si toglie solo quello che cambia senza significato (reelforge/reference.py):
i font del brand pack, che in un progetto vero possono stare fuori dal repo, entrano come
segnaposto con lo stesso nome; la musica del reel, che dipende dai brani scaricati a mano e da
ffmpeg, non entra (la durata è già in index.html); i file binari (immagini, suoni, font) si
confrontano per dimensione e SHA-256, in un solo elenco. Date, percorsi assoluti e ordini
variabili nei progetti non ce ne sono: meta.json ha una data fissa, copiata dal formato.
"""

import contextlib
import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import brand, cli, models, paths, reference, render
from reelforge.blocks import Block
from reelforge.config import project


class ReferenceTest(unittest.TestCase):
    def test_the_preview_projects_match_the_reference(self) -> None:
        differences = reference.differences()
        if differences:
            self.fail(
                "i progetti dell'anteprima non sono più quelli del riferimento\n\n"
                + "\n".join(differences)
                + "\nSe la differenza è voluta: uv run reelforge riferimento"
            )

    def test_a_changed_fixed_text_of_a_block_fails_with_its_file_and_lines(self) -> None:
        original = Block.part

        def changed(block: Block, format: str, suffix: str) -> str:
            """Il frammento della chiusura con una parola in più nel suo ultimo testo fisso."""
            source = original(block, format, suffix)
            if block.name != "chiusura" or suffix != "html":
                return source
            head, _, tail = source.rpartition("</span>")
            return f"{head} CAMBIATO</span>{tail}"

        # Contro un riferimento appena scritto, così conta solo il cambio qui sotto.
        with tempfile.TemporaryDirectory() as folder:
            target = reference.write(Path(folder) / "riferimento")
            with mock.patch.object(Block, "part", changed):
                differences = reference.differences(target)
        diff = "\n".join(differences)
        # La chiusura sta nei due formati della spiegazione (la scheda non ce l'ha).
        for format in ("carousel", "reel"):
            self.assertIn(f"--- riferimento/spiegazione/{format}/index.html", diff)
        self.assertRegex(diff, r"@@ -\d+(,\d+)? \+\d+(,\d+)? @@")
        self.assertRegex(diff, r"(?m)^-\s+<span [^>]*>[^<]*</span>$")
        self.assertRegex(diff, r"(?m)^\+\s+<span [^>]*>[^<]* CAMBIATO</span>$")
        self.assertEqual(len(differences), 2)

    def test_the_update_command_rewrites_the_reference_and_then_it_matches(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "riferimento"
            # Un file che i progetti non hanno più: l'aggiornamento lo toglie.
            (target / "vecchio").mkdir(parents=True)
            (target / "vecchio/index.html").write_text("<p>prima</p>\n")
            with (
                mock.patch.object(cli, "write_reference", lambda: reference.write(target)),
                contextlib.redirect_stdout(io.StringIO()) as shown,
            ):
                cli.main(["riferimento"])
            self.assertEqual(shown.getvalue(), f"{target}\n")
            self.assertFalse((target / "vecchio").exists())
            self.assertTrue((target / "scheda/reel/index.html").is_file())
            self.assertIn("assets/presenter/ciao.png", (target / reference.BINARIES).read_text())
            self.assertEqual(reference.differences(target), [])

    def test_without_a_reference_folder_the_command_says_it_is_missing(self) -> None:
        with (
            mock.patch.object(paths, "project", lambda: replace(project(), reference=None)),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["riferimento"])
        self.assertIn("folders.reference", str(stop.exception.code))


class ExamplesTest(unittest.TestCase):
    """L'esempio di ogni modello: quelli del brand pack dalla sua cartella, gli altri dal motore."""

    def test_each_model_takes_its_example_from_where_it_is(self) -> None:
        folders = {model.name: render.examples_of(model) for model in models.all_models()}
        self.assertEqual(
            folders, {"scheda": brand.current().examples, "spiegazione": paths.PREVIEW}
        )

    def test_without_examples_in_the_brand_pack_the_engine_ones_are_used(self) -> None:
        pack = replace(brand.current(), examples=None)
        with mock.patch.object(brand, "current", lambda: pack):
            self.assertEqual(render.examples_of(models.SPIEGAZIONE), paths.PREVIEW)


if __name__ == "__main__":
    unittest.main()
