"""Check a governed Skill graph and its prepared distribution copy."""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts/validation"))
import skill_quality


def _stage(
    status: str, findings: list[str], limitations: list[str] | None = None
) -> dict:
    return {
        "status": status,
        "findings": sorted(findings),
        "limitations": limitations or [],
    }


def _revision(root: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unobserved"
    return result.stdout.strip() if result.returncode == 0 else "unobserved"


def _regular_files(directory: Path, root: Path) -> tuple[set[Path], list[str]]:
    findings: list[str] = []
    paths = set(
        skill_quality.regular_skill_resources(directory, findings.append, root=root)
    )
    return paths, findings


def _rendered_skill_outputs(root: Path, name: str) -> dict[Path, bytes]:
    # The inspected root is data; its Python files must never become checker code.
    renderer_path = ROOT / "scripts/harness/render-provider-projections.py"
    spec = importlib.util.spec_from_file_location(
        "skill_package_renderer", renderer_path
    )
    if spec is None or spec.loader is None:
        raise OSError(f"renderer unavailable: {renderer_path}")
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    _common, providers = renderer.load_projection_manifests(root=root)
    outputs = renderer.render_skills(root, providers)
    wanted = {
        root / ".agents/skills" / name / "agents/openai.yaml",
        root / ".claude/skills" / name / "SKILL.md",
    }
    if not wanted.issubset(outputs):
        raise ValueError(f"renderer did not produce both adapters for {name}")
    return {path: outputs[path].encode("utf-8") for path in wanted}


def check_package(
    root: Path, skill: Path, *, mode: str, prepared_root: Path | None
) -> dict:
    """Return deterministic stage results; the CLI maps statuses to exit codes."""

    root = root.absolute()
    skill = skill if skill.is_absolute() else root / skill
    skill = skill.absolute()
    stages: dict[str, dict] = {}
    scope = skill.relative_to(root).as_posix()
    if mode not in {"maintenance", "release", "derived"}:
        raise ValueError(f"unknown package mode: {mode}")
    if skill.name != "SKILL.md" or not skill.is_relative_to(root / ".agents/skills"):
        raise ValueError("skill must name a canonical .agents/skills/<name>/SKILL.md")
    if skill.parent.parent != root / ".agents/skills":
        raise ValueError("skill must be a direct Skill package entry")
    invalid, incomplete, reachable = skill_quality.skill_package_graph(skill, root=root)
    stages["graph"] = _stage(
        "FAIL" if invalid else "INCOMPLETE" if incomplete else "PASS",
        invalid + incomplete,
        ["uninspectable or dynamic resource edge"] if incomplete else [],
    )
    metadata_errors: list[str] = []
    metadata_warnings: list[str] = []
    skill_quality.validate_skill_metadata(
        root / ".agents/skills",
        metadata_errors.append,
        metadata_warnings.append,
        root=root,
    )
    stages["metadata"] = _stage(
        "FAIL" if metadata_errors else "PASS", metadata_errors, metadata_warnings
    )

    def report() -> dict:
        return {
            "revision": _revision(root),
            "scope": {
                "root": str(root),
                "skill": scope,
                "mode": mode,
                "prepared_root": str(prepared_root) if prepared_root else None,
            },
            "stages": stages,
            "limitations": [
                "static package graph and filesystem comparison; mode origin and native invocation unobserved"
            ],
            "reachable_resources": sorted(
                path.relative_to(root).as_posix()
                for path in reachable
                if path.is_relative_to(root)
            ),
        }

    if prepared_root is None:
        stages["prepared"] = _stage(
            "INCOMPLETE", [], ["prepared output root was not supplied"]
        )
    else:
        prepared_root = prepared_root.absolute()
        if prepared_root.resolve() == root.resolve():
            stages["prepared"] = _stage(
                "INCOMPLETE", [], ["prepared root must be distinct from canonical root"]
            )
            return report()
        if not prepared_root.is_dir():
            stages["prepared"] = _stage(
                "INCOMPLETE", [], ["prepared output root does not exist"]
            )
            return report()
        expected_files, source_errors = _regular_files(skill.parent, root)
        prepared_package = prepared_root / scope.removesuffix("/SKILL.md")
        actual_files, target_errors = _regular_files(prepared_package, prepared_root)
        expected = {path.relative_to(root): path for path in expected_files}
        actual = {path.relative_to(prepared_root): path for path in actual_files}
        findings = source_errors + target_errors
        for relative in sorted(expected.keys() ^ actual.keys()):
            findings.append(f"prepared package file-set differs: {relative.as_posix()}")
        try:
            rendered = _rendered_skill_outputs(root, skill.parent.name)
        except (OSError, ValueError, ImportError, KeyError) as exc:
            stages["prepared"] = _stage(
                "INCOMPLETE", findings, [f"renderer unavailable: {exc}"]
            )
        else:
            claude_dir = prepared_root / ".claude/skills" / skill.parent.name
            claude_files, claude_errors = _regular_files(claude_dir, prepared_root)
            findings.extend(claude_errors)
            expected_claude = {claude_dir / "SKILL.md"}
            for path in sorted(claude_files ^ expected_claude):
                findings.append(
                    f"prepared Claude adapter file-set differs: {path.relative_to(prepared_root).as_posix()}"
                )
            for source, expected_bytes in rendered.items():
                relative = source.relative_to(root)
                if relative not in expected:
                    expected[relative] = source
                if relative not in actual:
                    candidate = prepared_root / relative
                    if not candidate.is_file():
                        findings.append(
                            f"prepared adapter missing: {relative.as_posix()}"
                        )
                        continue
                try:
                    if source.samefile(prepared_root / relative):
                        findings.append(
                            f"prepared adapter shares source inode: {relative.as_posix()}"
                        )
                    if source.read_bytes() != expected_bytes:
                        findings.append(
                            f"canonical adapter differs from renderer: {relative.as_posix()}"
                        )
                    if (prepared_root / relative).read_bytes() != expected_bytes:
                        findings.append(
                            f"prepared adapter bytes differ: {relative.as_posix()}"
                        )
                except OSError as exc:
                    findings.append(
                        f"unable to read adapter {relative.as_posix()}: {exc}"
                    )
            for relative in sorted(expected.keys() & actual.keys()):
                if relative in {path.relative_to(root) for path in rendered}:
                    continue
                try:
                    if expected[relative].samefile(actual[relative]):
                        findings.append(
                            f"prepared resource shares source inode: {relative.as_posix()}"
                        )
                    if expected[relative].read_bytes() != actual[relative].read_bytes():
                        findings.append(
                            f"prepared resource bytes differ: {relative.as_posix()}"
                        )
                except OSError as exc:
                    findings.append(
                        f"unable to read resource {relative.as_posix()}: {exc}"
                    )
            prepared_invalid, prepared_incomplete, _ = (
                skill_quality.skill_package_graph(
                    prepared_package / "SKILL.md", root=prepared_root
                )
            )
            findings.extend(prepared_invalid)
            stages["prepared"] = _stage(
                "FAIL" if findings else "INCOMPLETE" if prepared_incomplete else "PASS",
                findings + prepared_incomplete,
                ["prepared resource graph is uninspectable"]
                if prepared_incomplete
                else [],
            )
    return report()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--skill", type=Path, required=True)
    parser.add_argument(
        "--mode", choices=("maintenance", "release", "derived"), required=True
    )
    parser.add_argument("--prepared-root", type=Path)
    try:
        args = parser.parse_args(argv)
        report = check_package(
            args.root, args.skill, mode=args.mode, prepared_root=args.prepared_root
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "INCOMPLETE", "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True))
    statuses = {stage["status"] for stage in report["stages"].values()}
    return 1 if "FAIL" in statuses else 2 if "INCOMPLETE" in statuses else 0


if __name__ == "__main__":
    raise SystemExit(main())
