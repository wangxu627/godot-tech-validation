import json
from pathlib import Path
import subprocess
import unittest


FILTER = Path(__file__).resolve().parents[1] / "tools" / "is_release_merge.jq"
SHA = "5" * 40
REPO = "owner/project"


def approved(pages):
    result = subprocess.run(
        ["jq", "-r", "--arg", "sha", SHA, "--arg", "repo", REPO, "-f", str(FILTER)],
        input=json.dumps(pages), capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)


class ReleaseMergeTests(unittest.TestCase):
    def setUp(self):
        self.pr = {
            "merge_commit_sha": SHA,
            "merged_at": "2026-12-03T08:32:45Z",
            "base": {"ref": "main", "repo": {"full_name": "Owner/Project"}},
        }

    def test_exact_merge_can_be_found_on_a_later_page(self):
        self.assertTrue(approved([[{**self.pr, "merged_at": None}], [self.pr]]))

    def test_direct_push_or_closed_unmerged_pr_does_not_release(self):
        self.assertFalse(approved([[]]))
        self.assertFalse(approved([[{**self.pr, "merged_at": None, "state": "closed"}]]))

    def test_related_but_not_final_merge_sha_does_not_release(self):
        self.assertFalse(approved([[{**self.pr, "merge_commit_sha": "1" * 40}]]))

    def test_other_repository_or_base_branch_does_not_release(self):
        self.assertFalse(approved([[{**self.pr, "base": {**self.pr["base"], "ref": "develop"}}]]))
        self.assertFalse(approved([[{**self.pr, "base": {"ref": "main", "repo": {"full_name": "fork/project"}}}]]))
