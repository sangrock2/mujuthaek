"""V2 작업 항목 → V1 AI 조각(섹션 출력 형식). 결합·검증·게시는 V1의 검증된 코드(evaluate_parts 이후)를 그대로 씁니다.

에이전트는 의미 있는 칸과 근거(evidence)만 넘깁니다. 이 모듈이
- 계약 형식에서 빠진 칸을 채우고(null을 허용하는 칸은 null, 목록은 빈 목록),
- 근거 id로 원문 인용을 만들어 quotes·quoteRefs를 붙이고(인용은 늘 원문 그대로),
- 섹션 형식으로 검사해 오류를 「위치: 이유」로 돌려줍니다.

근거 한 개는 id(「p3.12」·「t4-1.r3.c2」) 또는 {"id": id, "part": 그 조각 안의 일부 글자}입니다. 한 줄에 값이 여럿이면 part로 좁힙니다.
"""

from __future__ import annotations

import copy
import re
from collections import deque
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from mujuthaek_extraction.assemble.quotes import MIN_QUOTE_CHARS, normalize
from mujuthaek_extraction.rules.base import call_schema
from mujuthaek_extraction.v2.document import DocumentModel

LIST_SECTIONS = ("locations", "supplyGroups", "schedules", "eligibility", "selectionRules", "requiredDocuments", "guidance")
CELL_REF = re.compile(r"(.+\.r\d+)\.c\d+")
ORIGINAL_TEXT_SECTIONS = ("eligibility", "selectionRules")  # 항목에 원문 문장 칸(originalText)이 꼭 있는 섹션
SCOPE_DEFAULTS = {"supplyCategory": "ALL", "resolution": "RESOLVED"}  # 적용 범위에서 생략하면 채우는 값

# 형식 오류 가운데 영어 원문 대신 고치는 법으로 알리는 것. 저장 기록 401개 담당이 받은 원문 오류: 필수 칸 없음 65번, 칸 위치 틀림 40여 번
# (rule 안에 적은 exceptionsStatus·exceptions, 항목 바로 아래 적은 reason), 조건 하나(ATOMIC)에 넣은 children 12번. 2026-11-09 유료 확인
# jbdc-16011 자격 담당은 「{'kind': 'ATOMIC', 'children': …」로 시작해 240자에서 잘린 오류를 두 번 받고 그 항목을 뺌
# 목록 상한(maxItems)도 원문이 목록 값 전체를 앞에 적어 잘림: 예외가 없다고 한(exceptionsStatus NONE_IN_SOURCE) 항목에 예외를 넣어 「… 이면
# [{'id': …」만 받음(2026-11-09 유료 확인 jbdc-16011·23건 측정 gh-808, 저장 기록 402개 담당 중 3번)
EXPLAINED = ("required", "additionalProperties", "oneOf", "anyOf", "maxItems")
EXPRESSION_KINDS = ("ATOMIC", "ALL", "ANY", "NOT")
EXPRESSION_HINT = (
    "조건식 형식: 조건 하나는 kind ATOMIC(attribute·operator·value, children 없음), 여러 조건은 kind ALL(모두)·ANY(하나라도)에 "
    "children 2개 이상, 반대 조건은 kind NOT에 child 하나"
)
NOTICE_SCOPE = {"level": "NOTICE", "locationIds": [], "supplyGroupIds": [], "targetGroups": [], **SCOPE_DEFAULTS, "description": "공고 전체에 적용돼요."}


class EvidenceError(ValueError):
    """근거 id가 없거나 part가 그 조각에 없습니다."""


def quote_text(document: DocumentModel, evidence: str | dict[str, Any]) -> str:
    """근거 하나 → 인용 글(원문 그대로). 빈 칸은 근거가 아닙니다(2026-11-06 실제 실행: 합쳐진 빈 칸을 가리킨 근거가 빈 인용이 되어
    결합기가 그 담당 응답 전체를 버림 — 선정 규칙 21개가 0개로)."""
    ref, part = (evidence, None) if isinstance(evidence, str) else (str(evidence.get("id", "")), evidence.get("part"))

    try:
        text = document.text(ref)
    except KeyError as error:
        raise EvidenceError(f"없는 근거 id입니다: {ref}") from error

    if part:
        if part not in text:
            raise EvidenceError(f"{ref}에 「{str(part)[:40]}」 글자가 없습니다")

        text = part

    if not text.strip():
        raise EvidenceError(f"{ref}는 빈 칸입니다(합쳐진 칸). 글자가 있는 칸이나 행을 가리킵니다")

    return text


def located_text(document: DocumentModel, evidence: str | dict[str, Any]) -> str:
    """근거 하나 → V1 결합기에 넘길 인용 글. 결합기는 인용 글을 원문에서 다시 찾아 위치를 정하므로(V1 방식) 원문에 한 곳만 있고 너무 짧지 않은
    가장 작은 범위를 넘깁니다: 그대로 쓸 수 없으면 칸·일부 글자 → 그 행·줄로 넓힘. 넓힌 글에도 값은 그대로 들어 있어 값 대조는 같습니다.
    2026-11-06 세 번째 실제 실행: 가점표 칸 글자(「50점」은 원문 4곳, 「0점」은 40곳)를 그대로 넘겨 결합기가 위치를 못 정하고 가점 5행을 뺌."""
    text = quote_text(document, evidence)

    if _distinct(document, text):
        return text

    ref = evidence if isinstance(evidence, str) else str(evidence.get("id", ""))
    cell = CELL_REF.fullmatch(ref)
    wider = document.text(cell.group(1)) if cell else document.text(ref)  # 칸 → 그 행, 일부 글자 → 그 줄·행 전체

    return wider if wider.strip() else text


def _distinct(document: DocumentModel, text: str) -> bool:
    return len(normalize(text)) >= MIN_QUOTE_CHARS and document.occurrences(text) == 1


def anchor_text(document: DocumentModel, evidence: str | dict[str, Any]) -> str | None:
    """넓혀도 원문 여러 곳에 똑같이 있는 근거 글(같은 모양 표의 합계 행 등) 옆에서 원문에 한 곳뿐인 행·줄(같은 표 위 행부터, 다음 아래 행).
    결합기는 한 항목의 인용 가운데 한 곳뿐인 인용에 가장 가까운 곳으로 여러 곳에 있는 인용의 위치를 정하므로(assemble.quotes.resolve_item_quotes)
    그 항목 근거에 함께 붙입니다. 2026-11-10 23건 유료 확인 jbdc-16011: 공고 수량(기관추천 모집 수)의 근거 「| 합 계 | | | 30 | 8 | 7 | 15 |」가
    원문 두 표에 똑같이 있어 결합기가 그 수량을 빼고 공고 섹션이 PARTIAL → 공고 전체가 사람 확인(게시 0)."""
    ref = evidence if isinstance(evidence, str) else str(evidence.get("id", ""))

    return next((text for text in document.neighbors(ref) if text.strip() and _distinct(document, text)), None)


def joined_text(document: DocumentModel, evidence: str | dict[str, Any]) -> str | None:
    """너무 짧은 원문 줄(줄바꿈으로 끊긴 날짜 조각 「06」 등)을 같은 쪽의 바로 앞·뒤 줄과 이은 원문 범위. 원문에 이어진 글로 한 곳뿐일 때만
    (사이에 표·다른 글이 끼면 원문에서 찾지 못해 쓰지 않음). 2026-11-10 23건 유료 확인 sh-310672: 공고 근거 줄 하나가 「06」뿐이라 결합기가
    「인용문이 너무 짧음」으로 공고를 사람 확인으로 보내 공고 전체가 게시되지 않음."""
    ref = evidence if isinstance(evidence, str) else str(evidence.get("id", ""))
    lines = [line for line in document.lines if line.id.rsplit(".", 1)[0] == ref.rsplit(".", 1)[0]]
    at = next((i for i, line in enumerate(lines) if line.id == ref), None)

    if at is None:
        return None

    before = lines[at - 1].text if at > 0 else None
    after = lines[at + 1].text if at + 1 < len(lines) else None
    text = lines[at].text
    tries = [f"{before}\n{text}" if before else None, f"{text}\n{after}" if after else None]
    tries.append(f"{before}\n{text}\n{after}" if before and after else None)

    return next((joined for joined in tries if joined and _distinct(document, joined)), None)


def source_sentence(document: DocumentModel, evidence: str | dict[str, Any]) -> str:
    """근거 하나 → 사람이 읽을 원문 문장(표 행은 칸 구분자 없이 칸 글자를 이음). originalText를 비운 항목에 채웁니다.
    V1 검증기는 공백·칸 구분자를 무시하고 원문과 대조하므로 이은 글도 원문 그대로로 확인됩니다."""
    text = quote_text(document, evidence)

    return _row_sentence(text) if text.strip().startswith("|") and text.strip().endswith("|") else text.strip()


def _row_sentence(row: str) -> str:
    """표 행 「| a |  | b |」 → 칸 글자를 이은 「a b」(빈 칸은 뺌)."""
    return " ".join(cell.strip() for cell in row.strip()[1:-1].split("|") if cell.strip())


def fill_original_text(section: str, item: dict[str, Any], document: DocumentModel) -> dict[str, Any]:
    """원문 문장 칸(originalText)이 있는 섹션에서 비워 둔 항목은 첫 근거의 원문으로 채웁니다(모델이 옮겨 적다 글자가 달라지는 일 방지:
    2026-11-06 실제 실행의 ORIGINAL_TEXT_NOT_FOUND). 근거가 틀렸으면 그대로 둡니다(넣기 검사가 근거 오류로 알림).
    예외도 비우면 그 예외의 근거(없으면 바뀐 기준·발동 조건의 근거)로 채웁니다. 항목 근거로는 채우지 않습니다(기본 조건 문장이 예외 원문이 됨).
    2026-11-07 유료 확인 dudc-8934: 가산표 행을 예외로 넣으며 originalText를 「2인 1인 120%」처럼 줄여 적어 거절 → 고치는 데 차례 2번을 써
    호출 상한에 끊김."""

    if section not in ORIGINAL_TEXT_SECTIONS:
        return item

    if not _has_text(item):
        sentence = _first_sentence(document, item.get("evidence"))
        item = {**item, "originalText": sentence} if sentence else item
    else:
        item = _from_aid(item, document, item.get("evidence"))

    exceptions = item.get("exceptions")

    if isinstance(exceptions, list) and any(isinstance(e, dict) for e in exceptions):
        item = {**item, "exceptions": [_filled_exception(e, document) for e in exceptions]}

    return item


def _has_text(node: dict[str, Any]) -> bool:
    return isinstance(node.get("originalText"), str) and bool(node["originalText"].strip())


ELLIPSIS = re.compile(r"\s*(?:…|⋯|\.{3,})\s*")


def _from_aid(node: dict[str, Any], document: DocumentModel, evidence: Any) -> dict[str, Any]:
    """originalText가 원문에 없으면 원문 글로 바로잡습니다(값은 그대로, 글만 원문으로): 표 읽기 도움 줄(↳, 원문 아님)의 글이면 그 줄이 붙은
    표 행의 원문으로, 「…」「...」로 줄인 글이면 그 조각들이 차례대로 든 원문 줄의 그 부분으로(앞뒤만 줄였으면 남은 조각)."""
    text = node["originalText"]

    if document.verbatim(text):
        return node

    rows = []

    for entry in evidence if isinstance(evidence, list) else []:
        ref = entry if isinstance(entry, str) else str(entry.get("id", "")) if isinstance(entry, dict) else ""
        cell = CELL_REF.fullmatch(ref)

        try:
            rows.append(document.text(cell.group(1) if cell else ref))
        except KeyError:
            continue

    row = document.aid_row(text, tuple(rows))

    if row:
        return {**node, "originalText": _row_sentence(row)}

    pieces = [piece for piece in ELLIPSIS.split(text) if piece.strip()]
    span = document.span(pieces) if pieces and pieces != [text] else None

    return {**node, "originalText": span} if span else node


def _first_sentence(document: DocumentModel, evidence: Any) -> str | None:
    if not isinstance(evidence, list) or not evidence:
        return None

    try:
        return source_sentence(document, evidence[0])
    except EvidenceError:
        return None


def _filled_exception(exception: Any, document: DocumentModel) -> Any:
    if not isinstance(exception, dict):
        return exception

    own = exception.get("evidence")
    evidence = own if isinstance(own, list) and own else evidence_entries([exception.get("effectExpression"), exception.get("when")])

    if _has_text(exception):
        return _from_aid(exception, document, evidence)

    sentence = _first_sentence(document, evidence)

    return {**exception, "originalText": sentence} if sentence else exception


def fill_scope(section: str, item: dict[str, Any], documents: tuple[str, ...]) -> dict[str, Any]:
    """적용 범위(scope) 기본값: 생략하면 공고 전체, 적었으면 빠진 supplyCategory·resolution을 ALL·RESOLVED로.
    2026-11-07 23건 측정: 넣기 인자 글자의 35~47%(서류·안내·일정·선정)가 공고 전체 범위를 그대로 적은 scope였음(출력 토큰은 시간과 비용)."""
    schema, _ = _item_schema(section, documents)

    if "scope" not in (schema.get("properties") or {}):
        return item

    scope = item.get("scope")

    if scope is None or scope == {}:
        return {**item, "scope": copy.deepcopy(NOTICE_SCOPE)}

    if isinstance(scope, dict):
        return {**item, "scope": {**SCOPE_DEFAULTS, **scope}}

    return item


def complete(section: str, item: dict[str, Any], documents: tuple[str, ...]) -> dict[str, Any]:
    """빠진 필수 칸 채우기: null을 허용하면 null, 목록이면 빈 목록. 그 밖(문자열·객체 등 값이 꼭 필요한 칸)은 비워 검사에서 알립니다."""
    schema, defs = _item_schema(section, documents)

    return _fill(copy.deepcopy(item), schema, defs)


def errors(section: str, item: dict[str, Any], documents: tuple[str, ...], limit: int = 5) -> list[str]:
    """채운 항목이 섹션 형식에 맞는지. 「위치: 이유」 최대 limit개."""
    validator = _validator(section, documents)
    item = _placeholder_refs(item)  # 하위 객체의 quoteRefs는 to_part가 채우므로(위 근거 이어받기) 빈 목록 때문에 객체 전체가 틀린 것으로 보이지 않게
    part = {"quotes": [], section: item if section == "notice" else [item], "coverage": {section: {"status": "EXTRACTED", "reason": None}}, "missingFields": []}
    skip = 1 if section == "notice" else 2
    found, told = [], []

    for error in validator.iter_errors(part):
        leaf = _leaf(error)
        path = "/".join(str(x) for x in list(leaf.absolute_path)[skip:])

        if "quoteRefs" in path.split("/"):
            continue  # 근거는 to_part가 붙임(하위 항목은 위 근거를 이어받음)

        reason = _reason(validator.schema, leaf, section, documents)

        if any(at == path and (reason.endswith(said) or said.endswith(reason)) for at, said in told):
            continue  # 같은 칸을 칸 형식과 조건부 규칙이 함께 보면 같은 안내가 조건만 붙어 두 번 옴

        told.append((path, reason))
        found.append(f"/{path}: {reason}")

    return found[:limit]


def _leaf(error: Any) -> Any:
    """알릴 하위 오류. 비울 수 있는 칸(anyOf의 null 갈래)의 「null이 아님」은 빼고 고릅니다: 값을 적었으면 고칠 것은 다른 갈래에 있음
    (조건식 오류가 「{'kind': 'ATOMIC', … is not of type 'null'」로 와서 240자에서 잘리면 이유가 보이지 않았음)."""

    if not error.context:
        return error

    context = [sub for sub in error.context if not (sub.validator == "type" and sub.validator_value == "null")]

    return best_match(context or error.context)


def _reason(root: dict[str, Any], leaf: Any, section: str, documents: tuple[str, ...]) -> str:
    """조건부 규칙(if/then) 오류는 조건을 풀어 씁니다. 2026-11-06 실제 실행: 「endsAt: None should not be valid under {'type': 'null'}」만
    보고 담당이 「endStatus가 FIXED이면 마감일이 필요하다」를 몰라 같은 항목을 두 번 더 거절당함(형식 도구는 if/then을 보여 주지 않음).
    필수 칸·칸 위치·조건식 종류 오류(EXPLAINED)는 조건이 없어도 고치는 법으로 씁니다."""
    path = list(leaf.absolute_schema_path)

    if "then" in path:
        at = len(path) - 1 - path[::-1].index("then")
        node = _walk(root, path[:at])
        condition = _condition(node.get("if")) if isinstance(node, dict) else None

        if condition:
            consequence = _consequence(leaf, section, documents)

            if leaf.validator == "maxItems" and leaf.validator_value == 0:  # 넣은 것이 맞으면 목록이 아니라 조건 칸이 틀림
                consequence += f": 넣은 것이 맞으면 {'·'.join(node['if']['properties'])}를 바꿉니다"

            return f"{condition}이면 {consequence}"[:240]

    if leaf.validator in EXPLAINED:
        return _consequence(leaf, section, documents)[:240]

    return leaf.message[:240]


def _walk(root: dict[str, Any], path: list[Any]) -> Any:
    node: Any = root

    for key in path:
        while isinstance(node, dict) and "$ref" in node and key != "$ref":
            node = _resolve(node, root.get("$defs", {}))

        if key == "$ref":
            continue

        try:
            node = node[key]
        except (KeyError, IndexError, TypeError):
            return None

    return _resolve(node, root.get("$defs", {}))


def _condition(schema: Any) -> str | None:
    if not isinstance(schema, dict) or not isinstance(schema.get("properties"), dict):
        return None

    parts = []

    for name, prop in schema["properties"].items():
        if not isinstance(prop, dict):
            continue

        if "const" in prop:
            parts.append(f"{name}가 {prop['const']}")
        elif "enum" in prop:
            parts.append(f"{name}가 {'·'.join(str(v) for v in prop['enum'])} 중 하나")
        elif isinstance(prop.get("not"), dict) and "const" in prop["not"]:
            parts.append(f"{name}가 {prop['not']['const']}가 아니")

    return " 그리고 ".join(parts) or None


def _consequence(leaf: Any, section: str, documents: tuple[str, ...]) -> str:
    value = leaf.validator_value

    if leaf.validator == "not" and isinstance(value, dict) and value.get("type") == "null":
        return "이 칸을 비울 수 없습니다(값이 필요함)"

    if leaf.validator == "required":
        found = leaf.message.replace(" is a required property", " 칸이 필요합니다")

        if "'originalText'" in leaf.message and "exceptions" in (str(key) for key in leaf.absolute_path):
            found += "(이 예외에 evidence를 붙이면 비워 둬도 그 근거의 원문으로 채움)"

        return found

    if leaf.validator == "additionalProperties":
        return _misplaced(leaf, section, documents)

    if leaf.validator in ("oneOf", "anyOf"):  # 원문은 값 전체를 앞에 적어 240자에서 잘리면 이유가 보이지 않음
        return EXPRESSION_HINT if _expression(leaf.instance) else "허용된 형식 어느 것에도 맞지 않습니다(칸 이름·값 종류를 도구 형식과 맞춥니다)"

    if leaf.validator == "const":
        return f"값은 {value}이어야 합니다"

    if leaf.validator == "enum":
        return f"값은 {', '.join(str(v) for v in value)} 중 하나여야 합니다"

    if leaf.validator == "minItems":
        return f"{value}개 이상 넣어야 합니다"

    if leaf.validator == "maxItems":
        count = len(leaf.instance) if isinstance(leaf.instance, list) else 0

        return f"이 목록은 비워야 합니다(지금 {count}개)" if value == 0 else f"{value}개까지 넣을 수 있습니다(지금 {count}개)"

    if leaf.validator == "type":
        return f"{value} 형식이어야 합니다"

    return leaf.message


def _misplaced(leaf: Any, section: str, documents: tuple[str, ...]) -> str:
    """형식에 없는 칸(additionalProperties): 그 이름의 칸이 항목 형식의 어디에 있는지 알립니다."""
    instance = leaf.instance if isinstance(leaf.instance, dict) else {}
    allowed = (leaf.schema or {}).get("properties") or {}
    extra = [name for name in instance if name not in allowed]

    if not extra:
        return leaf.message

    if _expression(instance) and ({"children", "child", "attribute"} & set(extra)):
        return EXPRESSION_HINT

    where = [f"{name}({_home(section, documents, name) or '형식에 없는 칸이라 적지 않음'})" for name in extra[:3]]

    return f"이 자리에 없는 칸입니다: {', '.join(where)}"


def _expression(value: Any) -> bool:
    return isinstance(value, dict) and value.get("kind") in EXPRESSION_KINDS


@lru_cache(maxsize=256)
def _home(section: str, documents: tuple[str, ...], name: str) -> str | None:
    """항목 형식에서 그 이름의 칸이 있는 가장 얕은 곳(「항목 바로 아래에 적음」·「rule 안에 적음」). 없으면 None."""
    start, defs = _item_schema(section, documents)
    queue: deque[tuple[Any, tuple[str, ...]]] = deque([(start, ())])
    seen: set[str] = set()

    while queue:
        node, path = queue.popleft()

        while isinstance(node, dict) and "$ref" in node:  # 조건식처럼 자기를 다시 가리키는 형식은 한 번만 들어감
            ref = node["$ref"]
            node = None if ref in seen else defs.get(ref.split("/")[-1])
            seen.add(ref)

        if not isinstance(node, dict):
            continue

        properties = node.get("properties") if isinstance(node.get("properties"), dict) else {}

        if name in properties:
            return f"{'/'.join(path)} 안에 적음" if path else "항목 바로 아래에 적음"

        queue.extend((child, (*path, key)) for key, child in properties.items())
        queue.extend((child, path) for key in ("anyOf", "oneOf", "allOf") for child in node.get(key) or [])
        queue.extend((node[key], path) for key in ("items", "then", "else") if isinstance(node.get(key), dict))

    return None


def to_part(
    section: str,
    items: list[dict[str, Any]],
    document: DocumentModel,
    documents: tuple[str, ...],
    coverage: dict[str, Any] | None = None,
    missing: list[dict[str, Any]] | None = None,
    anchors: bool = False,
) -> dict[str, Any]:
    """항목들(각각 evidence 칸) → V1 AI 조각. 같은 인용 글은 ref 하나를 같이 씁니다.
    하위 항목(모집 수·가격·예외 등 quoteRefs가 있는 객체)은 자기 evidence가 있으면 그것을, 없으면 위 항목의 근거를 이어받습니다
    (그 값이 위 근거에 없으면 검증기가 「값이 인용에 없음」으로 알려 에이전트가 하위 근거를 붙임).
    anchors: 여러 곳에 똑같이 있는 근거에 위치를 정할 이웃 행을 붙이고(anchor_text), 너무 짧은 줄은 앞뒤 줄과 이음(joined_text).
    지금은 구조 단계(공고·위치)만 씁니다 — 판정에 쓰여 근거 하나로 공고 전체가 사람 확인으로 가는 섹션. 담당 섹션에 쓰면 담당 검증 결과도
    바뀌어 효과는 유료로 따로 확인해야 합니다."""
    refs: dict[str, str] = {}

    def refs_of(entry: str | dict[str, Any]) -> list[str]:
        text = located_text(document, entry)

        if anchors and len(normalize(text)) < MIN_QUOTE_CHARS:
            text = joined_text(document, entry) or text

        found = [refs.setdefault(text, f"q{len(refs) + 1}")]

        if anchors and document.occurrences(text) > 1 and (anchor := anchor_text(document, entry)) is not None:
            found.append(refs.setdefault(anchor, f"q{len(refs) + 1}"))  # 위치를 정할 이웃 행(anchor_text)

        return found

    built = []

    for item in items:
        body = complete(section, without_evidence(item), documents)
        _attach(body, item, [], refs_of)
        built.append(body)

    _unique_inner_ids(built)
    part: dict[str, Any] = {
        "quotes": [{"ref": ref, "documentId": document.source_id, "text": text} for text, ref in refs.items()],
        section: built[0] if section == "notice" and built else built if section != "notice" else None,
        "coverage": {section: coverage or {"status": "EXTRACTED", "reason": None}},
        "missingFields": list(missing or []),
    }

    return part


def _unique_inner_ids(items: list[dict[str, Any]]) -> None:
    """항목 안 하위 항목(예외 등)의 id가 다른 id와 겹치면 위 항목 id를 앞에 붙입니다. id는 공고 안에서 하나여야 하는데(계약 DUPLICATE_ID)
    V1 결합기는 항목 id 겹침만 풂. 2026-11-06 다섯 번째 실제 실행: 청년·고령자 소득 조건의 자녀 가산 예외에 같은 id를 붙여, 고치지 못한 쪽
    조건이 조건식을 잃고(격리) 사람 확인으로 감."""
    seen = {item["id"] for item in items if isinstance(item, dict) and isinstance(item.get("id"), str)}

    for item in items:
        if not isinstance(item, dict):
            continue

        for node in _inner_objects(item):
            if not isinstance(node.get("id"), str) or node["id"] not in seen:
                if isinstance(node.get("id"), str):
                    seen.add(node["id"])

                continue

            new_id, count = f"{item.get('id')}.{node['id']}", 2

            while new_id in seen:
                new_id, count = f"{item.get('id')}.{node['id']}.{count}", count + 1

            node["id"] = new_id
            seen.add(new_id)


def _inner_objects(value: Any):
    for child in value.values() if isinstance(value, dict) else value if isinstance(value, list) else []:
        if isinstance(child, dict):
            yield child

        if isinstance(child, dict | list):
            yield from _inner_objects(child)


def _placeholder_refs(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: (v or ["q1"]) if k == "quoteRefs" and isinstance(v, list) else _placeholder_refs(v) for k, v in value.items()}

    if isinstance(value, list):
        return [_placeholder_refs(v) for v in value]

    return value


def without_evidence(value: Any) -> Any:
    """evidence 칸을 모든 깊이에서 뺀 값(형식 검사·채우기용)."""

    if isinstance(value, dict):
        return {k: without_evidence(v) for k, v in value.items() if k != "evidence"}

    if isinstance(value, list):
        return [without_evidence(v) for v in value]

    return value


def evidence_entries(value: Any) -> list[str | dict[str, Any]]:
    """모든 깊이의 근거들(쓰기 도구가 id가 다 있는지 확인)."""
    found: list[str | dict[str, Any]] = []

    if isinstance(value, dict):
        for key, child in value.items():
            if key == "evidence" and isinstance(child, list):
                found += child
            else:
                found += evidence_entries(child)
    elif isinstance(value, list):
        for child in value:
            found += evidence_entries(child)

    return found


def _attach(body: Any, original: Any, inherited: list[str], refs_of: Callable[[str | dict[str, Any]], list[str]]) -> None:
    if isinstance(body, dict) and isinstance(original, dict):
        own = original.get("evidence")
        mine = list(dict.fromkeys(ref for e in own for ref in refs_of(e))) if isinstance(own, list) and own else inherited

        if "quoteRefs" in body:
            body["quoteRefs"] = mine

        for key, child in body.items():
            if key != "quoteRefs" and key in original:
                _attach(child, original[key], mine, refs_of)
    elif isinstance(body, list) and isinstance(original, list):
        for child, source in zip(body, original, strict=False):
            _attach(child, source, inherited, refs_of)


@lru_cache(maxsize=64)
def _section_schema(section: str, documents: tuple[str, ...]) -> dict[str, Any]:
    return call_schema((section,), list(documents))


@lru_cache(maxsize=64)
def _validator(section: str, documents: tuple[str, ...]) -> Draft202012Validator:
    return Draft202012Validator(_section_schema(section, documents))


def _item_schema(section: str, documents: tuple[str, ...]) -> tuple[dict[str, Any], dict[str, Any]]:
    schema = _section_schema(section, documents)
    defs = schema.get("$defs", {})
    node = schema["properties"][section]
    node = node.get("items", node) if section != "notice" else node

    return _resolve(node, defs), defs


def _resolve(node: Any, defs: dict[str, Any]) -> Any:
    while isinstance(node, dict) and "$ref" in node:
        node = defs[node["$ref"].split("/")[-1]]

    return node


def _fill(value: Any, schema: dict[str, Any], defs: dict[str, Any]) -> Any:
    schema = _resolve(schema, defs)

    if isinstance(value, dict) and isinstance(schema.get("properties"), dict):
        for name in schema.get("required", []):
            if name in value:
                continue

            prop = _resolve(schema["properties"].get(name, {}), defs)

            if _allows_null(prop, defs):
                value[name] = None
            elif _types(prop, defs) == {"array"}:
                value[name] = []

        for name, child in value.items():
            if name in schema["properties"]:
                value[name] = _fill(child, _object_branch(schema["properties"][name], defs, child), defs)
    elif isinstance(value, list) and "items" in schema:
        return [_fill(child, _object_branch(schema["items"], defs, child), defs) for child in value]

    return value


def _object_branch(schema: Any, defs: dict[str, Any], value: Any) -> dict[str, Any]:
    """anyOf·oneOf 가운데 값에 맞는 갈래. 객체는 구분 칸(const·enum, 예: 조건식 kind)이 맞는 갈래 중 칸이 가장 많이 겹치는 것
    (조건식처럼 갈래마다 필수 칸이 다른 재귀 형식에서 첫 갈래를 고르면 다른 갈래의 칸을 채움). 검사는 errors가 합니다."""
    schema = _resolve(schema, defs)
    branches = list(_branches(schema, defs))

    if isinstance(value, list):
        return next((b for b in branches if "items" in b), schema)

    if not isinstance(value, dict):
        return schema

    fitting = [b for b in branches if "properties" in b and _discriminators_match(b, defs, value)]

    return max(fitting, key=lambda b: len(set(value) & set(b["properties"])), default=schema)


def _branches(schema: dict[str, Any], defs: dict[str, Any]):
    found = False

    for key in ("anyOf", "oneOf"):
        for branch in schema.get(key, []):
            found = True
            yield from _branches(_resolve(branch, defs), defs)

    if not found:
        yield schema


def _discriminators_match(branch: dict[str, Any], defs: dict[str, Any], value: dict[str, Any]) -> bool:
    for name, prop in branch["properties"].items():
        prop = _resolve(prop, defs)
        allowed = [prop["const"]] if "const" in prop else prop.get("enum")

        if name in value and allowed is not None and value[name] not in allowed:
            return False

    return True


def _types(schema: dict[str, Any], defs: dict[str, Any]) -> set[str]:
    schema = _resolve(schema, defs)
    found: set[str] = set()
    kind = schema.get("type")

    if isinstance(kind, str):
        found.add(kind)
    elif isinstance(kind, list):
        found.update(kind)

    for key in ("anyOf", "oneOf"):
        for branch in schema.get(key, []):
            found |= _types(branch, defs)

    if "const" in schema and schema["const"] is None or None in (schema.get("enum") or []):
        found.add("null")

    return found


def _allows_null(schema: dict[str, Any], defs: dict[str, Any]) -> bool:
    return "null" in _types(schema, defs)
