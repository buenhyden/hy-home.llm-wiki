#!/usr/bin/env python3
"""Direction contract for links that leave the repository's `docs/` tree.

A tracked file outside `docs/` may name a stage, a template, or a document
identifier in prose, and may hold an operational path a program reads. It may
not carry a clickable link that walks a reader into a numbered `docs/` stage.
These cases use isolated minimal trees so a diagnostic is attributed to the
input that provoked it rather than to the working tree.
"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/validation"))

import docs_links  # noqa: E402


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class DocsStageLinkDirectionTests(unittest.TestCase):
    """Positive and negative cases for one isolated tree per assertion."""

    def _findings(self, files: dict[str, str], *, scan_roots=(".agents",)) -> list[str]:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            # A stage directory must exist for a resolvable target; the rule is
            # about direction, so an unresolvable target is a separate concern.
            _write(root, "docs/05.operations/README.md", "# Operations\n")
            _write(root, "docs/05.operations/guides/guide.md", "# Guide\n")
            _write(root, "docs/99.templates/registry.json", "{}\n")
            _write(
                root,
                "docs/99.templates/contracts/provider-role-projections.schema.json",
                "{}\n",
            )
            for name in (
                "claude-agent.template.md",
                "codex-agent.template.toml",
                "claude-skill.template.md",
                "codex-skill.template.yaml",
            ):
                _write(
                    root, f"docs/99.templates/templates/runtime/{name}", "template\n"
                )
            _write(root, "docs/README.md", "# Docs hub\n")
            for relative, text in files.items():
                _write(root, relative, text)
            return docs_links.docs_stage_link_findings(root=root, scan_roots=scan_roots)

    def test_relative_link_into_a_stage_is_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/governance/rule.md": (
                    "# Rule\n\n- [Operations procedures]"
                    "(../../docs/05.operations/guides/guide.md)\n"
                )
            }
        )
        self.assertEqual(len(findings), 1, findings)
        self.assertIn(".agents/governance/rule.md", findings[0])
        self.assertIn("docs/05.operations/guides/guide.md", findings[0])

    def test_registry_json_link_is_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/README.md": (
                    "# Index\n\n[Stage 99 Registry]"
                    "(../docs/99.templates/registry.json)\n"
                )
            }
        )
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("registry.json", findings[0])

    def test_root_relative_and_fragment_and_encoded_forms_are_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/a.md": "[a](/docs/05.operations/guides/guide.md#procedure)\n",
                ".agents/b.md": "[b](../docs/05%2Eoperations/guides/guide.md)\n",
                ".agents/c.md": "[c](<../docs/05.operations/guides/guide.md>)\n",
            }
        )
        self.assertEqual(len(findings), 3, findings)

    def test_reference_style_link_is_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/ref.md": (
                    "# Ref\n\nSee [the guide][ops].\n\n"
                    "[ops]: ../docs/05.operations/guides/guide.md\n"
                )
            }
        )
        self.assertEqual(len(findings), 1, findings)

    def test_same_repository_blob_url_is_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/blob.md": (
                    "[ops](https://github.com/buenhyden/Project-Template/blob/"
                    "dev/docs/05.operations/guides/guide.md)\n"
                )
            }
        )
        self.assertEqual(len(findings), 1, findings)

    def test_directory_and_readme_targets_are_allowed(self) -> None:
        findings = self._findings(
            {
                ".agents/dir.md": "[operations](../docs/05.operations/)\n",
                ".agents/index.md": "[index](../docs/05.operations/README.md)\n",
            }
        )
        self.assertEqual(findings, [])

    def test_plain_text_and_code_span_mentions_are_allowed(self) -> None:
        findings = self._findings(
            {
                ".agents/ok.md": (
                    "# Fine\n\n"
                    "Resolve forms through the Stage 99 Registry at\n"
                    "`docs/99.templates/registry.json`.\n\n"
                    "Stage 05 Operations holds runbooks; find them under\n"
                    "`docs/05.operations/`.\n"
                )
            }
        )
        self.assertEqual(findings, [])

    def test_shared_link_parser_keeps_code_exclusion_by_default(self) -> None:
        from markdown_links import markdown_link_destinations

        text = (
            "[active](../docs/05.operations/guides/guide.md)\n"
            "`[inline](../docs/05.operations/guides/guide.md)`\n"
            "```markdown\n"
            "[fenced](../docs/05.operations/guides/guide.md)\n"
            "```\n"
        )
        self.assertEqual(len(markdown_link_destinations(text)), 1)
        self.assertEqual(len(markdown_link_destinations(text, include_code=True)), 3)

    def test_fenced_code_block_cannot_hide_an_individual_doc_link(self) -> None:
        findings = self._findings(
            {
                ".agents/fence.md": (
                    "# Fine\n\n```markdown\n"
                    "[ops](../docs/05.operations/guides/guide.md)\n```\n"
                )
            }
        )
        self.assertEqual(len(findings), 1, findings)

    def test_docs_hub_and_non_stage_targets_are_allowed(self) -> None:
        findings = self._findings({".agents/hub.md": "[hub](../docs/README.md)\n"})
        self.assertEqual(findings, [])

    def test_links_inside_docs_are_out_of_scope(self) -> None:
        findings = self._findings(
            {
                "docs/05.operations/guide.md": (
                    "[peer](./README.md)\n[other](../99.templates/registry.json)\n"
                )
            },
            scan_roots=("docs",),
        )
        self.assertEqual(findings, [])

    def test_external_link_is_allowed(self) -> None:
        findings = self._findings(
            {".agents/ext.md": "[docs](https://docs.github.com/en/actions)\n"}
        )
        self.assertEqual(findings, [])

    def test_yaml_and_generated_output_cannot_cite_an_individual_doc(self) -> None:
        target = "docs/05.operations/guides/guide.md"
        findings = self._findings(
            {
                ".github/ISSUE_TEMPLATE/bug.yml": f"description: /{target}\n",
                ".claude/skills/sample/SKILL.md": (
                    f"---\nsource: /{target}\n---\n# Skill\n"
                ),
                ".codex/agents/generated.toml": f'description = "/{target}"\n',
            },
            scan_roots=(".github", ".claude", ".codex"),
        )
        self.assertEqual(len(findings), 3, findings)

    def test_html_wiki_and_inline_code_link_syntax_is_reported(self) -> None:
        target = "../docs/05.operations/guides/guide.md"
        findings = self._findings(
            {
                ".agents/html.md": f'<a href="{target}">guide</a>\n',
                ".agents/wiki.md": f"[[{target}|guide]]\n",
                ".agents/code.md": f"`[guide]({target})`\n",
            }
        )
        self.assertEqual(len(findings), 3, findings)

    def test_encoded_case_and_separator_variants_are_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/encoded.md": (
                    "[guide](../docs/05.operations/guides/guide%2Emd#part)\n"
                ),
                ".agents/case.md": ("[guide](../Docs/05.Operations/Guides/Guide.MD)\n"),
                ".agents/separator.md": (
                    "[guide](..\\docs\\05.operations\\guides\\guide.md)\n"
                ),
            }
        )
        self.assertEqual(len(findings), 3, findings)

    def test_structured_prose_normalizes_encoded_and_backslash_paths(self) -> None:
        import json

        for target in (
            "docs%2F05.operations%2Fguides%2Fguide.md",
            "docs\\05.operations\\guides\\guide.md",
        ):
            with self.subTest(target=target):
                findings = self._findings(
                    {
                        ".agents/instructions.json": json.dumps(
                            {"developer_instructions": "Follow " + target}
                        )
                    }
                )
                self.assertEqual(1, len(findings), findings)
        self.assertEqual(
            [],
            self._findings(
                {
                    ".agents/instructions.json": json.dumps(
                        {
                            "developer_instructions": "Browse docs%2F05.operations%2FREADME.md"
                        }
                    )
                }
            ),
        )

    def test_same_repo_url_with_slash_ref_is_reported(self) -> None:
        findings = self._findings(
            {
                ".agents/blob.md": (
                    "[guide](https://github.com/buenhyden/Project-Template/"
                    "blob/feature/docs-pass/docs/05.operations/guides/guide.md)\n"
                )
            }
        )
        self.assertEqual(len(findings), 1, findings)

    def test_unreadable_input_reports_a_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            path = root / ".agents/bad.md"
            path.parent.mkdir()
            path.write_bytes(b"\xff")
            findings = docs_links.docs_stage_link_findings(
                root=root, scan_roots=(".agents",)
            )
        self.assertEqual(len(findings), 1, findings)
        self.assertIn(".agents/bad.md", findings[0])

    def test_fixture_json_is_not_runtime_authority_but_test_source_is_checked(
        self,
    ) -> None:
        destination = "docs/05.operations/guides/guide.md"
        fixture = "tests/template_contract/fixtures/document-contracts/registry-v3.json"
        source = "tests/template_contract/documents/example.json"
        findings = self._findings(
            {
                fixture: f'{{"target": "{destination}"}}',
                source: f'{{"target": "{destination}"}}',
            },
            scan_roots=("tests",),
        )
        self.assertEqual(1, len(findings), findings)
        self.assertIn(source, findings[0])

    def test_exact_manifest_machine_inputs_are_allowed_but_siblings_are_not(
        self,
    ) -> None:
        import json

        common_path = ".agents/roles/role-projections.json"
        native_path = ".claude/role-projections.json"
        common = {
            "$schema": "../../docs/99.templates/contracts/provider-role-projections.schema.json",
        }
        native = {
            "$schema": "../docs/99.templates/contracts/claude-role-projections.schema.json",
            "templates": {
                "role": "docs/99.templates/templates/runtime/claude-agent.template.md",
                "skill": "docs/99.templates/templates/runtime/claude-skill.template.md",
            },
        }
        renderer = (ROOT / "scripts/harness/render-provider-projections.py").read_text()
        inputs = {
            common_path: json.dumps(common),
            native_path: json.dumps(native),
            "docs/99.templates/contracts/claude-role-projections.schema.json": "{}\n",
            "scripts/harness/render-provider-projections.py": renderer,
        }
        self.assertEqual([], self._findings(inputs, scan_roots=(".agents", ".claude")))

        forged = {**native, "extra": native["templates"]["role"]}
        bad = self._findings(
            {**inputs, native_path: json.dumps(forged)},
            scan_roots=(".agents", ".claude"),
        )
        self.assertEqual(1, len(bad), bad)

        absent_consumer = self._findings(
            {common_path: json.dumps(common), native_path: json.dumps(native)},
            scan_roots=(".agents", ".claude"),
        )
        self.assertTrue(absent_consumer, absent_consumer)

        sibling = dict(common)
        sibling["$schema"] = (
            "../../docs/99.templates/contracts/provider-role-projections-sibling.schema.json"
        )
        sibling_findings = self._findings(
            {
                **inputs,
                common_path: json.dumps(sibling),
                "docs/99.templates/contracts/provider-role-projections-sibling.schema.json": "{}\n",
            },
            scan_roots=(".agents", ".claude"),
        )
        self.assertTrue(sibling_findings, sibling_findings)

    def test_labeler_glob_is_allowed_only_in_its_real_consumer_field(self) -> None:
        workflow = (ROOT / ".github/workflows/labeler.yml").read_text()
        labeler = (
            "template:\n"
            "  - changed-files:\n"
            "      - any-glob-to-any-file: 'docs/99.templates/**'\n"
        )
        files = {
            ".github/labeler.yml": labeler,
            ".github/workflows/labeler.yml": workflow,
        }
        self.assertEqual(
            self._findings(files, scan_roots=(".github",)),
            [],
        )
        bad = self._findings(
            {
                **files,
                ".github/labeler.yml": (
                    labeler
                    + "description: docs/99.templates/templates/runtime/claude-agent.template.md\n"
                ),
            },
            scan_roots=(".github",),
        )
        self.assertEqual(len(bad), 1, bad)

    def test_malformed_yaml_diagnostic_does_not_echo_source_value(self) -> None:
        marker = "PRIVATE_MARKER_FOR_TEST"
        findings = self._findings(
            {".github/broken.yml": f"field: [{marker}\n"},
            scan_roots=(".github",),
        )
        self.assertEqual(len(findings), 1, findings)
        self.assertIn(".github/broken.yml", findings[0])
        self.assertNotIn(marker, findings[0])

    def test_malformed_manifest_reports_a_diagnostic(self) -> None:
        findings = self._findings(
            {".agents/roles/role-projections.json": "{broken"},
            scan_roots=(".agents",),
        )
        self.assertTrue(findings, findings)
        self.assertIn("role-projections.json", findings[0])


class WorkspaceDocsLinkDirectionTests(unittest.TestCase):
    """The tracked tree carries no outbound link into a numbered stage."""


if __name__ == "__main__":
    unittest.main()
