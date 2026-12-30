# -*- coding: utf-8 -*-
"""ERP 连接器凭证加解密。

配置了 DATA_ENCRYPTION_KEY 时复用平台 AES-256-GCM；否则由 SECRET_KEY 派生密钥，
保证未配置独立密钥的环境也能正常启动并持久保存凭证。
"""

import base64
import os
from functools import lru_cache
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings

MASK = "********"
_AES = "aes:"
_FERNET = "fernet:"


class CredentialError(ValueError):
    pass


@lru_cache(maxsize=1)
def _fernet(secret: str) -> Fernet:
    key = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"erp-connector-credentials"
    ).derive(secret.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(key))


def _aes():
    if not os.getenv("DATA_ENCRYPTION_KEY"):
        raise CredentialError("缺少 DATA_ENCRYPTION_KEY，无法读取已保存的凭证")
    from app.core.encryption import DataEncryption

    try:
        return DataEncryption()
    except (ValueError, TypeError) as exc:
        raise CredentialError("DATA_ENCRYPTION_KEY 配置无效") from exc


def encrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    if os.getenv("DATA_ENCRYPTION_KEY"):
        return _AES + _aes().encrypt(value)
    return _FERNET + _fernet(settings.SECRET_KEY).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        if value.startswith(_FERNET):
            return _fernet(settings.SECRET_KEY).decrypt(value[len(_FERNET):].encode("ascii")).decode("utf-8")
        if value.startswith(_AES):
            plain = _aes().decrypt(value[len(_AES):])
            if plain != "[解密失败]":
                return plain
    except CredentialError:
        raise
    except (InvalidToken, InvalidTag, ValueError) as exc:
        raise CredentialError("凭证解密失败，请重新填写密钥") from exc
    raise CredentialError("凭证解密失败，请重新填写密钥")


def masked(value: Optional[str]) -> str:
    """对外只返回固定掩码，不暴露任何明文片段。"""
    return MASK if value else ""
