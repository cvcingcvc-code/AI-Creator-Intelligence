"""Explicit offline validation of the optional model and local API. No PulsePress DB or network."""

import argparse
import math
import tempfile
from pathlib import Path

from bge_files import MODEL
from embedding_server import Encoder, create
from fastapi.testclient import TestClient
from fetch_model import install


def check(directory):
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "bad"
        try:
            install(b"invalid archive", bad)
        except ValueError:
            assert not bad.exists()
        else:
            raise AssertionError("损坏的模型包应被拒绝")
    api = create(Encoder(directory), 18787)
    with TestClient(api, base_url="http://127.0.0.1:18787") as cli:
        assert cli.get("/v1/models").json()["data"][0]["id"] == MODEL
        for headers in ({"Host": "other.example"}, {"Origin": "https://other.example"}):
            assert cli.get("/v1/models", headers=headers).status_code == 403

        def embed(text):
            data = cli.post("/v1/embeddings", json=dict(input=text, model=MODEL)).json()
            result = data["data"][0]["embedding"]
            assert len(result) == 512 and abs(math.hypot(*result) - 1) < 0.00001
            assert 1 <= data["usage"]["total_tokens"] <= 512
            return result

        q = embed("怎么把会议录音转成文字")
        a = embed("语音识别能生成字幕")
        b = embed("服务器显存不够放下整个模型")
        assert sum(i * j for i, j in zip(q, a, strict=True)) > sum(i * j for i, j in zip(q, b, strict=True))
        embed("技术" * 1024)
        for payload, status in (
            (dict(input="x", model="unknown"), 404),
            (dict(input="x" * 9000, model=MODEL), 422),
            (dict(input="a" * 50000, model=MODEL), 413),
        ):
            assert cli.post("/v1/embeddings", json=payload).status_code == status
        print("PASS · 512 维归一化向量、中文匹配、长度限制、地址和文件校验")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True)
    check(parser.parse_args().dir)
