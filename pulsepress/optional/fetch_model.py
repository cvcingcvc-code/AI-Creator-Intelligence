"""Optional manual download of a pinned, data-only BGE package and its licenses."""

import argparse
import base64
import hashlib
import io
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from bge_files import EXPECTED, read_file

URL = "https://registry.npmjs.org/@lemoncat7/dsh-companions-bge-small-zh/-/dsh-companions-bge-small-zh-1.0.0.tgz"
DIGEST = "eP8YLZQKd9cWGXOq9EKVXyWJdQ+V1wHw+lhYXcr3vs5rFDLH3vGkzISGzdP5IMaZEtpMFhJvxKYxuwHJxwxegg=="
NOTICE = ("model-manifest.json", "LICENSE", "LICENSE-APACHE-2.0", "NOTICE")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def install(raw, directory: Path):
    if hashlib.sha512(raw).digest() != base64.b64decode(DIGEST):
        raise ValueError("模型包 SHA-512 校验失败")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / "checked"
        stage.mkdir()
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            for name in [*EXPECTED, *NOTICE]:
                member = archive.getmember("package/" + name)
                if not member.isfile() or member.size > EXPECTED.get(name, (100000,))[0]:
                    raise ValueError(f"模型包文件异常 {name}")
                with archive.extractfile(member) as stream:
                    (stage / name).write_bytes(stream.read())
        for name in EXPECTED:
            read_file(stage, name)
        if directory.exists() or directory.is_symlink():
            raise FileExistsError("目标目录已存在，请改用新的目录")
        stage.rename(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True, help="新的模型目录")
    args = parser.parse_args()
    if args.dir.is_symlink() or args.dir.exists():
        parser.error("目标目录已存在。如已下载，请直接启动服务，启动时会复核文件。")
    print("正在获取 BAAI/bge-small-zh-v1.5 的 Xenova 量化转换和许可说明")
    with urllib.request.build_opener(NoRedirect).open(URL, timeout=60) as response:
        install(response.read(26_000_000), args.dir)
    print("模型包、ONNX 权重和分词器校验通过", args.dir)


if __name__ == "__main__":
    main()
