# -*- coding: utf-8 -*-
"""产能负荷闭环错误。"""


class CapacityLoadError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class IdempotentReplay(Exception):
    def __init__(self, payload: dict):
        self.payload = payload
        super().__init__("idempotent replay")
