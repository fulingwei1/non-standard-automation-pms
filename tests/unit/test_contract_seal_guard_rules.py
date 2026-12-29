# -*- coding: utf-8 -*-
"""合同用印守卫规则纯函数测试。"""

from decimal import Decimal

import pytest

from app.services.contract_seal_guard.rules import (
    decode_content,
    needs_gm_upgrade,
    sha256_bytes,
)


@pytest.mark.unit
def test_sha256_stable():
    assert sha256_bytes(b"abc") == sha256_bytes(b"abc")
    assert sha256_bytes(b"abc") != sha256_bytes(b"abd")


@pytest.mark.unit
def test_decode_content_text_and_base64():
    import base64

    raw = decode_content(content_text="hello")
    assert raw == b"hello"
    encoded = base64.b64encode(b"world").decode("ascii")
    assert decode_content(content_base64=encoded) == b"world"
    with pytest.raises(ValueError):
        decode_content()


@pytest.mark.unit
def test_needs_gm_upgrade_boundaries():
    assert needs_gm_upgrade(Decimal("499999.99"), Decimal("15"), False) is False
    assert needs_gm_upgrade(Decimal("500000"), Decimal("15"), False) is True
    assert needs_gm_upgrade(Decimal("1"), Decimal("14.9999"), False) is True
