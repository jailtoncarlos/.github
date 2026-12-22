"""Valida um snapshot sanitizado de GitHub Project sem acesso à rede."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys


REPO = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+"
REF = rf"{REPO}#[1-9][0-9]*"
KINDS = {"feature", "task", "bug"}
PHASES = {"intake", "ready", "in_progress", "accepted"}
ACTIVE = {"ready", "in_progress"}
STATUSES = ("COMPLIANT", "OUT_OF_SCOPE", "OUTSIDE_PROJECT", "MISSING_FIELDS", "UNVERIFIED")
MISSING = object()
MESSAGES = {
    "INVALID_POLICY": "A política JSON ou seu catálogo é inválido.",
    "INVALID_SNAPSHOT": "O snapshot não contém dados válidos e inequívocos.",
    "PROJECT_ID_MISMATCH": "O ID exato do Projeto não corresponde ao aprovado.",
    "PROJECT_ACCESS_UNVERIFIED": "A fonte não confirmou acesso autorizado ao Projeto.",
    "INCOMPLETE_COVERAGE": "A coleta não confirmou cobertura suficiente para avaliar.",
    "NOT_A_PROJECT_MEMBER": "A issue está fora do Projeto esperado na coleta completa.",
    "MEMBERSHIP_UNVERIFIED": "A fonte não confirmou se a issue pertence ao Projeto esperado.",
    "NATIVE_TYPE_UNVERIFIED": "A fonte não confirmou o Type nativo.",
    "NATIVE_TYPE_MISSING_OR_UNRECOGNIZED": "O Type nativo aprovado falta ou não está configurado.",
    "PLAN_MARKER_OUTSIDE_ALLOWLIST": "Marcador de Plano fora da lista exata de âncoras.",
    "PHASE_UNVERIFIED": "O campo de fase não foi coberto pela coleta.",
    "PHASE_MISSING_OR_UNRECOGNIZED": "A fase está vazia ou a opção não pertence ao catálogo configurado.",
    "ROLE_UNVERIFIED": "O papel do repositório não foi coberto pela coleta.",
    "ROLE_MISMATCH": "A opção de papel da issue não é a do repositório no catálogo.",
    "REQUIRED_FIELD_UNVERIFIED": "Um campo exigido na fase ou para o tipo não pôde ser verificado.",
    "REQUIRED_FIELD_MISSING": "Um campo exigido na fase ou para o tipo está vazio.",
    "ASSIGNEES_UNVERIFIED": "A fonte não confirmou os responsáveis.",
    "ASSIGNEE_MISSING": "A fase exige ao menos um responsável.",
    "VERSION_OR_BACKLOG_UNVERIFIED": "A coleta não confirmou Versão ou destino Backlog aprovado.",
    "VERSION_OR_BACKLOG_MISSING": "A fase exige Versão ou destino Backlog aprovado e configurado.",
    "PARENT_UNVERIFIED": "A fonte não confirmou se a Task é uma subissue nativa.",
    "PARENT_MISSING_OR_MISMATCHED": "Toda Task deve ter Parent nativo de outra issue e, se houver declaração, compatível com ela.",
    "ACCEPTANCE_UNVERIFIED": "Conclusão exige comprovação manual de aceite/fechamento; o status não é prova.",
    "ACCEPTANCE_EVIDENCE_MISSING": "A comprovação manual informou que o aceite/fechamento ainda não tem evidência.",
}


class Invalid(ValueError):
    pass


def require(condition):
    if not condition:
        raise Invalid


def obj(value, required, optional=()):
    require(type(value) is dict and set(required) <= value.keys() <= set(required) | set(optional))
    return value


def text(value):
    return type(value) is str and 0 < len(value) <= 255 and value == value.strip() and not any(ord(c) < 32 for c in value)


def unique_strings(value, test=text):
    require(type(value) is list and all(test(x) for x in value) and len(value) == len(set(value)))


def repo(value):
    return text(value) and bool(re.fullmatch(REPO, value)) and value.split("/")[-1] not in {".", ".."}


def ref(value):
    return text(value) and bool(re.fullmatch(REF, value)) and repo(value.split("#")[0])


def enum_map(value, outcomes):
    require(type(value) is dict and bool(value) and all(text(k) and text(v) and v in outcomes for k, v in value.items()))


def check_schema_version(item):
    require(type(item["schema_version"]) is int and item["schema_version"] == 1)


def validate_policy(p):
    obj(p, ("schema_version", "project_id", "scope", "phase_field", "phases", "kinds", "role", "required_fields", "execution"))
    check_schema_version(p)
    require(text(p["project_id"]) and text(p["phase_field"]))
    scope = obj(p["scope"], ("repositories",))
    unique_strings(scope["repositories"], repo)
    repos = {x.lower() for x in scope["repositories"]}
    require(bool(repos) and len(repos) == len(scope["repositories"]))
    enum_map(p["phases"], PHASES)
    kinds = obj(p["kinds"], ("native", "plan_anchors"), ("plan_labels",))
    enum_map(kinds["native"], KINDS)
    unique_strings(kinds["plan_anchors"], ref)
    require(all(x.split("#")[0].lower() in repos for x in kinds["plan_anchors"]))
    require(len({x.lower() for x in kinds["plan_anchors"]}) == len(kinds["plan_anchors"]))
    unique_strings(kinds.get("plan_labels", []))
    role = obj(p["role"], ("field", "catalog"))
    require(text(role["field"]) and type(role["catalog"]) is dict)
    require(all(repo(k) and text(v) for k, v in role["catalog"].items())
            and {k.lower() for k in role["catalog"]} == repos and len(role["catalog"]) == len(repos))
    fields = obj(p["required_fields"], ("by_kind", "by_phase"))
    for section, allowed in (("by_kind", KINDS | {"plan"}), ("by_phase", PHASES)):
        require(type(fields[section]) is dict and fields[section].keys() <= allowed)
        for required_fields in fields[section].values():
            unique_strings(required_fields)
    execution = obj(p["execution"], ("version_field",), ("backlog_labels", "backlog_options", "backlog_field", "version_options"))
    require(text(execution["version_field"]))
    unique_strings(execution.get("version_options", []))
    unique_strings(execution.get("backlog_labels", []))
    unique_strings(execution.get("backlog_options", []))
    if "backlog_field" in execution:
        require(text(execution["backlog_field"]) and bool(execution.get("backlog_options")))
    else:
        require(not execution.get("backlog_options"))
    distinct = [p["phase_field"], role["field"], execution["version_field"]]
    # O acervo pode compartilhar o campo de Versão quando configurado explicitamente.
    require(len(set(distinct)) == len(distinct))


def bool_or_none(value):
    return value is None or type(value) is bool


def validate_issue(row):
    obj(row, ("id", "repo", "number", "native_type", "labels", "state", "member", "fields"),
        ("parent", "assignees", "parent_required", "planned_parent", "acceptance_evidenced"))
    require(text(row["id"]) and repo(row["repo"]) and type(row["number"]) is int and row["number"] > 0)
    require(row["native_type"] is None or text(row["native_type"]))
    unique_strings(row["labels"])
    require(row["state"] in ("OPEN", "CLOSED") and bool_or_none(row["member"]))
    for key in ("parent_required", "acceptance_evidenced"):
        require(bool_or_none(row.get(key)))
    for key in ("parent", "planned_parent"):
        require(row.get(key) is None or ref(row[key]))
    if row.get("assignees") is not None:
        unique_strings(row["assignees"])
    require(type(row["fields"]) is dict
            and all(text(k) and (v is None or text(v)) for k, v in row["fields"].items()))


def validate_snapshot(snapshot):
    obj(snapshot, ("schema_version", "project_id", "authorized", "complete", "issues"))
    check_schema_version(snapshot)
    # Sem acesso, a identidade do Project pode ficar desconhecida.
    require(snapshot["project_id"] is None or text(snapshot["project_id"]))
    require(type(snapshot["authorized"]) is bool and type(snapshot["complete"]) is bool)
    require(type(snapshot["issues"]) is list)
    seen, ids = set(), set()
    for row in snapshot["issues"]:
        validate_issue(row)
        identity = row["repo"].lower(), row["number"]
        require(identity not in seen and row["id"] not in ids)
        seen.add(identity)
        ids.add(row["id"])


def finding(code):
    return {"code": code, "message": MESSAGES[code]}


def global_block(policy, snapshot):
    if not snapshot["authorized"]:
        return "PROJECT_ACCESS_UNVERIFIED"
    if snapshot["project_id"] != policy["project_id"]:
        return "PROJECT_ID_MISMATCH"
    if not snapshot["complete"]:
        return "INCOMPLETE_COVERAGE"
    return None


def issue_kind(issue, key, catalog, pending):
    if key in {x.lower() for x in catalog["plan_anchors"]}:
        return "plan"
    if {label.casefold() for label in issue["labels"]} & {label.casefold() for label in catalog.get("plan_labels", [])}:
        pending.append("PLAN_MARKER_OUTSIDE_ALLOWLIST")
    category = catalog["native"].get(issue["native_type"])
    if not category:
        pending.append("NATIVE_TYPE_MISSING_OR_UNRECOGNIZED")
    return category


def issue_phase(fields, policy, unknown, pending):
    raw = fields.get(policy["phase_field"], MISSING)
    if raw is MISSING:
        unknown.append("PHASE_UNVERIFIED")
        return None
    phase = policy["phases"].get(raw)
    if not phase:
        pending.append("PHASE_MISSING_OR_UNRECOGNIZED")
    return phase


def validate_fields(issue, policy, category, phase, unknown, pending):
    fields = issue["fields"]
    role = policy["role"]
    current_role = fields.get(role["field"], MISSING)
    expected_role = {k.lower(): v for k, v in role["catalog"].items()}[issue["repo"].lower()]
    if current_role is MISSING:
        unknown.append("ROLE_UNVERIFIED")
    elif current_role != expected_role:
        pending.append("ROLE_MISMATCH")
    required = policy["required_fields"]
    for name in set(required["by_kind"].get(category, [])) | set(required["by_phase"].get(phase, [])):
        value = fields.get(name, MISSING)
        if value is MISSING:
            unknown.append("REQUIRED_FIELD_UNVERIFIED")
        elif value is None:
            pending.append("REQUIRED_FIELD_MISSING")


def validate_execution(issue, execution, unknown, pending):
    if issue.get("assignees") is None:
        unknown.append("ASSIGNEES_UNVERIFIED")
    elif not issue["assignees"]:
        pending.append("ASSIGNEE_MISSING")
    version = issue["fields"].get(execution["version_field"], MISSING)
    options = execution.get("version_options", [])
    if version is not MISSING and version is not None and (not options or version in options):
        return
    by_label = set(issue["labels"]) & set(execution.get("backlog_labels", []))
    backlog = issue["fields"].get(execution["backlog_field"], MISSING) if "backlog_field" in execution else None
    if by_label or backlog in execution.get("backlog_options", []):
        return
    if version is MISSING or backlog is MISSING:
        unknown.append("VERSION_OR_BACKLOG_UNVERIFIED")
    else:
        pending.append("VERSION_OR_BACKLOG_MISSING")


def validate_parent(issue, unknown, pending):
    expected = issue.get("planned_parent")
    if "parent" not in issue:
        unknown.append("PARENT_UNVERIFIED")
    elif (not issue["parent"] or issue["parent"].lower() == f"{issue['repo'].lower()}#{issue['number']}"
          or expected and issue["parent"].lower() != expected.lower()):
        pending.append("PARENT_MISSING_OR_MISMATCHED")


def validate_acceptance(issue, unknown, pending):
    proof = issue.get("acceptance_evidenced")
    if proof is None:
        unknown.append("ACCEPTANCE_UNVERIFIED")
    elif proof is False:
        pending.append("ACCEPTANCE_EVIDENCE_MISSING")


def assess(issue, policy, block):
    key = f"{issue['repo'].lower()}#{issue['number']}"
    scope = {x.lower() for x in policy["scope"]["repositories"]}
    output = {"repo": issue["repo"].lower(), "number": issue["number"]}
    def finish(status, codes=()):
        return {**output, "status": status, "findings": [finding(x) for x in dict.fromkeys(codes)]}

    if output["repo"] not in scope:
        return finish("OUT_OF_SCOPE")
    if block:
        return finish("UNVERIFIED", [block])
    if issue["member"] is None:
        return finish("UNVERIFIED", ["MEMBERSHIP_UNVERIFIED"])
    if not issue["member"]:
        return finish("OUTSIDE_PROJECT", ["NOT_A_PROJECT_MEMBER"])
    unknown, pending = [], []
    category = issue_kind(issue, key, policy["kinds"], pending)
    phase = issue_phase(issue["fields"], policy, unknown, pending)
    validate_fields(issue, policy, category, phase, unknown, pending)
    if phase in ACTIVE:
        validate_execution(issue, policy["execution"], unknown, pending)
    native_kind = policy["kinds"]["native"].get(issue["native_type"])
    if category == "task" or native_kind == "task":
        validate_parent(issue, unknown, pending)
    if phase == "accepted" or issue["state"] == "CLOSED":
        validate_acceptance(issue, unknown, pending)
    status = "UNVERIFIED" if unknown else "MISSING_FIELDS" if pending else "COMPLIANT"
    return finish(status, unknown + pending)


def report(rows, block=None):
    counts = Counter(x["status"] for x in rows)
    if block or counts["UNVERIFIED"]:
        status, code = "UNVERIFIED", 2
    elif counts["MISSING_FIELDS"]:
        status, code = "MISSING_FIELDS", 1
    elif counts["OUTSIDE_PROJECT"]:
        status, code = "OUTSIDE_PROJECT", 1
    elif not counts["COMPLIANT"]:
        status, code = "OUT_OF_SCOPE", 0
    else:
        status, code = "COMPLIANT", 0
    return {"schema_version": 1, "status": status,
            "counts": {s: counts[s] for s in STATUSES},
            "findings": [finding(block)] if block else [], "issues": rows}, code


def reject_constant(_):
    raise Invalid


def no_duplicate_keys(pairs):
    output = dict(pairs)
    require(len(output) == len(pairs))
    return output


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_keys,
                      parse_constant=reject_constant)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=f"{__doc__}\n\nUso: %(prog)s --policy ARQUIVO --snapshot ARQUIVO",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        usage=argparse.SUPPRESS,
        add_help=False,
    )
    options = parser.add_argument_group("Opções")
    options.add_argument("-h", "--help", action="help", help="Mostra esta ajuda e sai.")
    options.add_argument("--policy", required=True, help="Arquivo JSON da política de governança.")
    options.add_argument("--snapshot", required=True, help="Arquivo JSON com a leitura sanitizada do Project.")
    args = parser.parse_args(argv)
    try:
        policy = read_json(args.policy)
        validate_policy(policy)
    except (OSError, ValueError, RecursionError):
        result, code = report([], "INVALID_POLICY")
    else:
        try:
            snapshot = read_json(args.snapshot)
            validate_snapshot(snapshot)
        except (OSError, ValueError, RecursionError):
            result, code = report([], "INVALID_SNAPSHOT")
        else:
            block = global_block(policy, snapshot)
            keys = sorted(snapshot["issues"], key=lambda i: (i["repo"].lower(), i["number"]))
            result, code = report([assess(i, policy, block) for i in keys], block)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
