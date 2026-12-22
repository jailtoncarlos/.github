import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy

SCRIPT = Path(__file__).resolve().parents[1] / "governance/validate_project.py"
R = "owner/repo"
ID = "PVT_x"
POLICY = {
    "schema_version": 1, "project_id": ID,
    "scope": {"repositories": [R]},
    "phase_field": "status-id",
    "phases": {"todo": "intake", "queue": "ready", "execution": "in_progress", "done": "accepted"},
    "kinds": {"native": {"Feature": "feature", "Task": "task", "Bug": "bug"},
              "plan_anchors": [R + "#1"], "plan_labels": ["plan:anchor"]},
    "role": {"field": "role-id", "catalog": {R: "source-option"}},
    "required_fields": {"by_kind": {"feature": ["goal-id"]}, "by_phase": {"ready": ["risk-id"]}},
    "execution": {"version_field": "version-id", "backlog_labels": ["backlog:approved"],
                  "backlog_options": []},
}


class ProjectAudit(unittest.TestCase):
    def issue(self, **overrides):
        row = {"id": "I_21", "repo": R, "number": 21, "native_type": "Task", "labels": [],
               "state": "OPEN", "member": True, "parent": R + "#1", "assignees": [],
               "acceptance_evidenced": None, "parent_required": False, "planned_parent": None,
               "fields": {"status-id": "todo", "role-id": "source-option",
                          "version-id": None, "goal-id": None, "risk-id": None}}
        row.update(overrides)
        return row

    def scan(self, rows, *, policy=None, **overrides):
        self.assertTrue(SCRIPT.is_file(), "validador canônico ainda não existe")
        snapshot = {"schema_version": 1, "project_id": ID, "authorized": True,
                    "complete": True, "issues": rows}
        snapshot.update(overrides)
        with tempfile.TemporaryDirectory() as home:
            a, b = Path(home) / "policy.json", Path(home) / "snapshot.json"
            a.write_text(json.dumps(POLICY if policy is None else policy), encoding="utf-8")
            b.write_text(json.dumps(snapshot), encoding="utf-8")
            cmd = [sys.executable, str(SCRIPT), "--policy", str(a), "--snapshot", str(b)]
            process = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(process.stderr, "", process.stderr)
        return process.returncode, json.loads(process.stdout)

    def report_one(self, item, code, status, **kwargs):
        result, data = self.scan([item], **kwargs)
        self.assertEqual(result, code)
        self.assertEqual(data["issues"][0]["status"], status, data)
        return data["issues"][0]

    def test_workflow_triggers_on_changes_to_the_validator(self):
        workflow = SCRIPT.parents[1] / ".github/workflows/test-project-policy.yml"
        self.assertIn(f"- '{SCRIPT.relative_to(SCRIPT.parents[1]).as_posix()}'",
                      workflow.read_text(encoding="utf-8"))

    def test_help_describes_inputs_in_portuguese(self):
        process = subprocess.run([sys.executable, str(SCRIPT), "--help"],
                                 capture_output=True, text=True, check=True)
        self.assertIn("Uso:", process.stdout)
        self.assertIn("Opções:", process.stdout)
        self.assertIn("Mostra esta ajuda e sai.", process.stdout)
        self.assertIn("Arquivo JSON da política", process.stdout)
        self.assertIn("Arquivo JSON com a leitura sanitizada", process.stdout)

    def test_a_in_scope_excluded_from_exact_project_never_falls_into_field_rules(self):
        issue = self.issue(member=False, fields={})
        row = self.report_one(issue, 1, "OUTSIDE_PROJECT")
        self.assertEqual([x["code"] for x in row["findings"]], ["NOT_A_PROJECT_MEMBER"])

    def test_b_execution_requires_version_and_assignee_only_at_that_phase(self):
        issue = self.issue()
        issue["fields"]["status-id"] = "execution"
        row = self.report_one(issue, 1, "MISSING_FIELDS")
        self.assertEqual({x["code"] for x in row["findings"]}, {"ASSIGNEE_MISSING", "VERSION_OR_BACKLOG_MISSING"})

    def test_c_no_auth_or_missing_pages_never_infers_absence(self):
        issue = self.issue(member=False, fields={})
        for options in ({"authorized": False}, {"complete": False}, {"project_id": "PVT_other"}):
            with self.subTest(options=options):
                row = self.report_one(issue, 2, "UNVERIFIED", **options)
                self.assertNotIn("NOT_A_PROJECT_MEMBER", [x["code"] for x in row["findings"]])

    def test_good_intake_native_subissue_and_outside_scope(self):
        self.report_one(self.issue(), 0, "COMPLIANT")
        self.report_one(self.issue(repo="outside/other", member=False, fields={}), 0, "OUT_OF_SCOPE")

    def test_good_execution_and_version_backlog_policy(self):
        issue = self.issue(assignees=["a"])
        issue["fields"].update({"status-id": "execution", "version-id": "v1"})
        self.report_one(issue, 0, "COMPLIANT")
        issue["fields"]["version-id"] = None
        issue["labels"] = ["backlog"]
        self.report_one(issue, 1, "MISSING_FIELDS")
        issue["labels"] = ["backlog:approved"]
        self.report_one(issue, 0, "COMPLIANT")

    def test_plan_exception_strict_allowlist_not_forged_by_label(self):
        self.report_one(self.issue(number=1, native_type=None), 0, "COMPLIANT")
        row = self.report_one(self.issue(native_type=None, labels=["plan:anchor"]), 1, "MISSING_FIELDS")
        self.assertIn("NATIVE_TYPE_MISSING_OR_UNRECOGNIZED", [x["code"] for x in row["findings"]])
        self.report_one(self.issue(native_type="Feature"), 1, "MISSING_FIELDS")

    def test_every_task_requires_native_parent_without_needing_a_declaration(self):
        row = self.report_one(self.issue(parent_required=False, parent=None), 1, "MISSING_FIELDS")
        self.assertIn("PARENT_MISSING_OR_MISMATCHED", [f["code"] for f in row["findings"]])
        self.report_one(self.issue(parent_required=False, parent=R + "#10"), 0, "COMPLIANT")
        self.report_one(self.issue(native_type="Bug", parent=None), 0, "COMPLIANT")
        task = self.issue(parent_required=False)
        del task["parent"]
        row = self.report_one(task, 2, "UNVERIFIED")
        self.assertEqual([f["code"] for f in row["findings"]], ["PARENT_UNVERIFIED"])

    def test_plan_allowlisted_issue_typed_task_still_needs_native_parent(self):
        issue = self.issue(number=1, native_type="Task", parent=None)
        row = self.report_one(issue, 1, "MISSING_FIELDS")
        self.assertEqual([f["code"] for f in row["findings"]], ["PARENT_MISSING_OR_MISMATCHED"])

    def test_native_parent_matches_declared_plan_if_provided(self):
        i = self.issue(parent_required=True, planned_parent=R + "#10", parent=None)
        self.report_one(i, 1, "MISSING_FIELDS")
        i["parent"] = R + "#12"
        self.report_one(i, 1, "MISSING_FIELDS")
        i["parent"] = R + "#10"
        self.report_one(i, 0, "COMPLIANT")
        del i["parent"]
        self.report_one(i, 2, "UNVERIFIED")

    def test_done_state_does_not_establish_acceptance(self):
        i = self.issue(state="CLOSED")
        i["fields"]["status-id"] = "done"
        row = self.report_one(i, 2, "UNVERIFIED")
        self.assertIn("ACCEPTANCE_UNVERIFIED", [x["code"] for x in row["findings"]])
        i["acceptance_evidenced"] = False
        self.report_one(i, 1, "MISSING_FIELDS")
        i["acceptance_evidenced"] = True
        self.report_one(i, 0, "COMPLIANT")
        i["acceptance_evidenced"] = "true"
        result, report = self.scan([i])
        self.assertEqual((result, report["status"]), (2, "UNVERIFIED"))
        self.assertEqual(report["findings"][0]["code"], "INVALID_SNAPSHOT")

    def test_fields_compare_option_ids_observed_absence_vs_access(self):
        i = self.issue()
        i["fields"]["role-id"] = "wrong-titled-option-id"
        self.report_one(i, 1, "MISSING_FIELDS")
        del i["fields"]["role-id"]
        self.report_one(i, 2, "UNVERIFIED")
        i["fields"].update({"role-id":"source-option", "status-id":"todo-display-label"})
        self.report_one(i, 1, "MISSING_FIELDS")

    def test_malformed_policy_and_malformed_snapshots_do_not_green(self):
        p = deepcopy(POLICY)
        p["role"]["catalog"] = {}
        result, data = self.scan([self.issue()], policy=p)
        self.assertEqual((result, data["status"]), (2, "UNVERIFIED"))
        i = self.issue(member="false")
        result, data = self.scan([i])
        self.assertEqual((result, data["status"]), (2, "UNVERIFIED"))
        result, data = self.scan([self.issue(), self.issue(id="other")])
        self.assertEqual((result, data["status"]), (2, "UNVERIFIED"))


if __name__ == "__main__":
    unittest.main()
