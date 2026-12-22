"""Synthetic tests of the exact script executed by the reusable workflow."""
from io import BytesIO
import json
import os
import pathlib
import textwrap
import types
import unittest
import sys
from unittest.mock import patch
from urllib.error import HTTPError

path = pathlib.Path(".github/workflows/issue-conformidade.yml")
if path.exists():
    yml = path.read_text()
    _, _, body = yml.partition("          python3 - <<'PYTHON'\n")
    code, _, _ = body.partition("\n          PYTHON")
    validator = types.ModuleType("issue_conformidade")
    sys.modules[validator.__name__] = validator
    exec(compile(textwrap.dedent(code), str(path), "exec"), validator.__dict__)
else:
    validator = None

BASE = "owner/repo"
def ref(number, repo=BASE):
    return repo, number

HEADER = """### Critérios de Aceite (CA)
- [ ] CA1
### Definition of Done (DoD)
- [ ] DoD1
### Relações nativas a registrar
"""
PLAN = """### Plano de implementação das subissues
| Etapa | Subissue | Blocked by | Entrega |
| --- | --- | --- | --- |
| 1 | #2 | — | Base |
| 1 | #3 | — | Outra base |
| 2 | #4 | #2 | Entrega |
"""
class Fake:
    def __init__(self):
        self.parent = {}
        self.children = {}
        self.blocked = {}
        self.unreadable = set()
        self.issues = {}

    def relations(self, which, key, known=None):
        if (which, key) in self.unreadable:
            raise validator.Unverified("acesso indisponível")
        return {"parent": self.parent, "children": self.children, "blocked": self.blocked}[which].get(
            key, None if which == "parent" else []
        )

    def issue(self, key):
        if key not in self.issues:
            raise validator.Unverified("issue inacessível")
        return self.issues[key]

def payload(number, body, name=None, labels=()):
    return {"number": number, "body": body, "type": {"name": name} if name else None,
            "labels": [{"name": label} for label in labels]}

class Governance(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(validator, "workflow canônico ainda não foi criado")
        self.api = Fake()
        self.api.children[ref(1)] = [ref(3), ref(2), ref(4)]
        self.api.blocked[ref(4)] = [ref(2)]
        for n in range(1, 9):
            self.api.issues[ref(n)] = payload(n, "", "Task")

    def audit(self, body, kind="Feature", labels=(), number=1, scan=False):
        return validator.audit(self.api, ref(number), payload(number, body, kind, labels), scan)

    def test_exact_membership_order_and_edges_allow_same_tier_perm(self):
        result = self.audit(HEADER + PLAN)
        self.assertEqual(result.status, "CONFORME", result.warnings + result.unknown)

    def test_stage_inversion_missing_and_extra_members_are_divergence(self):
        for children in ([ref(4), ref(2), ref(3)], [ref(2), ref(4)], [ref(2), ref(3), ref(4), ref(5)]):
            with self.subTest(children=children):
                self.api.children[ref(1)] = children
                self.assertEqual(self.audit(HEADER + PLAN).status, "DIVERGÊNCIAS")

    def test_no_edges_inferred_by_stage_but_explicit_edge_is_verified(self):
        self.api.blocked[ref(4)] = []
        self.assertEqual(self.audit(HEADER + PLAN).status, "DIVERGÊNCIAS")
        self.assertEqual(self.audit(HEADER + PLAN.replace("| #2 | Entrega", "| — | Entrega")).status, "CONFORME")

    def test_blocker_in_same_stage_or_not_declared_is_divergence(self):
        self.api.blocked[ref(4)] = [ref(2), ref(3)]
        self.assertEqual(self.audit(HEADER + PLAN).status, "DIVERGÊNCIAS")
        self.api.blocked[ref(4)] = [ref(2)]
        same = PLAN.replace("| 2 | #4", "| 1 | #4")
        self.assertEqual(self.audit(HEADER + same).status, "DIVERGÊNCIAS")

    def test_parent_and_explicit_blockers_verified_related_ignored_and_legacy_type(self):
        self.api.parent[ref(2)] = ref(1)
        self.api.blocked[ref(2)] = [ref(8)]
        text = HEADER + "Parent: #1\nBlocked by: #8\n"
        self.assertEqual(self.audit(text, None, ("nivel:task",), 2).status, "NÃO VERIFICADO")
        self.assertEqual(self.audit(text, "Task", ("nivel:task",), 2).status, "CONFORME")
        self.assertEqual(self.audit(text, "Bug", ("nivel:task",), 2).status, "DIVERGÊNCIAS")
        self.assertEqual(self.audit(text.replace("Parent: #1", "Parent: #3"), "Task", (), 2).status, "DIVERGÊNCIAS")

    def test_task_must_have_native_parent_even_if_declared(self):
        for body in (HEADER, HEADER + "Parent: #1\n"):
            result = self.audit(body, "Task", (), 2)
            self.assertEqual(result.status, "DIVERGÊNCIAS")
            self.assertTrue(any("subissue nativa" in warning for warning in result.warnings))

    def test_native_parent_alone_is_sufficient_and_not_inferred_from_form(self):
        self.api.parent[ref(2)] = ref(1)
        self.assertEqual(self.audit(HEADER, "Task", (), 2).status, "CONFORME")
        self.assertEqual(self.audit("", "Task", (), 2, scan=True).status, "CONFORME")

    def test_task_type_conflicts_are_checked_when_form_is_excluded(self):
        self.api.parent[ref(2)] = ref(1)
        for body, scan, labels in (
            ("", False, ("level:bug",)),
            ("", True, ("level:bug", "backlog")),
            (HEADER, True, ("level:bug", "backlog")),
        ):
            with self.subTest(body=body, scan=scan, labels=labels):
                result = self.audit(body, "Task", labels, 2, scan=scan)
                self.assertEqual(result.status, "DIVERGÊNCIAS")
                self.assertTrue(any("Labels de tipo" in warning for warning in result.warnings))

    def test_native_or_explicit_legacy_task_with_no_body_is_never_skipped(self):
        for labels, native, expected in (
            ((), "Task", "DIVERGÊNCIAS"),
            (("backlog",), "Task", "DIVERGÊNCIAS"),
            (("level:task",), None, "NÃO VERIFICADO"),
            (("nivel:task", "backlog"), None, "NÃO VERIFICADO"),
        ):
            with self.subTest(labels=labels, native=native):
                result = self.audit("", native, labels, 2, scan=True)
                self.assertEqual(result.status, expected)
                self.assertTrue(any("subissue nativa" in warning for warning in result.warnings))
        self.assertEqual(self.audit("", "Bug", (), 2, scan=True).status, "FORA DO RECORTE")

    def test_unavailable_native_parent_is_unverified_not_absent(self):
        self.api.unreadable.add(("parent", ref(2)))
        result = self.audit("", "Task", (), 2, scan=True)
        self.assertEqual(result.status, "NÃO VERIFICADO")
        self.assertFalse(any("subissue nativa" in warning for warning in result.warnings))

    def test_related_is_unverified_without_native_adapter_and_never_is_blocker(self):
        result = self.audit(HEADER + "Relates to: #7\n", "Bug", (), 2)
        self.assertEqual(result.status, "NÃO VERIFICADO")
        self.assertTrue(any("Relates to" in note for note in result.unknown))
        self.assertFalse(result.warnings)

    def test_known_form_shapes_admit_omitted_optional_relations(self):
        ca_dod = HEADER.split("### Relações nativas a registrar", 1)[0]
        headings_by_type = {
            "Feature": ("Problema e impacto", "Resultado esperado"),
            "Task": ("Contexto", "Entrega e limite"),
            "Bug": ("Comportamento observado e impacto", "Comportamento esperado"),
        }
        for kind, (first, second) in headings_by_type.items():
            with self.subTest(kind=kind):
                body = f"### {first}\nExemplo\n### {second}\nExemplo\n" + ca_dod
                if kind == "Feature":
                    body += PLAN
                n = 1
                if kind == "Task":
                    n = 2
                    self.api.parent[ref(n)] = ref(1)
                self.assertEqual(self.audit(body, kind, (), n).status, "CONFORME")
        self.assertEqual(self.audit(ca_dod, "Task", (), 2).status, "CONFORME")
        self.assertEqual(self.audit(body, "Task", (), 2).status, "DIVERGÊNCIAS")

    def test_metadata_is_not_authority_and_is_optional_for_structured_forms(self):
        valid = HEADER + "Parent: #1\n"
        self.api.parent[ref(2)] = ref(1)
        self.assertEqual(self.audit(valid, "Task", (), 2).status, "CONFORME")
        meta = '\n<!-- governanca:v1 {"kind":"feature"} -->\n'
        self.assertEqual(self.audit(valid + meta, "Task", (), 2).status, "DIVERGÊNCIAS")
        self.assertEqual(self.audit(valid + meta, None, (), 2).status, "NÃO VERIFICADO")
        forged = '\n<!-- governanca:v1 {"kind":"task","planned_in":"#3","plan_item":"#2"} -->'
        self.assertEqual(self.audit(valid + forged, "Task", (), 2).status, "DIVERGÊNCIAS")

    def test_planned_parent_metadata_without_visible_parent_compares_native(self):
        self.api.parent[ref(2)] = ref(1)
        suffix = '\n<!-- governanca:v1 {"kind":"task","planned_in":"#1","plan_item":"#2"} -->'
        self.assertEqual(self.audit(HEADER + suffix, "Task", (), 2).status, "CONFORME")
        self.assertEqual(self.audit(HEADER + suffix.replace('#1', '#3'), "Task", (), 2).status, "DIVERGÊNCIAS")

    def test_out_of_scope_is_never_conformant(self):
        self.assertEqual(self.audit("issue legada", "Feature", scan=True).status, "FORA DO RECORTE")
        self.assertEqual(self.audit(HEADER, "Bug", ("backlog",), scan=True).status, "FORA DO RECORTE")

    def test_missing_permissions_or_private_cross_reference_are_not_verified(self):
        self.api.unreadable.add(("children", ref(1)))
        self.assertEqual(self.audit(HEADER + PLAN).status, "NÃO VERIFICADO")
        self.api.unreadable.clear()
        self.api.parent[ref(2)] = ref(10, "owner/private-other")
        text = HEADER + "Parent: owner/private-other#10\n"
        self.assertEqual(self.audit(text, "Task", (), 2).status, "NÃO VERIFICADO")

    def test_markdown_fences_and_html_do_not_spoof_governance(self):
        fake = "~~~markdown\n" + HEADER + PLAN + "\n~~~\n"
        self.assertEqual(self.audit(fake).status, "FORA DO RECORTE")
        self.assertEqual(self.audit("<!--\n" + HEADER + PLAN + "\n-->\n").status, "FORA DO RECORTE")
        self.assertEqual(self.audit(HEADER + "Parent: invalid\n", "Task", (), 2).status, "DIVERGÊNCIAS")

    def test_invalid_table_and_duplicate_refs_are_divergences(self):
        bad = PLAN.replace("Blocked by |", "Depends on |", 1)
        duplicate = PLAN + "| 2 | #3 | — | Duplicate |\n"
        self.assertEqual(self.audit(HEADER + bad).status, "DIVERGÊNCIAS")
        self.assertEqual(self.audit(HEADER + duplicate).status, "DIVERGÊNCIAS")

    def test_partial_scan_exit_and_divergence_do_not_show_green(self):
        cases = [self.audit(HEADER + PLAN)]
        self.assertEqual(validator.exit_status(cases, False), 0)
        self.assertEqual(validator.exit_status(cases, True), 2)
        cases.append(self.audit(HEADER + "Parent: invalid\n", "Task", (), 2))
        self.assertEqual(validator.exit_status(cases, False), 1)


class ApiGuardrails(unittest.TestCase):
    def setUp(self):
        self.client = validator.GitHub("synthetic-token-never-log")

    def http_error(self, code, message):
        return HTTPError("https://api.github.com/repos/owner/repo/issues/1/parent", code,
                         "ignored", {}, BytesIO(json.dumps({"message": message}).encode()))

    def test_only_precise_404_proves_no_parent(self):
        path = "/repos/owner/repo/issues/1/parent"
        with patch.object(self.client.opener, "open", side_effect=self.http_error(404, "No parent issue found")) as call:
            self.assertEqual(self.client.get(path, {}, allow_no_parent=True), (None, ""))
            self.assertEqual(call.call_args.args[0].method, "GET")
        for code, msg in [(404, "Not Found"), (403, "Resource not accessible by integration"), (301, "Moved permanently")]:
            with self.subTest(code=code), patch.object(self.client.opener, "open", side_effect=self.http_error(code, msg)):
                with self.assertRaises(validator.Unverified) as error:
                    self.client.get(path, {}, allow_no_parent=True)
                self.assertNotIn("synthetic-token", str(error.exception))

    def test_unexpected_successful_parent_response_is_unverified(self):
        issue = payload(1, "", "Task")
        response = BytesIO(b"null")
        response.headers = {}
        with patch.object(self.client.opener, "open", return_value=response):
            result = validator.audit(self.client, (BASE, 1), issue, scan=True)
        self.assertEqual(result.status, "NÃO VERIFICADO")
        self.assertEqual(validator.exit_status([result], False), 2)

        absent = self.http_error(404, "No parent issue found")
        with patch.object(self.client.opener, "open", side_effect=absent):
            result = validator.audit(self.client, (BASE, 1), issue, scan=True)
        self.assertEqual(result.status, "DIVERGÊNCIAS")
        self.assertEqual(validator.exit_status([result], False), 1)

    def test_scan_pagination_zero_false_green_on_bounds_and_unapproved_next(self):
        record = {"number": 1}
        more = '<https://api.github.com/repositories/42/issues?page=2>; rel="next"'
        with patch.object(self.client, "get", return_value=([record]*100, more)) as get:
            data, incomplete = self.client.scan(BASE, 100)
            self.assertEqual((len(data), incomplete, get.call_count), (100, True, 1))
            self.assertEqual(get.call_args.args[1]["state"], "open")
        with patch.object(self.client, "get", side_effect=[([record]*100, more), ([record], "")]) as get:
            data, incomplete = self.client.scan(BASE, 150)
            self.assertEqual((len(data), incomplete, get.call_count), (101, False, 2))
        evil = '<https://other-host.example/next?page=2>; rel="next"'
        with patch.object(self.client, "get", return_value=([record], evil)) as get:
            with self.assertRaises(validator.Unverified):
                self.client.scan(BASE, 150)
            self.assertEqual(get.call_count, 1)

    def test_hidden_private_dependency_never_pretends_absent(self):
        known = {"issue_dependencies_summary": {"total_blocked_by": 1}}
        with patch.object(self.client, "pages", return_value=([], False)):
            with self.assertRaises(validator.Unverified):
                self.client.relations("blocked", (BASE, 1), known)
        self.assertEqual(validator.exit_status([], True), 2)

    def test_runtime_reports_partial_and_outside_scope_separately(self):
        record = {"html_url": "https://github.com/owner/repo/issues/1", "number": 1,
                  "body": "Legado", "type": None, "labels": []}
        with patch.dict(os.environ, {"AUDIT_MODE": "scan", "AUDIT_REPOSITORY": BASE,
                                    "AUDIT_TOKEN": "synthetic-token", "AUDIT_MAX_ISSUES": "2"}, clear=True), \
             patch.object(validator.GitHub, "scan", return_value=([record, {"pull_request": {}}], True)), \
             patch.object(validator, "report") as report:
            self.assertEqual(validator.main(), 2)
            rows, partial, _ = report.call_args.args
            self.assertTrue(partial)
            self.assertEqual([x.status for x in rows], ["FORA DO RECORTE"])

    def test_explicit_cycle_detected(self):
        one, two = (BASE, 1), (BASE, 2)
        self.assertTrue(validator.cyclic({one: (1, [two]), two: (2, [one])}))
        self.assertFalse(validator.cyclic({one: (1, []), two: (2, [one])}))


if __name__ == "__main__":
    unittest.main()
