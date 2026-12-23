"""Verified data files for the optional BGE server."""

import hashlib

MODEL = "bge-small-zh-v1.5"
# Xenova/bge-small-zh-v1.5, revision 75c43b069aac4d136ba6bc1122f995fedcfd2781
EXPECTED = {
    "model.onnx": (24010842, "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc"),
    "tokenizer.json": (439125, "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"),
}


def read_file(directory, filename):
    path = directory / filename
    size, checksum = EXPECTED[filename]
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"缺少文件或大小不符 {filename}")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError(f"校验不符 {filename}")
    return raw
