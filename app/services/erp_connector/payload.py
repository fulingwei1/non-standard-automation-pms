# -*- coding: utf-8 -*-
"""离线载荷解析：CSV / Excel / JSON。"""

from __future__ import annotations

import base64
import binascii
import csv
import io
import json
import logging
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.erp_connector.constants import MAX_IMPORT_ROWS, MAX_ROW_BYTES
from app.services.erp_connector.parsing import dumps_payload

logger = logging.getLogger(__name__)

Row = Dict[str, Any]
ENVELOPE_KEYS = ("items", "data", "rows", "records", "result", "list")
_XLSX_MAGIC = b"PK\x03\x04"
_XLS_MAGIC = b"\xd0\xcf\x11\xe0"


def decode_upload(content_base64: str) -> bytes:
    if len(content_base64) > settings.MAX_UPLOAD_SIZE * 4 // 3 + 8:
        raise ValueError("上传文件超过大小限制")
    try:
        return base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("上传文件内容编码无效") from exc


def find_rows(data: Any) -> Optional[List[Any]]:
    """从常见响应信封中取出行列表。"""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return None
    lowered = {str(k).lower(): v for k, v in data.items()}
    for key in ENVELOPE_KEYS:
        found = find_rows(lowered.get(key))
        if found is not None:
            return found
    return None


def parse_payload(payload: Any) -> List[Row]:
    if isinstance(payload, (bytes, bytearray)):
        raw = bytes(payload)
        if raw.startswith((_XLSX_MAGIC, _XLS_MAGIC)):
            return _check_rows(_parse_excel(raw))
        payload = _decode_text(raw)
    if isinstance(payload, str):
        return _check_rows(_parse_text(payload))
    if isinstance(payload, (list, dict)):
        return _check_rows(_rows_from_json(payload))
    raise ValueError("不支持的导入数据格式")


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("文件编码无法识别，请使用 UTF-8 或 GBK 编码")


def _parse_text(text: str) -> List[Any]:
    if len(text) > settings.MAX_UPLOAD_SIZE:
        raise ValueError("导入内容超过大小限制")
    text = text.lstrip("\ufeff").strip()
    if not text:
        return []
    if text[0] in "[{":
        try:
            return _rows_from_json(json.loads(text))
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"JSON 解析失败: {exc}") from exc
    return _parse_csv(text)


def _rows_from_json(data: Any) -> List[Any]:
    rows = find_rows(data)
    if rows is not None:
        return rows
    if isinstance(data, dict):
        return [data]
    raise ValueError("JSON 顶层必须是数组或对象")


def _parse_csv(text: str) -> List[Row]:
    header = text.split("\n", 1)[0]
    delimiter = "\t" if header.count("\t") > header.count(",") else ","
    try:
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        rows = []
        for row in reader:
            # 多余列落在 None 键下，丢弃
            rows.append({k.strip(): v for k, v in row.items() if k and k.strip()})
            if len(rows) > MAX_IMPORT_ROWS:
                break
        return rows
    except csv.Error as exc:
        raise ValueError(f"CSV 解析失败: {exc}") from exc


def _parse_excel(raw: bytes) -> List[Row]:
    from app.services.import_export_engine import ImportExportEngine

    try:
        frame = ImportExportEngine.parse_excel(
            raw, dtype=str, keep_default_na=False, nrows=MAX_IMPORT_ROWS + 1
        )
    except Exception as exc:  # pandas/openpyxl 抛出的异常类型不固定
        logger.warning("ERP Excel 解析失败: %s", exc)
        raise ValueError("Excel 文件解析失败，请确认文件未损坏") from exc
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame.to_dict(orient="records")


def _check_rows(rows: List[Any]) -> List[Row]:
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(f"单批次最多导入 {MAX_IMPORT_ROWS} 行")
    checked = []
    for idx, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"第 {idx} 行不是对象结构")
        if len(dumps_payload(row).encode("utf-8")) > MAX_ROW_BYTES:
            raise ValueError(f"第 {idx} 行内容过长")
        checked.append(row)
    return checked
