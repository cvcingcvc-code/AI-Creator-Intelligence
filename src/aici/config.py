"""配置与路径守卫。

所有路径必须落在非系统盘（默认 F:\\AI-Creator-Intelligence）。
本模块不修改全局环境变量，只读取/校验。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

DEFAULT_ROOT = Path(r"F:\AI-Creator-Intelligence")

# 允许的根盘符（C 盘一律拒绝）
ALLOWED_DRIVES = {"D:", "E:", "F:"}


def project_root() -> Path:
    env = os.environ.get("AICI_ROOT")
    root = Path(env) if env else DEFAULT_ROOT
    return root.resolve()


def is_non_system(path: Path) -> bool:
    drive = path.drive.upper()
    return drive in ALLOWED_DRIVES


class CJailError(RuntimeError):
    pass


def assert_writable_target(path: Path) -> Path:
    """写入前守卫：目标必须在非系统盘且位于项目根内。"""
    p = Path(path).resolve()
    if not is_non_system(p):
        raise CJailError(f"拒绝写入系统盘/未知盘: {p}")
    root = project_root()
    try:
        p.relative_to(root)
    except ValueError:
        raise CJailError(f"拒绝写入项目根之外: {p}")
    return p


def p(*parts: str) -> Path:
    return project_root().joinpath(*parts)


def ensure_dirs() -> None:
    for sub in (
        "research", "knowledge", "experiments", "topics", "drafts/x",
        "drafts/xiaohongshu", "visuals", "engagement", "published",
        "analytics", "reports", "strategy", "logs", "config",
        ".cache/tmp", ".cache/pip", ".cache/uv", ".cache/npm",
        ".cache/hf", ".cache/torch",
    ):
        p(sub).mkdir(parents=True, exist_ok=True)


def apply_cache_env() -> dict[str, str]:
    """把缓存类环境变量指向项目 .cache（仅当前进程）。"""
    root = project_root()
    mapping = {
        "TMP": root / ".cache/tmp",
        "TEMP": root / ".cache/tmp",
        "TMPDIR": root / ".cache/tmp",
        "PIP_CACHE_DIR": root / ".cache/pip",
        "UV_CACHE_DIR": root / ".cache/uv",
        "npm_config_cache": root / ".cache/npm",
        "HF_HOME": root / ".cache/hf",
        "HF_HUB_CACHE": root / ".cache/hf/hub",
        "HF_DATASETS_CACHE": root / ".cache/hf/datasets",
        "TORCH_HOME": root / ".cache/torch",
        "XDG_CACHE_HOME": root / ".cache/xdg",
        "PLAYWRIGHT_BROWSERS_PATH": root / ".cache/playwright",
    }
    applied = {}
    for k, v in mapping.items():
        Path(v).mkdir(parents=True, exist_ok=True)
        os.environ[k] = str(v)
        applied[k] = str(v)
    return applied


def load_dotenv() -> None:
    """极简 .env 读取（key=value），仅写入 os.environ。"""
    envf = project_root() / ".env"
    if not envf.exists():
        return
    for line in envf.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        os.environ.setdefault(k, v)


if __name__ == "__main__":
    print(f"root={project_root()} non_system={is_non_system(project_root())}")
    sys.exit(0 if is_non_system(project_root()) else 1)
