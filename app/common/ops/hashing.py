# -*- coding: utf-8 -*-
"""SHA-256 与链式哈希工具。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, Optional


GENESIS_HASH = "0" * 64


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def chain_hash(prev_hash: str, payload: str) -> str:
    """逐条链式哈希：H_n = SHA256(H_{n-1} || payload)。"""
    return sha256_text(f"{prev_hash}|{payload}")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_jsonl_gz_lines(path: Path) -> Iterable[str]:
    import gzip

    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            text = line.strip()
            if text:
                yield text


def verify_file_checksum(path: Path, expected_sha256: str) -> bool:
    return sha256_file(path) == expected_sha256.lower()


def optional_env(name: str, default: Optional[str] = None) -> Optional[str]:
    import os

    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value
