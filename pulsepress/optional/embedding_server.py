"""Optional loopback-only BGE embedding endpoint. Supply your own verified ONNX files."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import onnxruntime as ort
import uvicorn
from bge_files import MODEL, read_file
from fastapi import FastAPI, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from tokenizers import Tokenizer


class Encoder:
    def __init__(self, directory: Path):
        self.tokenizer = Tokenizer.from_str(read_file(directory, "tokenizer.json").decode("utf-8"))
        self.tokenizer.enable_truncation(max_length=512)
        session = ort.SessionOptions()
        session.intra_op_num_threads = 2
        session.inter_op_num_threads = 1
        self.infer = ort.InferenceSession(
            read_file(directory, "model.onnx"), sess_options=session, providers=["CPUExecutionProvider"]
        )

    def encode(self, content):
        tokens = self.tokenizer.encode(content)
        values = {
            "input_ids": tokens.ids,
            "attention_mask": tokens.attention_mask,
            "token_type_ids": tokens.type_ids,
        }
        feed = {k: np.asarray([v], dtype=np.int64) for k, v in values.items()}
        outputs = self.infer.run(["last_hidden_state"], feed)
        vector = outputs[0][0, 0, :]
        return (vector / np.linalg.norm(vector)).tolist(), len(tokens.ids)


class Payload(BaseModel, extra="forbid"):
    model: str
    input: str = Field(min_length=1, max_length=8000)


def create(encoder, port):
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware("http")
    async def loopback(request: Request, call_next):
        if request.headers.get("host") not in (
            f"127.0.0.1:{port}",
            f"localhost:{port}",
        ) or request.headers.get("origin"):
            return Response(status_code=403)
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if len(size) > 6 or not size.isascii() or not size.isdigit() or not 0 < int(size) < 50000:
                return Response(status_code=413)
        return await call_next(request)

    @api.get("/v1/models")
    def listing():
        return {"object": "list", "data": [{"id": MODEL, "object": "model"}]}

    @api.post("/v1/embeddings")
    def embed(body: Payload):
        if body.model != MODEL:
            return Response(status_code=404)
        vector, total = encoder.encode(body.input)
        return {
            "object": "list",
            "model": MODEL,
            "data": [{"object": "embedding", "embedding": vector, "index": 0}],
            "usage": {"prompt_tokens": total, "total_tokens": total},
        }

    return api


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18787)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("端口范围为 1024 至 65535")
    uvicorn.run(
        create(Encoder(args.dir), args.port),
        host="127.0.0.1",
        port=args.port,
        access_log=False,
        limit_concurrency=8,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
