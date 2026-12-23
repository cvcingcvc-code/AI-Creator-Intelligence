"""Offline metadata doubles. No release downloads, packaging commands or platform writes."""

import unittest
from unittest.mock import Mock

import distribution_evidence as packages
from webread import ReadError

SPEC = dict(name="Ollama", kind="github", version="v1.2.3")
BREW = 'url "https://github.com/ollama/ollama.git",\n tag: "v1.2.3",\n'
CONDA = """context:
  name: ollama
  version: "1.2.1"
package:
  name: ${{ name|lower }}
  version: ${{ version }}
source:
  url: https://github.com/ollama/ollama/archive/refs/tags/v${{ version }}.tar.gz
"""
WIN = """PackageIdentifier: Ollama.Ollama
PackageVersion: 1.2.3
Installers:
- Architecture: x64
  InstallerUrl: https://github.com/ollama/ollama/releases/download/v1.2.3/OllamaSetup.exe
ManifestType: installer
"""


class CrossChecks(unittest.TestCase):
    def test_different_versions_are_not_false_claims(self):
        read = Mock(side_effect=[BREW.encode(), CONDA.encode(), WIN.encode()])
        rows = packages.records(SPEC, read)
        self.assertEqual([v["owner"] for v in rows], ["Homebrew", "conda-forge", "WinGet"])
        self.assertEqual([v["alignment"] for v in rows], ["一致", "版本不同", "一致"])
        self.assertEqual([v["verified"] for v in rows], [True, False, True])
        self.assertIn("版本对照", packages.describe(rows))
        self.assertEqual(rows[1]["version"], "1.2.1")
        for args in read.call_args_list:
            self.assertEqual(args.kwargs["limit"], 160000)
            self.assertTrue(args.args[0].startswith("https://raw.githubusercontent.com/"))
            self.assertNotIn("exe", args.args[0])
            self.assertNotIn("tar.gz", args.args[0])

    def test_registry_and_source_must_agree(self):
        for manifest, text, wrong in zip(
            packages.requests_for(SPEC),
            [BREW, CONDA, WIN],
            ["ollama/changed", "other/repo", "unrelated/product"],
            strict=True,
        ):
            for body in [
                text.replace("ollama/ollama", wrong),
                "unrelated project v1.2.3",
                "",
                text.replace("https://", "http://"),
            ]:
                item = packages.compare(manifest, Mock(return_value=body.encode()))
                self.assertFalse(item["verified"])
                self.assertEqual(item["alignment"], "未核到")
        win = list(packages.requests_for(SPEC))[-1]
        self.assertIsNone(packages.winget(win, WIN.replace("Ollama.Ollama", "Ollama.Test")))
        self.assertIsNone(packages.winget(win, WIN + "\nInstallerUrl: https://example.org/test"))
        self.assertIsNone(packages.winget(win, WIN + "\nPackageIdentifier: Ollama.Ollama"))

    def test_refuses_ambiguous_refs_and_shared_host_cooldown(self):
        for change in (
            dict(kind="custom"),
            dict(name="Unknown"),
            dict(version="../../invalid"),
            dict(version="1.0?x"),
            dict(version="v0/alpha"),
            dict(version=""),
            dict(name="OpenAI Codex", version="preview"),
        ):
            read = Mock()
            self.assertEqual(packages.records(SPEC | change, read), [])
            read.assert_not_called()
        read = Mock(side_effect=ReadError("rate_limit", "HTTP 429"))
        rows = packages.records(SPEC, read)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["alignment"], "未核到")
        read.assert_called_once()
        ref = SPEC | dict(name="OpenAI Codex", version="rust-v2.3.4-alpha.8")
        self.assertEqual([r.owner for r in packages.requests_for(ref)], ["Homebrew"])

    def test_conda_pyproject_mapping_and_package_archive(self):
        spec = SPEC | dict(name="Transformers · PyPI", kind="pypi", version="1.2.1")
        recipe = CONDA.replace("ollama", "transformers").replace(
            "github.com/transformers/transformers/archive/refs/tags/v",
            "pypi.org/packages/source/${{ name[0] }}/${{ name }}/${{ name }}-",
        )
        task = next(packages.requests_for(spec))
        self.assertEqual(packages.conda(task, recipe), "1.2.1")
        self.assertIsNone(
            packages.conda(task, recipe.replace("name: transformers", "name: transformers-client"))
        )
        self.assertIsNone(packages.conda(task, recipe.replace("${{ name[0] }}", "<template>")))
        text = """{% set name = "replicate" %}
{% set version = "1.2.3" %}
package:
  name: {{ name|lower }}
  version: {{ version }}
source:
  url: https://pypi.org/packages/source/{{ name[0] }}/{{ name }}/replicate-{{ version }}.tar.gz
"""
        item = next(packages.requests_for(SPEC | dict(name="Replicate SDK", kind="pypi")))
        self.assertEqual(packages.conda(item, text), "1.2.3")
