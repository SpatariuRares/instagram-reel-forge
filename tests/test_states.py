"""Gli stati di un post (#408): `approve` e `mark-published` spostano la cartella e, se content/ è
un repo git, fanno commit e push. Il remoto è un repo nudo in una cartella temporanea: il push non
esce mai dalla macchina."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from auxio_social import states

from .examples import write_post

CF = "00000000001"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def content_repo(root: Path, state: str = "bozze") -> tuple[Path, Path]:
    """content/ in `root` come un clone con un remoto nudo (auxio-social-contenuti col suo
    GitHub), col post CF in `state` già committato e pushato; restituisce content/ e il remoto."""
    remote, content = root / "remote.git", root / "content"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(content)], check=True)
    for key, value in (
        ("user.name", "Prova"),
        ("user.email", "prova@example.com"),
        ("commit.gpgsign", "false"),
        ("core.hooksPath", "/dev/null"),
    ):
        git(content, "config", key, value)
    git(content, "remote", "add", "origin", str(remote))
    write_post(content, CF, state)
    git(content, "add", "--", ".")
    git(content, "commit", "-q", "-m", "bozza")
    git(content, "push", "-q", "origin", "HEAD:main")
    return content, remote


class GitRepoTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.content, self.remote = content_repo(Path(self.tmp.name))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_approve_moves_the_draft_then_commits_and_pushes_the_move(self) -> None:
        move = states.approve(CF, self.content)
        self.assertEqual(move.folder, self.content / "approvati" / CF)
        self.assertTrue(move.done)
        self.assertIsNone(move.unsaved)
        self.assertFalse((self.content / "bozze" / CF).exists())
        self.assertEqual(sorted(p.name for p in move.folder.iterdir()), ["copy.json", "facts.json"])
        self.assertEqual(git(self.content, "status", "--porcelain"), "")
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "main"), f"{CF}: approvato")
        self.assertEqual(
            git(self.remote, "ls-tree", "-r", "--name-only", "main"),
            f"approvati/{CF}/copy.json\napprovati/{CF}/facts.json",
        )

    def test_mark_published_moves_the_approved_post_then_commits_and_pushes(self) -> None:
        states.approve(CF, self.content)
        move = states.mark_published(CF, self.content)
        self.assertEqual(move.folder, self.content / "pubblicati" / CF)
        self.assertTrue(move.done)
        self.assertIsNone(move.unsaved)
        self.assertEqual(git(self.content, "status", "--porcelain"), "")
        self.assertEqual(
            git(self.remote, "log", "--format=%s", "main").splitlines(),
            [f"{CF}: pubblicato", f"{CF}: approvato", "bozza"],
        )
        self.assertEqual(
            git(self.remote, "ls-tree", "-r", "--name-only", "main"),
            f"pubblicati/{CF}/copy.json\npubblicati/{CF}/facts.json",
        )

    def test_a_draft_never_committed_is_approved_and_committed_whole(self) -> None:
        write_post(self.content, "nuova-spiegazione", "bozze")
        move = states.approve("nuova-spiegazione", self.content)
        self.assertIsNone(move.unsaved)
        self.assertEqual(
            git(self.remote, "ls-tree", "-r", "--name-only", "main", "approvati/"),
            "approvati/nuova-spiegazione/copy.json\napprovati/nuova-spiegazione/facts.json",
        )
        # La bozza dell'altro post resta com'era: nel commit c'è solo il post approvato.
        self.assertEqual(
            git(self.remote, "ls-tree", "-r", "--name-only", "main", "bozze/"),
            f"bozze/{CF}/copy.json\nbozze/{CF}/facts.json",
        )

    def test_a_repeated_command_does_nothing_and_does_not_fail(self) -> None:
        states.approve(CF, self.content)
        again = states.approve(CF, self.content)
        self.assertEqual(again, states.Move(self.content / "approvati" / CF, done=False))
        self.assertEqual(again.note(CF), f"{CF}: è già in approvati/, niente da fare")
        self.assertEqual(len(git(self.remote, "log", "--format=%s", "main").splitlines()), 2)
        states.mark_published(CF, self.content)
        head = git(self.remote, "rev-parse", "main")
        # Già pubblicato: rilanciare l'uno o l'altro comando non sposta e non committa.
        for command in (states.mark_published, states.approve):
            self.assertFalse(command(CF, self.content).done)
        self.assertEqual(git(self.remote, "rev-parse", "main"), head)
        self.assertTrue((self.content / "pubblicati" / CF).is_dir())

    def test_a_draft_marked_published_is_committed_and_pushed_from_the_drafts(self) -> None:
        move = states.mark_published(CF, self.content)
        self.assertEqual(move.folder, self.content / "pubblicati" / CF)
        self.assertIsNone(move.unsaved)
        self.assertEqual(git(self.content, "status", "--porcelain"), "")
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "main"), f"{CF}: pubblicato")
        self.assertEqual(
            git(self.remote, "ls-tree", "-r", "--name-only", "main"),
            f"pubblicati/{CF}/copy.json\npubblicati/{CF}/facts.json",
        )

    def test_a_refused_push_leaves_the_post_moved_and_says_why(self) -> None:
        git(self.content, "remote", "set-url", "origin", str(self.remote.parent / "nessuno.git"))
        move = states.approve(CF, self.content)
        self.assertTrue((self.content / "approvati" / CF).is_dir())
        self.assertTrue(move.unsaved.startswith("push: "))
        self.assertTrue(move.note(CF).startswith(f"{CF}: spostato in approvati/, ma non salvato"))


class NoGitTest(unittest.TestCase):
    """content/ senza repo git: i comandi spostano soltanto."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.content = Path(self.tmp.name)
        # Un git finto che fallisce se viene chiamato: senza repo non si committa.
        self.git = ("false",)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_without_git_the_post_only_moves(self) -> None:
        write_post(self.content, CF, "bozze")
        move = states.approve(CF, self.content, self.git)
        self.assertEqual(move, states.Move(self.content / "approvati" / CF, done=True))
        self.assertEqual(move.note(CF), f"{CF}: spostato in approvati/")
        move = states.mark_published(CF, self.content, self.git)
        self.assertEqual(move, states.Move(self.content / "pubblicati" / CF, done=True))
        self.assertEqual(sorted(p.name for p in move.folder.iterdir()), ["copy.json", "facts.json"])
        self.assertEqual(
            sorted(p.name for p in self.content.iterdir()), ["approvati", "bozze", "pubblicati"]
        )

    def test_a_draft_out_by_hand_is_marked_published_straight_from_the_drafts(self) -> None:
        write_post(self.content, CF, "bozze")
        move = states.mark_published(CF, self.content, self.git)
        self.assertEqual(move, states.Move(self.content / "pubblicati" / CF, done=True))
        self.assertFalse((self.content / "bozze" / CF).exists())
        self.assertFalse((self.content / "approvati").exists())

    def test_a_post_in_two_states_is_an_error_naming_both(self) -> None:
        write_post(self.content, CF, "bozze")
        write_post(self.content, CF, "approvati")
        for command in (states.approve, states.mark_published):
            with self.subTest(command=command.__name__):
                with self.assertRaises(states.StateError) as error:
                    command(CF, self.content, self.git)
                self.assertEqual(
                    str(error.exception),
                    f"{CF}: è in più stati ({self.content / 'bozze' / CF}, "
                    f"{self.content / 'approvati' / CF}): tienine una cartella sola",
                )
        self.assertTrue((self.content / "bozze" / CF).is_dir())
        self.assertTrue((self.content / "approvati" / CF).is_dir())

    def test_a_missing_post_or_one_without_state_is_an_error(self) -> None:
        write_post(self.content, "prova")
        for command in (states.approve, states.mark_published):
            for name in ("prova", CF):
                with self.assertRaisesRegex(
                    states.StateError, f"^{name}: non c'è in nessuno stato"
                ):
                    command(name, self.content, self.git)
        self.assertTrue((self.content / "prova").is_dir())


if __name__ == "__main__":
    unittest.main()
