"""PDF 안에 그림으로 들어간 표 읽기 (2026-10-16 시험 후 추가).

글자로 읽히지 않는 큰 그림(쪽의 25% 이상, intake/pdf_reader.image_pages)이 있는 쪽만 그림으로 그려 그림을 받는 모델에 보내고,
모델이 옮긴 글자를 원문 끝에 「=== 그림 판독 … ===」 묶음으로 붙입니다. 이후 추출·근거 확인은 이 글자를 원문처럼 씁니다.
실측: SH 청년주택 공고의 임대조건 표(호실별 면적·보증금·월세)가 그림이라 가격 0개로 나오던 것.

판독 글자는 사람이 원문과 맞춰 본 것이 아니므로, 그 글자를 근거로 한 자격·공고 정보는 사람 확인으로 보냅니다
(verify/consistency.py `EVIDENCE_FROM_IMAGE`). 판독이 실패해도 추출은 계속하고, 그림 표 의심 검사가 사람 확인으로 보냅니다.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import io
import logging
import math
import os
import re
from collections import Counter
from typing import Any

from mujuthaek_extraction.extract import CallAttempt, ExtractionRun, _parse, schema_errors
from mujuthaek_extraction.intake.model import ExtractionMaterial, TrustedContext
from mujuthaek_extraction.intake.pdf_reader import IMAGE_PAGE_SHARE, image_pages
from mujuthaek_extraction.intake.xlsx_reader import redact_secret_values
from mujuthaek_extraction.model.base import ExtractionModel, ModelError, ModelImage, ModelRequest, StopReason
from mujuthaek_extraction.rules.base import output_limit

log = logging.getLogger(__name__)

# 주민등록번호 모양(서식 예시 그림에 견본 번호가 있음, SH 특화형 매입임대 실측)은 판독 글자에 남기지 않습니다
RESIDENT_NUMBER = re.compile(r"(?<!\d)\d{6}\s*-\s*[1-8]\d{6}(?!\d)")
BLOCK_HEAD = "=== 그림 판독 "  # 판독 글자 묶음의 머리 (검증기가 이 묶음 안의 근거를 찾습니다)
BLOCK_NOTE = "(AI가 그림 속 글자를 옮김, 원문 그림으로 확인 필요)"
CHECK_CALL = "image_text_check"  # 같은 그림을 따로 한 번 더 읽는 호출(두 판독을 줄마다 맞춰 봄)

# 두 판독이 다른 줄의 묶음. 줄의 「|」는 「¦」로 바꿔 적어 표 행·인용 위치로 잡히지 않게 합니다(verify/consistency가 되돌려 비교)
DISPUTED_HEAD = "=== 그림 판독 불일치 (두 번 읽은 글자가 다른 줄) ==="
DISPUTED_LINE = "불일치 줄: "
DISPUTED_BAR = "¦"
MAX_IMAGES = 6  # 한 공고에서 그려 보낼 쪽 수 상한 (비용)
RESOLUTION = 200  # 그림 영역 해상도(dpi). 120dpi 쪽 전체 그림에서는 표의 작은 숫자(27.02/27.07)가 헷갈렸음
TILE_RESOLUTION = 300  # 다시 읽기 조각의 해상도(처음 판독과 다른 입력)
TILE_OVERLAP = 0.04  # 위·아래 조각이 겹치는 높이 비율(경계의 행이 잘리지 않게)
IMAGE_SHARE = IMAGE_PAGE_SHARE  # 그림 쪽을 찾을 때(pdf_reader.image_pages)와 같은 기준으로 자를 그림을 고릅니다
PROMPT_VERSION = "image_text/v1"

# 세 번째 판독(V2 5단계): 두 판독이 다른 표 행을 OCR로 위치를 찾아 그 부근만 크게 잘라 한 번 더 읽습니다. 유료 측정 전이라 기본은 꺼짐
THIRD_CALL = "image_text_third"
THIRD_ENV = "EXTRACTION_IMAGE_THIRD_READING"
THIRD_RESOLUTION = 400  # 처음 판독(200)·다시 읽기(300)와 다른 입력

# 쪽 하나를 그리는 화소 상한. pdfplumber는 자를 영역과 상관없이 쪽 전체를 그린 뒤 잘라서, 쪽 크기(MediaBox)만 크게 적은 수백 바이트 PDF
# 하나가 수 GB를 그려 워커를 메모리 부족으로 죽였어요(2026-11-16 보안 감사 M-5). A3 쪽을 400dpi로 그려도(약 3,100만) 넘지 않아요
MAX_RENDER_PIXELS = 40_000_000
THIRD_OUTPUT_TOKENS = 4_000  # 행 부근 조각만 읽음
BAND_MARGIN = 1.5  # 찾은 행 높이의 몇 배를 위·아래로 더 자를지(두 줄 칸·합친 칸이 잘리지 않게)

# 실측 최대 2,019(GH 783, 시도 6건)지만 한 호출에 쪽 그림을 6장까지 보내 표가 빽빽하면 쪽마다 수천 토큰이라 그대로 둡니다
# (잘리면 판독 글자를 모두 잃음). 설정 EXTRACTION_MAX_OUTPUT_TOKENS의 image_text로 바꿀 수 있습니다
MAX_OUTPUT_TOKENS = 16_000
INSTRUCTIONS = """첨부한 그림은 주거 공고 PDF의 쪽을 그린 것입니다. 그림 안의 글자를 그대로 옮깁니다.
- 표는 행마다 한 줄로, 칸은 " | "로 나눠 적습니다(머리 행 포함). 합친 칸은 해당하는 칸마다 같은 값을 적습니다.
- 숫자·단위·기호는 그림에 보이는 그대로 적습니다(계산·반올림·단위 바꾸기 하지 않음). 읽을 수 없는 칸은 [판독 불가]로 적습니다.
- 그림에 없는 내용을 지어내지 않습니다. 지도·사진·평면도처럼 옮길 글자 정보가 거의 없으면 text를 빈 글자로 둡니다.
- 출입문 비밀번호 같은 값은 옮기지 않습니다.
그림마다 {"image": <그림 번호>, "text": "<옮긴 글자>"} 하나를 pages에 넣은 JSON 객체 하나만 출력합니다."""
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["pages"],
    "properties": {
        "pages": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["image", "text"],
                "properties": {"image": {"type": "integer"}, "text": {"type": "string"}},
            },
        }
    },
}


def _render(data: bytes, page_number: int) -> bytes:
    """그 쪽의 큰 그림 영역만 잘라 RESOLUTION dpi로 그립니다(쪽 전체를 그리면 작은 숫자가 뭉개짐)."""
    out = io.BytesIO()
    _picture(data, page_number, RESOLUTION).save(out, format="PNG")

    return out.getvalue()


def render_scale(page: Any) -> float:
    """쪽이 너무 크면 모든 해상도(200·300·400dpi)를 같은 비율로 낮춰요(같은 비율이라 세 번째 판독의 행 위치 계산이 그대로 맞아요).
    보통 쪽(A4·A3)은 1이에요. 쪽 전체를 그리므로 MediaBox·CropBox 중 큰 넓이로 봐요."""
    boxes = [box for box in (getattr(page, "mediabox", None), getattr(page, "cropbox", None)) if box]
    area = max([float(page.width * page.height)] + [float((b[2] - b[0]) * (b[3] - b[1])) for b in boxes])
    largest = area * (max(RESOLUTION, TILE_RESOLUTION, THIRD_RESOLUTION) / 72) ** 2

    # 화소 수는 올림해서 그려지므로 1%를 남겨요
    return 1.0 if largest <= MAX_RENDER_PIXELS else math.sqrt(MAX_RENDER_PIXELS / largest) * 0.99


def _picture(data: bytes, page_number: int, resolution: int) -> Any:
    """그 쪽의 큰 그림 영역(PIL 그림)."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page = pdf.pages[page_number - 1]
        resolution = resolution * render_scale(page)
        area = float(page.width * page.height) or 1.0
        boxes = [
            (max(float(i["x0"]), 0.0), max(float(i["top"]), 0.0), min(float(i["x1"]), float(page.width)), min(float(i["bottom"]), float(page.height)))
            for i in page.images
        ]
        boxes = [b for b in boxes if (b[2] - b[0]) * (b[3] - b[1]) / area >= IMAGE_SHARE]

        if boxes:
            page = page.crop((min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)))

        return page.to_image(resolution=resolution).original


def _render_band(data: bytes, page_number: int, band: tuple[float, float]) -> bytes:
    """세 번째 판독용: 같은 그림 영역을 THIRD_RESOLUTION으로 그려 band(RESOLUTION 그림의 위·아래 화소) 부분만 자릅니다."""
    picture = _picture(data, page_number, THIRD_RESOLUTION)
    scale = THIRD_RESOLUTION / RESOLUTION
    top, bottom = max(0, int(band[0] * scale)), min(picture.size[1], int(band[1] * scale) + 1)
    out = io.BytesIO()
    picture.crop((0, top, picture.size[0], bottom)).save(out, format="PNG")

    return out.getvalue()


def _render_tiles(data: bytes, page_number: int) -> list[bytes]:
    """다시 읽기용: 같은 그림 영역을 더 크게(TILE_RESOLUTION dpi) 그려 위·아래로 겹치게 나눈 조각.
    같은 그림을 같은 크기로 두 번 읽으면 같은 글자를 같게 잘못 읽습니다(2026-11-05 실측: 두 판독 모두 250,600을 250,500으로).
    입력을 바꿔 읽으면 두 판독의 실수가 겹칠 가능성이 줄어듭니다."""
    picture = _picture(data, page_number, TILE_RESOLUTION)
    width, height = picture.size
    overlap = int(height * TILE_OVERLAP)
    tiles = []

    # 위·가운데·아래 세 조각(가운데는 위·아래 경계를 덮음): 행이 적어 행 하나가 큰 표도 어느 조각엔가 행 전체가 들어가게
    for top, bottom in ((0, height // 2 + overlap), (height // 4, height * 3 // 4), (height // 2 - overlap, height)):
        out = io.BytesIO()
        picture.crop((0, top, width, bottom)).save(out, format="PNG")
        tiles.append(out.getvalue())

    return tiles


def image_targets(material: ExtractionMaterial) -> list[tuple[str, str, bytes, int]]:
    """(문서 ID, 파일 이름, PDF 바이트, 쪽 번호): 글자 없는 큰 그림이 있는 쪽. 앞에서부터 MAX_IMAGES쪽까지."""
    targets = []

    for file in material.files:
        if file.file_type != "pdf":  # 이벤트의 fileType으로 판단 (이름 끝 공백·확장자 없는 PDF도 읽음)
            continue

        for page, _ in image_pages(file.data):
            if (file.document_id, page) not in {(t[0], t[3]) for t in targets}:
                targets.append((file.document_id, file.name, file.data, page))

    return targets[:MAX_IMAGES]


def bordered(text: str) -> str:
    """판독한 표 행(「a | b | c」)을 PDF 표 글과 같은 「| a | b | c |」 모양으로 바꿉니다. 칸 글자는 그대로 둡니다.
    공급표를 코드가 행 단위로 옮길 때(supply_tables.image_tables) 인용 줄이 원문 줄과 같아지게 합니다."""
    lines = []

    for line in text.split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        lines.append("| " + " | ".join(cells) + " |" if "|" in line and len(cells) >= 2 else line)

    return "\n".join(lines)


def _clean(text: str) -> str:
    return bordered(RESIDENT_NUMBER.sub("******-*******", redact_secret_values(text.strip())))


def _key(line: str) -> str:
    return "".join(line.split())


NUMBER_CELL = re.compile(r"^\d[\d,]*(?:\.\d+)?$")
NUMBER_WORD = re.compile(r"\d[\d,]*(?:\.\d+)?")
LABEL_WORD = re.compile(r"[가-힣]+|[0-9]+|[A-Za-z]+")  # 글자 종류가 바뀌는 곳마다(「암사도전숙2동」 → 암사도전숙·2·동)


def _cells(line: str) -> list[str] | None:
    stripped = line.strip()
    return [c.strip() for c in stripped.strip("|").split("|")] if stripped.startswith("|") else None


def _numbers(cells: list[str]) -> tuple[str, ...]:
    return tuple(c.replace(",", "") for c in cells if NUMBER_CELL.match(c))


def _labels(cells: list[str]) -> tuple[str, ...]:
    return tuple("".join(c.split()) for c in cells if c and not NUMBER_CELL.match(c))


# 오독 흔적이 있으면 이 자릿수 이상인 숫자는 판독에 쓰인 횟수만큼 OCR에도 있어야 맞음(금액·면적처럼 틀리면 안 되는 값). 그림 어디엔가
# 한 번만 있으면 맞다고 하면, 두 판독이 같게 잘못 읽은 값이 다른 행의 값과 같을 때 지나갔어요(2026-11-10 코드 검토). 작은 숫자(층·호수 등)는
# 많이 되풀이되고 OCR이 작은 글자를 놓치기 쉬워 그대로 「있는지」만 봅니다
COUNTED_DIGITS = 3


def _digits(number: str) -> int:
    return sum(ch.isdigit() for ch in number)


def reading_numbers(text: str) -> Counter[str]:
    """판독 글 전체에 나온 숫자(쉼표 뺀 글자)의 횟수. OCR 숫자와 같은 방식으로 셉니다."""
    return Counter(m.replace(",", "") for m in NUMBER_WORD.findall(text))


def counted_numbers(read: Counter[str], ocr: Counter[str] | None) -> Counter[str]:
    """횟수까지 OCR과 맞춰 볼 판독 숫자와 그 횟수. OCR에는 있는데 판독에는 한 번도 없는 큰 숫자(오독 흔적)가 있을 때만,
    그 숫자와 자릿수가 같은 판독 숫자를 셉니다(같게 잘못 읽은 값은 보통 자릿수가 같음).
    판독 지시가 합친 칸 값을 해당하는 행마다 되풀이해 적게 해서, 흔적 없이 늘 횟수를 보면 합친 칸이 있는 표가 모두 불일치가 됐어요(2026-11-10 재검토)."""

    if not ocr:
        return Counter()

    lengths = {_digits(number) for number in ocr if _digits(number) >= COUNTED_DIGITS and not read[number]}

    return Counter({number: count for number, count in read.items() if _digits(number) >= COUNTED_DIGITS and _digits(number) in lengths})


def _ocr_has(number: str, ocr: Counter[str], counted: Counter[str] | None) -> bool:
    return ocr[number] >= max((counted or {}).get(number, 1), 1)


def _agrees(line: str, second: str, ocr: Counter[str] | None, known: str = "", counted: Counter[str] | None = None) -> bool:
    """처음 판독한 줄이 다른 판독들과 맞는지.
    표 행은 칸으로 비교합니다(2026-11-05 보강): 숫자 칸이 모두 같은 행이 다시 읽기에 있고 글 칸(단지·동 이름)이 같거나 한쪽에 없으면 맞음.
    줄 전체를 비교하면 띄어쓰기·합친 칸 적기 차이로 거짓 불일치가 납니다. OCR 숫자(ocr)가 있으면 행의 숫자 칸이 모두 OCR에도 있어야 맞음
    (같은 그림을 AI가 두 번 같게 잘못 읽은 250,600 → 250,500을 OCR은 바르게 읽음). 표 행이 아닌 줄은 줄 전체로 비교합니다.
    글 칸만 다르면 공고 본문 글자(known, 공백 뺀 판독 전 원문)로 정합니다(2026-11-06 보강, _attested). 실측 SH 강동구 청년창업가주택:
    숫자 칸은 두 판독이 모두 같고 단지 이름만 「암사도전숙」·「암사도전축」으로 달라 가격표 32행이 모두 사람 확인으로 감(본문에는 「암사도전숙」만 있음)."""
    cells = _cells(line)
    numbers = _numbers(cells) if cells else ()

    if not numbers:
        # 표 행이 아닌 줄도 숫자는 OCR과 맞춰 봐요(예전엔 이 줄들은 OCR을 건너뛰어, 두 판독이 같게 틀린 「소득 70%」도 지나갔음)
        words = [m.replace(",", "") for m in NUMBER_WORD.findall(line)]

        if ocr is not None and not all(_ocr_has(w, ocr, counted) for w in words):
            return False

        return _key(line) in {_key(other) for other in second.split("\n")}

    labels = _labels(cells)
    rows = [(_numbers(c), _labels(c), c) for c in map(_cells, second.split("\n")) if c]

    if not any(n == numbers and (lab == labels or not lab or not labels or _attested(cells, other, known)) for n, lab, other in rows):
        return False

    return ocr is None or all(_ocr_has(n, ocr, counted) for n in numbers)


def _attested(first_cells: list[str], second_cells: list[str], known: str) -> bool:
    """글 칸이 다를 때 처음 판독(원문에 붙이는 쪽)으로 정할 수 있는지: 칸 수·낱말 수가 같고, 다른 낱말마다 처음 판독 쪽은 공고 본문에 있고
    다시 읽기 쪽은 없음. 둘 다 본문에 있으면(1동·2동) 어느 쪽인지 정할 수 없고, 처음 판독 쪽이 본문에 없으면 그 글자를 그대로 붙이게 되므로 불일치.
    낱말은 띄어쓰기가 남은 칸 글자에서 나눕니다(「성내도전숙 나동」 → 성내도전숙·나동. 본문은 「성내도전숙 가동/나동」이라 붙여 쓰면 없음)."""
    first = [c for c in first_cells if c and not NUMBER_CELL.match(c)]
    second = [c for c in second_cells if c and not NUMBER_CELL.match(c)]

    if not known or len(first) != len(second):
        return False

    for a, b in zip(first, second, strict=True):
        words_a, words_b = LABEL_WORD.findall(a), LABEL_WORD.findall(b)

        if len(words_a) != len(words_b):
            return False

        if any(x != y and not (x in known and y not in known) for x, y in zip(words_a, words_b, strict=True)):
            return False

    return True


_OCR: Any = None


def _ocr_numbers(data: bytes, page_number: int) -> Counter[str] | None:
    """그림 영역의 숫자(쉼표 뺀 글자)를 OCR로 셉니다. 숫자만 쓰는 독립된 세 번째 판독(무료·결정적, AI와 실수 방식이 다름).
    OCR(RapidOCR, Apache-2.0, 선택 의존성 ocr)이 없거나 설정 EXTRACTION_IMAGE_OCR=false거나 실패하면 None(두 판독만 비교)."""
    global _OCR

    if os.getenv("EXTRACTION_IMAGE_OCR", "true").lower() == "false":
        return None

    try:
        if _OCR is None:
            from rapidocr_onnxruntime import RapidOCR

            _OCR = RapidOCR()

        result, _ = _OCR(_render(data, page_number))
    except Exception as error:  # 설치 안 됨·그리기 실패·OCR 오류: 두 판독만 비교
        log.info("그림 숫자 OCR을 쓰지 않습니다", extra={"error": f"{type(error).__name__}: {str(error)[:120]}"})

        return None

    found: Counter[str] = Counter()

    for _, text, _ in result or []:
        found.update(m.replace(",", "") for m in NUMBER_WORD.findall(text))

    return found or None


def _ocr_number_boxes(data: bytes, page_number: int) -> list[tuple[str, float, float]] | None:
    """OCR 숫자(쉼표 뺀 글자)와 그 글자 상자의 위·아래(RESOLUTION 그림의 화소). 세 번째 판독이 불일치 행의 위치를 찾는 데 씁니다."""
    global _OCR

    if os.getenv("EXTRACTION_IMAGE_OCR", "true").lower() == "false":
        return None

    try:
        if _OCR is None:
            from rapidocr_onnxruntime import RapidOCR

            _OCR = RapidOCR()

        result, _ = _OCR(_render(data, page_number))
    except Exception as error:
        log.info("그림 숫자 위치를 OCR로 찾지 못했습니다", extra={"error": f"{type(error).__name__}: {str(error)[:120]}"})

        return None

    found = []

    for box, text, _ in result or []:
        ys = [float(point[1]) for point in box]
        found += [(m.replace(",", ""), min(ys), max(ys)) for m in NUMBER_WORD.findall(text)]

    return found or None


def _row_band(numbers: set[str], boxes: list[tuple[str, float, float]]) -> tuple[float, float] | None:
    """그 행의 숫자 중 그림에 한 번만 나오는 것들의 상자로 행의 위·아래를 정합니다. 그런 숫자가 없거나 서로 다른 행에 있으면 None."""
    counts = Counter(number for number, _, _ in boxes)
    spots = [(top, bottom) for number, top, bottom in boxes if number in numbers and counts[number] == 1]

    if not spots:
        return None

    height = max(bottom - top for top, bottom in spots) or 1.0
    centers = [(top + bottom) / 2 for top, bottom in spots]

    if max(centers) - min(centers) > height:
        return None  # 한 행이 아님

    return min(top for top, _ in spots) - height * BAND_MARGIN, max(bottom for _, bottom in spots) + height * BAND_MARGIN


def _counterpart(cells: list[str], second: str) -> list[str] | None:
    """다시 읽기에서 같은 행(칸 수와 글 칸이 같고 숫자 칸이 있는 행)이 하나뿐이면 그 칸들."""
    rows = [c for c in map(_cells, second.split("\n")) if c and len(c) == len(cells) and _labels(c) == _labels(cells) and _numbers(c)]

    return rows[0] if len(rows) == 1 else None


def _settle(line: str, counterpart: list[str] | None, third: str, ocr: Counter[str]) -> str | None:
    """세 번째 판독으로 불일치 표 행을 정합니다(엄격). 처음 판독이 맞으면 그 줄, 다시 읽기가 맞으면 다시 읽기 칸으로 만든 줄, 못 정하면 None.
    - 처음 판독: 세 번째 판독에 숫자 칸이 모두 같은 행이 있고, 그 숫자가 모두 OCR에도 있음(지금 두 판독 + OCR이 맞는 기준과 같음)
    - 다시 읽기: 같은 행의 숫자가 세 번째 판독과 같고 모두 OCR에 있으며, 처음 판독에만 있는 숫자는 OCR에 하나도 없음
    그림 숫자는 여러 번 읽어도 같은 쪽으로 틀릴 수 있어(8과 6) AI 판독끼리 맞는 것만으로는 정하지 않습니다."""
    cells = _cells(line)
    numbers = _numbers(cells) if cells else ()

    if not numbers:
        return None

    rows = [_numbers(c) for c in map(_cells, third.split("\n")) if c]

    if numbers in rows and all(ocr[n] > 0 for n in numbers):
        return line

    other = _numbers(counterpart) if counterpart else ()
    only_first = set(numbers) - set(other)

    if other and other != numbers and other in rows and all(ocr[n] > 0 for n in other) and only_first and all(ocr[n] == 0 for n in only_first):
        return "| " + " | ".join(counterpart or []) + " |"

    return None


def _third_reading(
    model: ExtractionModel,
    request: ModelRequest,
    targets: list[tuple[str, str, bytes, int]],
    texts: dict[int, str],
    disputes: list[tuple[int, str, Counter[str] | None]],
    second: dict[int, str],
    run: ExtractionRun,
) -> list[tuple[int, str, Counter[str] | None]]:
    """5단계 세 번째 판독: 불일치 표 행마다 OCR로 그 행의 위치를 찾아 크게 잘라 한 번에 읽고, _settle로 정한 행은 불일치에서 뺍니다.
    다시 읽기가 맞으면 판독 글자(texts)의 그 줄을 바꿉니다. OCR이 없거나 위치를 못 찾았거나 정하지 못한 행은 그대로 불일치(사람 확인)."""
    crops: list[ModelImage] = []
    listing, owners = [], []
    boxes: dict[int, list[tuple[str, float, float]] | None] = {}

    for position, (index, line, ocr) in enumerate(disputes):
        cells = _cells(line)

        if ocr is None or not cells or not _numbers(cells):
            continue

        _, name, data, page = targets[index - 1]

        if index not in boxes:
            boxes[index] = _ocr_number_boxes(data, page)

        counterpart = _counterpart(cells, second.get(index, ""))
        band = _row_band(set(_numbers(cells)) | set(_numbers(counterpart) if counterpart else ()), boxes[index] or [])

        if band is None:
            continue

        try:
            crops.append(ModelImage(f"그림 {len(crops) + 1}", "image/png", _render_band(data, page, band)))
        except Exception as error:  # 그리기 실패는 그 행만 불일치로 둠
            log.warning("불일치 행을 잘라 그리지 못했습니다", extra={"error": str(error)[:200]})
            continue

        listing.append(f"- 그림 {len(crops)}: {name} {page}쪽 표의 한 행 부근(크게 자름)")
        owners.append((position, counterpart))

    if not crops:
        return disputes

    third = dataclasses.replace(
        request,
        call_name=THIRD_CALL,
        user="# 첨부 그림\n" + "\n".join(listing),
        images=tuple(crops),
        max_output_tokens=output_limit(THIRD_CALL, THIRD_OUTPUT_TOKENS),
    )
    answer = _read(model, third, run)
    readings = {page["image"]: _clean(page["text"]) for page in (answer or {}).get("pages", []) if 1 <= page["image"] <= len(crops)}
    settled = set()

    for number, (position, counterpart) in enumerate(owners, start=1):
        index, line, ocr = disputes[position]
        result = _settle(line, counterpart, readings.get(number, ""), ocr or Counter())

        if result is None or (result != line and texts[index].count(line) != 1):
            continue

        texts[index] = texts[index].replace(line, result)
        settled.add(position)
        how = "처음 판독" if result == line else "다시 읽기로 바꿈"
        run.notes.append(f"그림 판독 세 번째 판독으로 정함({how}): {result[:120]}")

    return [dispute for position, dispute in enumerate(disputes) if position not in settled]


def _read(model: ExtractionModel, request: ModelRequest, run: ExtractionRun) -> dict[str, Any] | None:
    """판독 호출 한 번. 실패·잘림·형식 오류면 None(기록은 run에)."""
    name = request.call_name

    try:
        response = model.complete(request)
    except ModelError as error:
        run.attempts.append(CallAttempt(name, PROMPT_VERSION, False, None, None, None, None, None, str(error)))
        run.failed_calls.append((name, str(error)))

        return None

    run.attempts.append(
        CallAttempt(
            name,
            PROMPT_VERSION,
            False,
            response.model_id,
            response.stop_reason.value,
            response.input_tokens,
            response.output_tokens,
            response.cached_input_tokens,
            None,
            response.cache_write_tokens,
        )
    )
    run.raw_responses.append((name, response.raw_text))

    try:
        answer = _parse(response.raw_text) if response.stop_reason is StopReason.END else None
    except ValueError:
        answer = None

    if answer is None or schema_errors(answer, SCHEMA) is not None:
        run.failed_calls.append((name, "그림 판독 응답을 읽지 못했습니다."))

        return None

    return answer


def _check_read(model: ExtractionModel, request: ModelRequest, targets: list[tuple[str, str, bytes, int]], run: ExtractionRun) -> dict[int, str]:
    """다시 읽기: 그림마다 크게 그린 위·아래 조각을 따로 읽어, 원래 그림 번호 → 옮긴 글자(조각 글자를 이어 붙임). 실패하면 빈 사전."""
    owner, images, listing = [], [], []

    try:
        for index, (_, name, data, page) in enumerate(targets, start=1):
            for part, tile in zip(("위", "가운데", "아래"), _render_tiles(data, page), strict=False):
                images.append(ModelImage(f"그림 {len(images) + 1}", "image/png", tile))
                listing.append(f"- 그림 {len(images)}: {name} {page}쪽 {part} 부분(앞뒤 그림과 몇 줄 겹침)")
                owner.append(index)
    except Exception as error:  # 그리기 실패는 다시 읽기 실패와 같게(모든 줄 불일치)
        log.warning("다시 읽을 그림을 그리지 못했습니다", extra={"error": str(error)[:200]})

        return {}

    check = dataclasses.replace(
        request,
        call_name=CHECK_CALL,
        user="# 첨부 그림\n" + "\n".join(listing),
        images=tuple(images),
        max_output_tokens=output_limit(CHECK_CALL, MAX_OUTPUT_TOKENS),
    )
    answer = _read(model, check, run)
    second: dict[int, str] = {}

    for page in (answer or {}).get("pages", []):
        if 1 <= page["image"] <= len(owner):
            index = owner[page["image"] - 1]
            second[index] = "\n".join(x for x in (second.get(index, ""), _clean(page["text"])) if x)

    return second


def read_image_tables(
    material: ExtractionMaterial, context: TrustedContext, model: ExtractionModel
) -> tuple[ExtractionMaterial, TrustedContext, ExtractionRun | None]:
    """그림 쪽이 없거나 원문이 PDF 글자가 아니면 그대로 돌려줍니다. 판독한 글자가 있으면 원문과 문서 해시를 바꾼 새 자료를 돌려줍니다."""
    targets = image_targets(material)

    if not targets or material.text_document_id != "pdf-text":
        return material, context, None

    run = ExtractionRun()

    try:
        images = tuple(ModelImage(f"그림 {i}", "image/png", _render(data, page)) for i, (_, _, data, page) in enumerate(targets, start=1))
    except Exception as error:  # 그리기 실패는 판독 없이 진행합니다(그림 표 의심 검사가 사람 확인으로 보냄)
        log.warning("그림 쪽을 그리지 못했습니다", extra={"error": str(error)[:200]})

        return material, context, None

    listing = "\n".join(f"- 그림 {i}: {name} {page}쪽" for i, (_, name, _, page) in enumerate(targets, start=1))
    request = ModelRequest(
        prompt_version=PROMPT_VERSION,
        call_name="image_text",
        system="그림 속 글자를 정확히 옮기는 판독기입니다.",
        user=f"# 첨부 그림\n{listing}",
        instructions=INSTRUCTIONS,
        output_schema=SCHEMA,
        max_output_tokens=output_limit("image_text", MAX_OUTPUT_TOKENS),
        images=images,
    )
    answer = _read(model, request, run)

    if answer is None:
        return material, context, run

    # 같은 그림을 한 번 더 따로 읽어 줄마다 맞춰 봅니다(2026-11-05: 실행마다 250,600을 250,500으로 읽기도 함 — 한 번 읽은 값은 오독을 걸러 낼 수 없음)
    # 두 판독이 다른 줄은 불일치 묶음에 적어 두고, 그 줄을 근거로 한 값은 검증기가 사람 확인으로 보냅니다(verify/consistency)
    # 다시 읽기에 실패하면 모든 줄이 불일치입니다
    second = _check_read(model, request, targets, run)

    known = "".join(material.text.split())  # 판독 전 원문(PDF 글자층): 두 판독의 글 칸이 다를 때 어느 쪽이 맞는지 정하는 데 씀
    texts: dict[int, str] = {}
    disputes: list[tuple[int, str, Counter[str] | None]] = []  # (그림 번호, 불일치 줄, OCR 숫자)

    for page in answer["pages"]:
        index, text = page["image"], _clean(page["text"])

        if text and 1 <= index <= len(targets):
            texts[index] = text
            numbers = _ocr_numbers(targets[index - 1][2], targets[index - 1][3])
            counted = counted_numbers(reading_numbers(text), numbers)
            disputes += [
                (index, line, numbers) for line in text.split("\n") if line.strip() and not _agrees(line, second.get(index, ""), numbers, known, counted)
            ]

    if disputes and os.getenv(THIRD_ENV, "").lower() == "true":
        disputes = _third_reading(model, request, targets, texts, disputes, second, run)

    blocks = [f"{BLOCK_HEAD}{targets[index - 1][1]} {targets[index - 1][3]}쪽 {BLOCK_NOTE} ===\n{text}" for index, text in texts.items()]
    disputed = [line for _, line, _ in disputes]

    if not blocks:
        return material, context, run

    if disputed:
        blocks.append(f"{DISPUTED_HEAD}\n" + "\n".join(DISPUTED_LINE + line.replace("|", DISPUTED_BAR) for line in disputed))

    text = "\n".join([material.text, *blocks])
    documents = copy.deepcopy(list(context.documents))

    for document in documents:
        if document["id"] == material.text_document_id:
            document["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
            document["name"] = f"{document['name']} + 그림 판독"

    return dataclasses.replace(material, text=text), dataclasses.replace(context, documents=tuple(documents)), run
