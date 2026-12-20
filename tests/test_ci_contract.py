"""Contrato do YAML e provas locais do passo real do perfil public-data."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


def workflow():
    source = Path(".github/workflows/ci-pr.yml").read_text()
    return yaml.load(source, Loader=yaml.BaseLoader)


def step(step_id):
    return next(s for s in workflow()["jobs"]["resultado"]["steps"] if s["id"] == step_id)


class Contract(unittest.TestCase):
    def test_workflow_exposes_one_unconditional_gate_and_only_read_access(self):
        data = workflow()
        self.assertEqual(data["on"], {
            "workflow_call": {"inputs": {"profile": {"required": "true", "type": "string"}}}
        })
        self.assertEqual(data["permissions"], {"contents": "read"})
        self.assertEqual(set(data["jobs"]), {"resultado"})
        job = data["jobs"]["resultado"]
        self.assertEqual(job["name"], "resultado")
        self.assertNotIn("if", job)
        self.assertNotIn("continue-on-error", job)
        for s in job["steps"]:
            self.assertNotIn("continue-on-error", s)
            if "uses" in s:
                self.assertRegex(s["uses"], r"@[0-9a-f]{40}$")
        self.assertEqual(step("checkout")["with"]["persist-credentials"], "false")
        self.assertIn("github.event.pull_request.head.sha", step("checkout")["with"]["ref"])

    def test_profile_validation_executes_and_rejects_unknown_or_empty_values(self):
        for profile, expected in (("public-data", 0), ("sia", 0), ("", 2), ("unknown", 2)):
            with self.subTest(profile=profile):
                result = subprocess.run(
                    ["bash", "-e", "-c", step("profile")["run"]],
                    env={**os.environ, "CI_PROFILE": profile, "CI_EVENT": "pull_request"}, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, expected, result.stderr)

    def test_public_data_real_step_propagates_success_failure_and_missing_script(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            file = root / "scripts/check-dev.sh"
            file.parent.mkdir()
            for content, expected in ((None, 1), ("exit 0\n", 0), ("exit 9\n", 9)):
                with self.subTest(content=content):
                    if content is not None:
                        file.write_text(content)
                    result = subprocess.run(
                        ["bash", "-e", "-c", step("public-data")["run"]],
                        cwd=root, capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)

    def test_sia_preserves_repository_hooks_and_frozen_environment(self):
        hook = step("sia")
        self.assertEqual(hook["env"]["UV_FROZEN"], "1")
        self.assertIn("uv sync --frozen --group dev", hook["run"])
        self.assertRegex(hook["run"], r"uvx .*pre-commit@[\d.]+ run --all-files --show-diff-on-failure")


if __name__ == "__main__":
    unittest.main()
