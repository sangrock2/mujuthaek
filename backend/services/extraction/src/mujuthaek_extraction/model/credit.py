"""계정 한도와 속도 제한을 구분하고 같은 워커의 유료 호출을 잠시 멈춥니다."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

BILLING_LIMIT_CODES = frozenset(
    {
        "credit_balance_exhausted",
        "insufficient_quota",
        "billing_not_active",
        "api_key_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "organization_spend_limit_exceeded",
        "organization_usage_limit_exceeded",
    }
)
PAUSE_SECONDS = 30 * 60


def credit_code(error: BaseException) -> str | None:
    """구조화된 오류 코드만 사용합니다. 일반적인 429나 요청 본문은 판정에 쓰지 않습니다."""
    body = getattr(error, "body", None)
    detail = body.get("error", body) if isinstance(body, dict) else {}
    for code in (getattr(error, "provider_code", None), getattr(error, "code", None), detail.get("code") if isinstance(detail, dict) else None):
        if isinstance(code, str) and code in BILLING_LIMIT_CODES:
            return code
    return None


class CreditPause:
    """여러 작업이 공유하지만 키·원문·요청 정보는 보관하지 않습니다."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._lock = threading.Lock()
        self._clock = clock
        self._until = 0.0
        self._reason: str | None = None

    def report(self, error: BaseException) -> None:
        code = credit_code(error)
        if code:
            with self._lock:
                self._until = self._clock() + PAUSE_SECONDS
                self._reason = code

    def reason(self) -> str | None:
        with self._lock:
            return self._reason if self._clock() < self._until else None
