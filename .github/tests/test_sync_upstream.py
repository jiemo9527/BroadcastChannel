"""Exercise fork synchronization against real, isolated Git repositories."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).parents[1] / "scripts" / "sync_upstream.py"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.upstream = self.root / "upstream"
        self.origin = self.root / "origin.git"
        self.work = self.root / "work"
        self.upstream.mkdir()
        git(self.upstream, "init", "-b", "main")
        self.identity(self.upstream)
        self.commit(self.upstream, "app.txt", "base\n")
        self.commit(self.upstream, ".github/workflows/sync.yml", "upstream-old\n")
        subprocess.check_call(["git", "clone", "--bare", str(self.upstream), str(self.origin)])
        subprocess.check_call(["git", "clone", str(self.origin), str(self.work)])
        self.identity(self.work)
        self.commit(self.work, ".github/workflows/sync.yml", "fork-owned\n")
        git(self.work, "push", "origin", "main")
        spec = importlib.util.spec_from_file_location("sync_upstream", SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def identity(self, repo):
        git(repo, "config", "user.name", "Fixture")
        git(repo, "config", "user.email", "fixture@example.invalid")

    def commit(self, repo, path, content):
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        git(repo, "add", "--all")
        git(repo, "commit", "-m", f"Update {path}")

    def prepare(self):
        return self.module.prepare_candidate(self.work, str(self.upstream), "main", "main", "sync/upstream")

    def test_no_upstream_changes_does_not_create_candidate(self):
        self.assertFalse(self.prepare()["changed"])
        self.assertEqual(git(self.work, "branch", "--show-current"), "main")

    def test_merge_preserves_fork_workflows_and_main(self):
        before = git(self.work, "rev-parse", "origin/main")
        self.commit(self.upstream, ".github/workflows/sync.yml", "upstream-new\n")
        self.commit(self.upstream, "app.txt", "updated\n")
        result = self.prepare()
        self.assertTrue(result["changed"])
        self.assertEqual((self.work / "app.txt").read_text(), "updated\n")
        self.assertEqual((self.work / ".github/workflows/sync.yml").read_text(), "fork-owned\n")
        self.assertEqual(git(self.work, "rev-parse", "origin/main"), before)
        self.assertEqual(git(self.work, "rev-parse", "main"), before)
        git(self.work, "merge-base", "--is-ancestor", result["upstream_sha"], "HEAD")

    def test_existing_candidate_is_reused_without_duplicate_commit(self):
        self.commit(self.upstream, "app.txt", "updated\n")
        first = self.prepare()
        git(self.work, "push", "origin", "HEAD:refs/heads/sync/upstream")
        second = self.prepare()
        self.assertEqual(first["head_sha"], second["head_sha"])
        self.assertFalse(second["push_needed"])

    def test_business_conflict_aborts_without_changing_main(self):
        self.commit(self.work, "app.txt", "fork-specific\n")
        git(self.work, "push", "origin", "main")
        before = git(self.work, "rev-parse", "origin/main")
        self.commit(self.upstream, "app.txt", "incompatible-upstream\n")
        with self.assertRaisesRegex(RuntimeError, "app.txt"):
            self.prepare()
        self.assertEqual(git(self.work, "rev-parse", "origin/main"), before)
        self.assertFalse((self.work / ".git/MERGE_HEAD").exists())


if __name__ == "__main__":
    unittest.main()
