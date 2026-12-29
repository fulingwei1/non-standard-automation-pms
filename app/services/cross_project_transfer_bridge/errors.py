# -*- coding: utf-8 -*-
"""桥接模块业务异常。"""


class BridgeError(Exception):
    """可映射为 HTTP 的业务错误。"""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class InsufficientHoldingError(BridgeError):
    def __init__(self, message: str):
        super().__init__(message, status_code=409)


class IdempotentReplay(Exception):
    """幂等命中，携带已有结果。"""

    def __init__(self, payload):
        super().__init__("idempotent replay")
        self.payload = payload
