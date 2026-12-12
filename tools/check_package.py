"""Validate the specification package. No application or legal tests are performed.

Run with Python 3: python tools/check_package.py
Only Python's standard library is used; this script does not mutate the package.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "MASTER_PROMPT.md": "MASTER_PROMPT.md",
    "AGENTS.md": "AGENTS.md",
    "PRODUCT_VISION.md": "docs/product/PRODUCT_VISION.md",
    "REQUIREMENTS.md": "docs/product/REQUIREMENTS.md",
    "ARCHITECTURE.md": "docs/engineering/ARCHITECTURE.md",
    "DATABASE.md": "docs/engineering/DATABASE.md",
    "API_SPECIFICATION.md": "docs/engineering/API_SPECIFICATION.md",
    "DESIGN_SYSTEM.md": "docs/product/DESIGN_SYSTEM.md",
    "AI_GUIDELINES.md": "docs/product/AI_GUIDELINES.md",
    "SECURITY_PRIVACY.md": "docs/governance/SECURITY_PRIVACY.md",
    "DIGITAL_LEGACY.md": "docs/governance/DIGITAL_LEGACY.md",
    "BUSINESS_MODEL.md": "docs/product/BUSINESS_MODEL.md",
    "ROADMAP.md": "docs/product/ROADMAP.md",
    "TESTING.md": "docs/engineering/TESTING.md",
    "DEPLOYMENT.md": "docs/engineering/DEPLOYMENT.md",
}


def package_files():
    # Dependencies and build output are regenerated from the API lockfile.
    # Preserve the manifest check for every other source and private stray file.
    for folder, dirs, names in os.walk(ROOT):
        relative = Path(folder).relative_to(ROOT)
        dirs[:] = [d for d in dirs if d != "__pycache__"
                   and not (relative == Path(".") and d == ".git")
                   and not (relative == Path("services/api") and d in {"node_modules", "dist"})]
        for name in names:
            yield Path(folder) / name


def check():
    errors = []
    checks = []
    texts = {}
    files = list(package_files())
    for path in sorted(p for p in files if p.suffix == ".md"):
        name = path.relative_to(ROOT).as_posix()
        try:
            texts[name] = path.read_text(encoding="utf-8")
        except UnicodeError:
            errors.append(f"Non-UTF-8 Markdown: {name}")
    actual = set(texts)
    required = set(EXPECTED.values()) | {"README.md"}
    if actual != required:
        errors.append(f"Markdown set differs: missing={sorted(required-actual)}, extra={sorted(actual-required)}")
    checks.append("Exactly 15 requested Markdown documents plus README")

    link_count = 0
    for name, body in texts.items():
        if len(re.findall(r"^```", body, re.M)) % 2:
            errors.append(f"Unbalanced fenced code blocks: {name}")
        if re.search(r"\b(?:TBD_TEXT|LOREM IPSUM|INSERT HERE)\b", body, re.I):
            errors.append(f"Unfilled writing placeholder: {name}")
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", body):
            if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#"):
                continue
            link_count += 1
            resolved = (ROOT / name).parent / target.split("#")[0]
            try:
                resolved.resolve().relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"Link escapes package: {name}: {target}")
                continue
            if not resolved.exists():
                errors.append(f"Broken local link: {name}: {target}")
    checks.append(f"UTF-8, balanced fences, no writing placeholders and {link_count} local links")

    requirement_text = texts.get(EXPECTED["REQUIREMENTS.md"], "")
    testing_text = texts.get(EXPECTED["TESTING.md"], "")
    roadmap_text = texts.get(EXPECTED["ROADMAP.md"], "")
    requirement_rows = re.findall(r"^\| (REQ-\d{2}) \|", requirement_text, re.M)
    test_rows = re.findall(r"^\| (T-\d{2}) \|", testing_text, re.M)
    decision_rows = re.findall(r"^\| (D-\d{2}) \|", roadmap_text, re.M)
    gates = re.findall(r"^### (G\d) —", roadmap_text, re.M)
    workflow_headings = re.findall(r"^## (WF-\d{2}) —", requirement_text, re.M)
    for label, rows, expected in (
        ("requirements", requirement_rows, [f"REQ-{i:02}" for i in range(1, 25)]),
        ("tests", test_rows, [f"T-{i:02}" for i in range(1, 25)]),
        ("decisions", decision_rows, [f"D-{i:02}" for i in range(1, 17)]),
        ("gates", gates, [f"G{i}" for i in range(6)]),
        ("workflows", workflow_headings, [f"WF-{i:02}" for i in range(1, 13)]),
    ):
        if rows != expected:
            errors.append(f"Invalid or duplicated {label}: {rows}")
    for name, body in texts.items():
        for prefix, total in (("REQ", 24), ("T", 24), ("D", 16), ("WF", 12)):
            for value in re.findall(rf"\b{prefix}-(\d{{2}})\b", body):
                if not 1 <= int(value) <= total:
                    errors.append(f"Unknown {prefix}-{value} in {name}")
    checks.append("Canonical 24 requirements, 24 test scenarios, 12 workflows, 16 decisions and 6 gates")

    trace_path = ROOT / "docs/review/traceability.json"
    if trace_path.exists():
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        rows = trace["requirements"]
        if [r["id"] for r in rows] != requirement_rows:
            errors.append("Traceability requirement IDs differ from canonical table")
        for row in rows:
            matching = next((line for line in requirement_text.splitlines() if line.startswith(f'| {row["id"]} |')), "")
            for test in row["tests"]:
                if test not in test_rows or test not in matching:
                    errors.append(f"Traceability test mismatch: {row['id']} -> {test}")
            for workflow in row["workflows"]:
                if workflow not in workflow_headings:
                    errors.append(f"Unknown workflow in trace: {workflow}")
            for path in row["documents"]:
                if path not in actual:
                    errors.append(f"Traceability document missing: {path}")
        records = trace["gates"]
        if [record["id"] for record in records] != gates:
            errors.append("Gate records differ from the ordered roadmap gate IDs")
        roadmap_status = dict(re.findall(
            r"^### (G\d) — [^\n]+\n\s*\n(NOT PASSED|PASSED|APPROVED FOR DEVELOPMENT)\b", roadmap_text, re.M
        ))
        for record in records:
            gate, status = record["id"], record["status"]
            if status != roadmap_status.get(gate):
                errors.append(f"{gate} status differs from roadmap")
            if status == "NOT PASSED":
                continue
            if (gate, status) == ("G0", "PASSED"):
                evidence = "docs/review/m0-review.txt"
                heading = f'7. G0 assessment | {record.get("date")} | PASSED'
            elif (gate, status) == ("G1", "APPROVED FOR DEVELOPMENT"):
                evidence = "docs/review/g1-owner-decision.txt"
                heading = f'G1 project decision | {record.get("date")} | APPROVED FOR DEVELOPMENT'
                if record.get("technicalAcceptance") != "PARTIAL":
                    errors.append("G1 project approval requires the documented technical acceptance status")
            else:
                errors.append(f"Unsupported gate decision: {gate} {status}")
                continue
            if (record.get("evidence") != evidence or not (ROOT / evidence).is_file()
                    or not all(record.get(k) for k in ("accountableOwner", "reviewer", "date", "scope"))):
                errors.append(f"{gate} approval requires accountable owner, reviewer, date, scope and local evidence")
                continue
            data = (ROOT / evidence).read_bytes()
            if (hashlib.sha256(data).hexdigest() != record.get("evidenceSha256")
                    or heading not in data.decode("utf-8").splitlines()):
                errors.append(f"{gate} evidence hash or dated assessment differs from the gate record")
    else:
        errors.append("Traceability file missing")
    checks.append("Roadmap and traceability agree on gate decisions and their dated evidence")

    if "G1" not in texts.get("README.md", "") or not (ROOT / "packages/contracts/private-archive.yaml").is_file():
        errors.append("Missing local M1 contract or release status")
    checks.append("Local M1 contract present and release status documented")

    manifest_path = ROOT / "package-manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        actual_files = {p.relative_to(ROOT).as_posix() for p in files if p != manifest_path}
        recorded = set(manifest["files"])
        if actual_files != recorded:
            errors.append(f"Manifest file set mismatch: missing={sorted(recorded-actual_files)}, unlisted={sorted(actual_files-recorded)}")
        for name, info in manifest["files"].items():
            path = ROOT / name
            if not path.is_file():
                continue
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != info["sha256"] or len(data) != info["bytes"]:
                errors.append(f"Manifest integrity mismatch: {name}")
        checks.append("All package payload file sizes and SHA-256 hashes match manifest")
    else:
        checks.append("Manifest not present yet: build-stage check only")

    return {
        "packageValidation": "PASS" if not errors else "FAIL",
        "scope": "Documentation structure and integrity only; no application, device, security or legal tests",
        "markdownFiles": len(texts),
        "wordCount": sum(len(re.findall(r"\S+", body)) for body in texts.values()),
        "checks": checks,
        "errors": errors,
    }


if __name__ == "__main__":
    result = check()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(0 if not result["errors"] else 1)
