# -*- coding: utf-8 -*-
"""在线拉取的 HTTP 传输层：地址校验、超时与响应大小限制。"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import socket
from typing import Any, Optional
from urllib.parse import urlsplit

import httpx

TIMEOUT_SECONDS = 15.0
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
# 测试可注入 httpx.MockTransport，保证不访问外网
TRANSPORT_OVERRIDE: Optional[httpx.BaseTransport] = None

# 云厂商元数据地址（链路本地地址之外）
_BLOCKED_IPS = {ipaddress.ip_address("100.100.100.200"), ipaddress.ip_address("fd00:ec2::254")}


class _RedactQuerySecrets(logging.Filter):
    """httpx 会在 INFO 日志中记录完整 URL，隐去查询串里的密钥。"""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = re.sub(r"(clientsecret=)[^&\s\"]*", r"\1****", message, flags=re.I)
        if redacted != message:
            record.msg, record.args = redacted, ()
        return True


logging.getLogger("httpx").addFilter(_RedactQuerySecrets())


class ConnectorError(ValueError):
    """在线连接或拉取失败，消息可直接展示给用户。"""


def validate_base_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConnectorError("API 地址必须是 http:// 或 https:// 开头的有效地址")
    if parts.username or parts.password:
        raise ConnectorError("API 地址中不能包含账号密码，请填写到凭证字段")
    if parts.query or parts.fragment:
        raise ConnectorError("API 地址不能包含查询参数或锚点")
    try:
        parts.port
    except ValueError as exc:
        raise ConnectorError("API 地址端口无效") from exc
    return url.strip().rstrip("/")


def _allowed_hosts() -> set:
    raw = os.getenv("ERP_CONNECTOR_ALLOWED_HOSTS", "")
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def _is_blocked(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # ERP 常部署在企业内网，放行私网地址；拦截回环、链路本地与元数据地址
    return (
        ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_unspecified or ip.is_reserved or ip in _BLOCKED_IPS
    )


def check_host(url: str) -> None:
    host = (urlsplit(url).hostname or "").lower()
    allowed = _allowed_hosts()
    if allowed and host not in allowed:
        raise ConnectorError("API 地址不在 ERP_CONNECTOR_ALLOWED_HOSTS 白名单内")
    if host in allowed or TRANSPORT_OVERRIDE is not None:
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError) as exc:
        raise ConnectorError("无法解析 API 地址的主机名") from exc
    if any(_is_blocked(info[4][0]) for info in infos):
        raise ConnectorError("API 地址指向受限的本机或元数据地址")


class HttpSession:
    """单次拉取使用的会话，保留登录 Cookie。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = validate_base_url(base_url)
        check_host(self.base_url)
        self._client = httpx.Client(
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,
            transport=TRANSPORT_OVERRIDE,
        )

    def __enter__(self) -> "HttpSession":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self._client.close()

    def request_json(self, method: str, path: str = "", **kwargs: Any) -> Any:
        body = self._read(method, f"{self.base_url}{path}", **kwargs)
        try:
            return json.loads(body.decode("utf-8-sig"))
        except (ValueError, RecursionError) as exc:
            raise ConnectorError("ERP 返回内容不是有效的 JSON") from exc

    def _read(self, method: str, url: str, **kwargs: Any) -> bytes:
        try:
            with self._client.stream(method, url, **kwargs) as response:
                if response.status_code >= 300:
                    raise ConnectorError(f"ERP 接口返回 HTTP {response.status_code}")
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_RESPONSE_BYTES:
                        raise ConnectorError("ERP 返回数据过大，请缩小会计期间范围")
                    chunks.append(chunk)
                return b"".join(chunks)
        except httpx.TimeoutException as exc:
            raise ConnectorError("连接 ERP 超时") from exc
        except (httpx.HTTPError, httpx.InvalidURL, UnicodeError) as exc:
            # 异常原文可能带有含密钥的查询串，不向外透出
            raise ConnectorError(f"连接 ERP 失败（{type(exc).__name__}）") from exc
