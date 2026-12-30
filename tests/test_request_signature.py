# -*- coding: utf-8 -*-
"""
请求签名验证器测试
"""

import base64
import hashlib
import hmac
import time
from unittest.mock import Mock

import pytest
from fastapi import HTTPException, Request

from app.core.request_signature import RequestSignatureVerifier


def _create_mock_request(method: str, path: str, query: str = "") -> Request:
    """创建模拟的 Request 对象。"""
    mock_request = Mock(spec=Request)
    mock_request.method = method
    mock_url = Mock()
    mock_url.path = path
    mock_url.query = query
    mock_request.url = mock_url
    return mock_request


class TestRequestSignatureVerifier:
    """请求签名验证器测试"""

    def test_compute_signature(self):
        """测试签名计算"""
        method = "POST"
        path = "/api/v1/test"
        timestamp = "1234567890000"
        body = b'{"test": "data"}'
        secret = "test_secret"

        body_hash = hashlib.sha256(body).hexdigest()
        signature_string = f"{method}\n{path}\n{timestamp}\n{body_hash}"
        expected_sig = base64.b64encode(
            hmac.new(secret.encode(), signature_string.encode(), hashlib.sha256).digest()
        ).decode()

        result = RequestSignatureVerifier.compute_signature(method, path, timestamp, body, secret)
        assert result == expected_sig

    def test_verify_signature_valid(self):
        """测试有效签名验证"""
        method = "POST"
        path = "/api/v1/test"
        timestamp = str(int(time.time() * 1000))
        body = b'{"test": "data"}'
        secret = "test_secret"

        signature = RequestSignatureVerifier.compute_signature(method, path, timestamp, body, secret)
        request = _create_mock_request(method, path)

        result = RequestSignatureVerifier.verify_signature(
            request, signature, timestamp, body, secret
        )
        assert result is True

    def test_verify_signature_invalid(self):
        """测试无效签名验证"""
        method = "POST"
        path = "/api/v1/test"
        timestamp = str(int(time.time() * 1000))
        body = b'{"test": "data"}'
        secret = "test_secret"
        request = _create_mock_request(method, path)

        with pytest.raises(HTTPException) as exc_info:
            RequestSignatureVerifier.verify_signature(
                request, "invalid_signature", timestamp, body, secret
            )
        assert exc_info.value.status_code == 401

    def test_verify_signature_expired(self):
        """测试过期签名验证"""
        method = "POST"
        path = "/api/v1/test"
        timestamp = str(int((time.time() - 400) * 1000))
        body = b'{"test": "data"}'
        secret = "test_secret"

        signature = RequestSignatureVerifier.compute_signature(method, path, timestamp, body, secret)
        request = _create_mock_request(method, path)

        with pytest.raises(HTTPException) as exc_info:
            RequestSignatureVerifier.verify_signature(
                request, signature, timestamp, body, secret
            )
        assert exc_info.value.status_code == 401
        assert "expired" in str(exc_info.value.detail).lower()

    def test_compute_body_hash(self):
        """测试 body 哈希：现行实现内联 SHA256，签名随 body 变化"""
        method = "POST"
        path = "/api/v1/test"
        timestamp = "1234567890000"
        secret = "test_secret"
        body = b'{"key": "value"}'

        body_hash = hashlib.sha256(body).hexdigest()
        signature_string = f"{method}\n{path}\n{timestamp}\n{body_hash}"
        expected_sig = base64.b64encode(
            hmac.new(secret.encode(), signature_string.encode(), hashlib.sha256).digest()
        ).decode()

        result = RequestSignatureVerifier.compute_signature(method, path, timestamp, body, secret)
        assert result == expected_sig

    def test_compute_body_hash_empty(self):
        """测试空 body 哈希：空字节的 SHA256 参与签名"""
        method = "POST"
        path = "/api/v1/test"
        timestamp = "1234567890000"
        secret = "test_secret"
        body = b""

        body_hash = hashlib.sha256(body).hexdigest()
        signature_string = f"{method}\n{path}\n{timestamp}\n{body_hash}"
        expected_sig = base64.b64encode(
            hmac.new(secret.encode(), signature_string.encode(), hashlib.sha256).digest()
        ).decode()

        result = RequestSignatureVerifier.compute_signature(method, path, timestamp, body, secret)
        assert result == expected_sig
