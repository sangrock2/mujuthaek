"""JSON 한 줄 로그. CloudWatch에서 칸으로 검색할 수 있게 extra 값도 칸으로 넣어요.

  log.info("수집 끝", extra={"source": "dcco", "new": 3})
  → {"time": "...", "level": "INFO", "service": "collector", "logger": "...",
     "message": "수집 끝", "source": "dcco", "new": 3}

사용자 소득·자산·나이 같은 값은 extra에도 넣지 않아요 (팀 규칙).
"""

import json
import logging
import os
import sys
from datetime import UTC, datetime
from urllib.parse import quote, quote_plus, unquote

_STANDARD = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime", "taskName"}
_SECRET_NAMES = (
    "OPENAI_API_KEY",
    "LH_API_KEY",
    "DATA_GO_KR_SERVICE_KEY",
    "YOUTHCENTER_API_KEY",
    "BIZINFO_API_KEY",
    "COLLECTOR_ADMIN_TOKEN",
    "EXTRACTION_REVIEW_TOKEN",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "DB_URL",
    "RABBITMQ_URL",
    # 2026-11-16 보안 감사(4장 로그 가림, L-22): 슬랙 알림 글(slack.escape_text)에도 같은 목록을 써요
    "RABBITMQ_PASSWORD",
    "SLACK_WEBHOOK_URL",
    "EXTRACTION_SLACK_WEBHOOK_URL",
    "LANGSMITH_API_KEY",
)


def redact_secrets(text: str) -> str:
    for name in _SECRET_NAMES:
        secret = os.getenv(name) or ""

        if len(secret) < 8:
            continue

        decoded = unquote(secret)

        for value in {
            secret,
            decoded,
            quote(secret, safe=""),
            quote_plus(secret),
            quote(decoded, safe=""),
            quote_plus(decoded),
        }:
            text = text.replace(value, "[REDACTED]")

    return text


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str):
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        created = datetime.fromtimestamp(record.created, UTC)
        data = {
            "time": created.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "message": record.getMessage(),
        }
        data.update({k: v for k, v in vars(record).items() if k not in _STANDARD and not k.startswith("_")})

        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)

        return redact_secrets(json.dumps(data, ensure_ascii=False, default=str))


def setup(service: str, level: int | str = logging.INFO) -> None:
    """루트 로거를 JSON 한 줄 출력으로 바꿔요. 여러 번 불러도 핸들러가 겹치지 않아요."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)

    for noisy in ("pika", "httpx", "httpcore", "botocore", "boto3", "urllib3", "apscheduler"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
