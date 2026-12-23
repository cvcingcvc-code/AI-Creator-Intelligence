"""Cross-check a named software release in public distribution metadata.

This module never imports a recipe, executes a template, downloads a binary or follows
an installer URL. A manifest records the publisher's version choice, not a safety,
functionality or performance assessment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from catalog import PRODUCT_NAMES, RAW, REPOS
from webread import ReadError

# Allow only projects for which both a package mapping and an upstream match are known.
BREW = {
    "Ollama": "ollama",
    "MLX": "mlx",
    "llama.cpp": "llama.cpp",
    "Gemini CLI": "gemini-cli",
    "Weaviate": "weaviate",
    "OpenAI Codex": "codex",
    "Claude Code": "claude-code",
}
CONDA = {
    "OpenAI Python": "openai",
    "Transformers": "transformers",
    "LlamaIndex": "llama-index",
    "vLLM": "vllm",
    "Ollama": "ollama",
    "MLX": "mlx",
    "MLflow": "mlflow",
    "ONNX Runtime": "onnxruntime",
    "Mistral AI SDK": "mistralai",
    "Groq SDK": "groq",
    "Cohere SDK": "cohere",
    "Replicate SDK": "replicate",
    "Together SDK": "together",
    "ElevenLabs SDK": "elevenlabs",
    "BentoML": "bentoml",
}
WIN = {"Ollama": "Ollama.Ollama", "OpenAI Codex": "OpenAI.Codex"}
VERSION = r"[0-9][0-9A-Za-z._+-]{0,60}"
UPSTREAM = {
    "openai": "openai/openai-python",
    "mlflow": "mlflow/mlflow",
    "onnxruntime": "microsoft/onnxruntime",
    "ollama": "ollama/ollama",
    "mlx": "ml-explore/mlx",
}


@dataclass(frozen=True)
class Manifest:
    owner: str
    package: str
    url: str
    project: str
    expected: str

    @property
    def name(self):
        return self.owner + " · " + self.package


def requests_for(ref):
    name = ref.get("name")
    project = PRODUCT_NAMES.get(name, name)
    tag = ref.get("version") or ""
    if not isinstance(tag, str) or ref.get("kind") not in ("atom", "github", "pypi", "npm"):
        return
    if project == "OpenAI Codex":
        if not tag.startswith("rust-v"):
            return
        version = tag.removeprefix("rust-v")
    elif project == "llama.cpp":
        version = tag
    else:
        version = tag.removeprefix("v")
    if not re.fullmatch(VERSION, version) and not (
        project == "llama.cpp" and re.fullmatch("b[0-9]+", version)
    ):
        return
    if ".." in version:
        return
    if pkg := BREW.get(project):
        location = (
            "homebrew-cask/HEAD/Casks" if pkg in ("claude-code", "codex") else "homebrew-core/HEAD/Formula"
        )
        yield Manifest("Homebrew", pkg, f"{RAW}Homebrew/{location}/{pkg[0]}/{pkg}.rb", project, version)
    if pkg := CONDA.get(project):
        recipe = "meta.yaml" if pkg in ("replicate", "mlflow") else "recipe.yaml"
        yield Manifest(
            "conda-forge", pkg, f"{RAW}conda-forge/{pkg}-feedstock/main/recipe/{recipe}", project, version
        )
    if (pkg := WIN.get(project)) and re.fullmatch(r"\d+\.\d+\.\d+", version):
        base = f"{RAW}microsoft/winget-pkgs/master/manifests/{pkg[0].lower()}/{pkg.replace('.', '/')}"
        yield Manifest("WinGet", pkg, f"{base}/{version}/{pkg}.installer.yaml", project, version)


def brew(item, text):
    # The stable version and its canonical source must both appear in the main stanza.
    head = text[:4200].split("\n  livecheck")[0].split("\n  resource ")[0]
    head = "\n".join(line for line in head.splitlines() if not line.lstrip().startswith("#"))
    if item.package in ("codex", "claude-code"):
        prefix = (
            "https://github.com/openai/codex/releases/download/rust-v#{version}/"
            if item.package == "codex"
            else "https://downloads.claude.ai/claude-code-releases/#{version}/"
        )
        if not re.search(r'(?m)^\s*url "' + re.escape(prefix), head):
            return None
        m = re.search(r'(?m)^\s*version "(' + VERSION + r')"', head)
    elif item.package == "gemini-cli":
        m = re.search(
            r'(?m)^\s*url "https://registry\.npmjs\.org/@google/gemini-cli/-/gemini-cli-('
            + VERSION
            + r')\.tgz"',
            head,
        )
    else:
        repo = re.escape(REPOS[item.project])
        m = re.search(r'(?m)^\s*url "https://github.com/' + repo + r'\.git",\s*tag:\s*"([\w.-]+)"', head)
        if not m:
            m = re.search(
                r'(?m)^\s*url "https://github.com/' + repo + r'/archive/refs/tags/([\w.-]+)\.tar\.gz"', head
            )
    return m[1].removeprefix("v") if m else None


def conda(item, text):
    # Extract simple constants and allow exactly three known literal substitutions.
    # A changed syntax or a source for a different distribution yields no match.
    before, sep, source = text[:20000].partition("\nsource:")
    if not sep:
        return None
    pkg = item.package
    v = re.search(
        r"""(?m)^\s*(?:version:\s*|\{%\s*set version\s*=\s*)["']?("""
        + VERSION
        + r""")["']?\s*(?:%\})?\s*(?:#[^\n]*)?$""",
        before,
    )
    name = re.search(
        r"""(?m)^\s*(?:name:\s*|\{%\s*set name\s*=\s*)["']?([a-z0-9_-]+)["']?\s*(?:%\})?\s*$""", before
    )
    if not v or not name or name[1] not in (pkg, pkg + "-split"):
        return None
    source = source.split("\nbuild:")[0]
    m = re.search(r"(?m)^\s*(?:-\s*)?url:\s*(https://[^\n]+)", source)
    if not m:
        return None
    url = m[1].strip()
    for key, value in (("version", v[1]), ("name", pkg), ("name[0]", pkg[0])):
        url = re.sub(r"\$?\{\{\s*" + re.escape(key) + r"\s*\}\}", value, url)
    if pkg in UPSTREAM:
        prefix = "https://github.com/" + UPSTREAM[pkg] + "/archive/"
        if url in {
            prefix + path + "v" + v[1] + ext for path in ("refs/tags/", "") for ext in (".zip", ".tar.gz")
        }:
            return v[1]
        return None
    for origin in ("https://pypi.org", "https://files.pythonhosted.org"):
        if url in {
            f"{origin}/packages/source/{pkg[0]}/{pkg}/{label}-{v[1]}.tar.gz"
            for label in (pkg, pkg.replace("-", "_"))
        }:
            return v[1]
    return None


def winget(item, text):
    def field(label):
        values = re.findall(r"(?m)^" + label + r":[ \t]*([^\r\n]+)", text)
        return values[0].strip() if len(values) == 1 else None

    if field("PackageIdentifier") != item.package or field("ManifestType") != "installer":
        return None
    version = field("PackageVersion")
    if not version or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return None
    prefix = "rust-v" if item.project == "OpenAI Codex" else "v"
    base = f"https://github.com/{REPOS[item.project]}/releases/download/{prefix}{version}/"
    installers = re.findall(r"(?m)^[ \t-]*InstallerUrl:[ \t]*(\S+)", text)
    if not installers or any(
        not re.fullmatch(re.escape(base) + r"[a-zA-Z0-9_.-]+", url) for url in installers
    ):
        return None
    return version


def compare(item, read):
    report = dict(
        name=item.name,
        owner=item.owner,
        url=item.url,
        channel="下游发行记录",
        expected=item.expected,
        published=None,
        verified=False,
        alignment="未核到",
        excerpt="外部公开清单引用上游项目，只能比对版本。提交者可能来自项目方，不能据此认定功能、性能或安全性。",
    )
    try:
        raw = read(item.url, limit=160000)
        if len(raw) > 160000:
            return report | dict(status="清单过大，未参与对照")
        text = raw.decode("utf-8-sig")
        version = {"conda-forge": conda, "Homebrew": brew, "WinGet": winget}[item.owner](item, text)
        if not version:
            return report | dict(status="未能同时核到清单中的版本与对应上游地址")
        same = version == item.expected
        return report | dict(
            status=f"上游 {item.expected} · 清单 {version} · "
            + ("版本一致" if same else "版本不同，可能涉及打包节奏或历史版本"),
            verified=same,
            version=version,
            alignment="一致" if same else "版本不同",
        )
    except ReadError as exc:
        return report | dict(status="清单未读取 · " + str(exc), issue=exc.code)
    except (ValueError, TypeError, OSError, KeyError, AttributeError):
        return report | dict(status="未能识别清单，需手动核对")


def records(ref, read):
    rows = []
    for item in requests_for(ref):
        result = compare(item, read)
        rows.append(result)
        if result.get("issue") in {
            "proxy_denied",
            "rate_limit",
            "blocked",
            "tls",
            "address",
            "timeout",
            "network",
        }:
            break
    return rows


def describe(rows):
    verified = [it["owner"] for it in rows if it["alignment"] == "一致"]
    other = [it["owner"] for it in rows if it["alignment"] == "版本不同"]
    unknown = [it["owner"] for it in rows if it["alignment"] == "未核到"]
    bits = []
    if verified:
        bits.append("、".join(verified) + " 版本一致")
    if other:
        bits.append("、".join(other) + " 采用其他版本")
    if unknown:
        bits.append("、".join(unknown) + " 未核到")
    return "，".join(bits) + "。这些记录只支持版本对照，功能与效果待查。" if bits else ""
