"""V2 섹션 담당 에이전트: 쓰기 도구가 넣는 즉시 형식·근거를 검사하고, 검증 미들웨어가 바뀐 차례마다 결과를 알리고,
담당들이 같은 앞부분(지시·도구·원문)으로 도구로 쌓은 항목이 V1과 같은 결과로 게시됨. 유료 호출 없음."""

import json
from types import SimpleNamespace

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool

from mujuthaek_extraction.contracts import tools
from mujuthaek_extraction.model import RecordedModel
from mujuthaek_extraction.model.factory import NoticeModels
from mujuthaek_extraction.model.pricing import Budget
from mujuthaek_extraction.v2 import graph
from mujuthaek_extraction.v2.agents import section
from mujuthaek_extraction.v2.agents.cut import CutCallMiddleware, complete_items
from mujuthaek_extraction.v2.agents.verify import VerifyMiddleware, omission_report
from mujuthaek_extraction.v2.agents.verify import report as verify_report
from mujuthaek_extraction.v2.contract import NOTICE_SCOPE
from mujuthaek_extraction.v2.criteria import criteria_chunks
from mujuthaek_extraction.v2.document import parse
from mujuthaek_extraction.v2.llm import retry
from mujuthaek_extraction.v2.tools.typed import add_tool
from mujuthaek_extraction.v2.tools.typed import item_schema as typed_item_schema
from mujuthaek_extraction.v2.tools.write import WRITE_TOOLS, SectionContext, SectionDraft
from tests.support.events import raw_event
from tests.support.helpers import ai_part, every_call, example, source_for
from tests.v2.test_v2_contract import sparse
from tests.v2.test_v2_criteria import condition, criteria_text
from tests.v2.test_v2_document import TEXT, ToolCallingFake
from tests.v2.test_v2_llm import FlakyFake
from tests.worker.test_pipeline import answers, run


def call(name, **args):
    return {"name": name, "args": args, "id": f"{name}-{len(json.dumps(args))}"}


def test_write_tools_check_each_item_at_once_and_keep_judged_sections():
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    turn = AIMessage(
        content="",
        tool_calls=[
            call("add_schedules", items=[{**schedule, "evidence": ["p1.2"]}, {**schedule, "id": "bad", "evidence": ["p9.9"]}]),
            call("update_item", section="eligibility", item_id="x", changes={}),
            call("update_item", section="schedules", item_id="nope", changes={}),
            call("set_coverage", section="schedules", status="PARTIAL", reason="표 끝 행을 못 읽었어요."),
        ],
    )
    later = AIMessage(  # 한 차례의 도구는 동시에 실행되므로 방금 넣은 항목의 누락은 다음 차례에
        content="",
        tool_calls=[call("report_missing", section="schedules", item_id="apply", field="startsAt", reason="TO_BE_ANNOUNCED", description="추후 알려요.")],
    )
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    tools = [add_tool("schedules", ("text",)), *WRITE_TOOLS]
    agent = create_agent(ToolCallingFake(messages=iter([turn, later, AIMessage(content="끝")])), tools=tools, context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    answers = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert answers[0]["added"] == ["apply"] and answers[0]["failed"][0]["id"] == "bad" and "p9.9" in answers[0]["failed"][0]["errors"][0]
    assert answers[1]["error"] == "NOT_MY_SECTION" and answers[2]["error"] == "UNKNOWN_ITEM"
    assert draft.coverage["schedules"] == {"status": "PARTIAL", "reason": "표 끝 행을 못 읽었어요."}
    assert draft.missing_for("schedules") == [{"target": "/schedules/0/startsAt", "reason": "TO_BE_ANNOUNCED", "description": "추후 알려요."}]
    assert draft.version == 4  # 넣기·거절된 넣기·상태·누락 기록마다 판이 바뀜(실패한 고치기는 그대로)
    assert list(draft.rejected) == [("schedules", "bad")]  # 거절된 항목은 다시 넣을 때까지 남음
    judged = SectionDraft(("eligibility",))
    refused = create_agent(
        ToolCallingFake(
            messages=iter(
                [
                    AIMessage(content="", tool_calls=[call("set_coverage", section="eligibility", status="NOT_IN_SOURCE", reason="없음")]),
                    AIMessage(content="끝"),
                ]
            )
        ),
        tools=list(WRITE_TOOLS),
        context_schema=SectionContext,
    ).invoke({"messages": [HumanMessage("자격")]}, context=SectionContext(document=parse(TEXT), draft=judged, documents=("text",)))
    assert json.loads(refused["messages"][2].content)["error"] == "NOT_ALLOWED" and judged.coverage == {}


def test_original_text_must_be_the_source_as_written_and_is_filled_when_left_out():
    condition = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k not in ("quoteRefs", "originalText")})
    turn = AIMessage(
        content="",
        tool_calls=[
            call("add_eligibility", items=[{**condition, "id": "filled", "evidence": ["p1.3"]}]),
            call("add_eligibility", items=[{**condition, "id": "rewritten", "originalText": "소득이 150% 이하인 사람", "evidence": ["p1.3"]}]),
        ],
    )
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    agent = create_agent(
        ToolCallingFake(messages=iter([turn, AIMessage(content="끝")])), tools=[add_tool("eligibility", ("text",))], context_schema=SectionContext
    )
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    answers = {m.tool_call_id: json.loads(m.content) for m in result["messages"] if m.type == "tool"}
    assert [row["originalText"] for row in draft.items["eligibility"]] == ["■ 소득 : 150% 이하"]  # 비운 것은 첫 근거의 원문으로
    rejected = answers[turn.tool_calls[1]["id"]]["failed"][0]
    assert rejected["id"] == "rewritten" and rejected["errors"][0].startswith("/originalText: 원문에 그대로 있는 글이 아닙니다")


def test_original_text_inside_parts_is_checked_when_added_and_the_refusal_names_the_part_and_the_closest_source_line():
    # 2026-11-06 5건 재측정 bmc-72: 원문 한 줄을 예외 둘로 나누며 가운데를 뺀 글을 예외 originalText로 적음. 넣을 때는 하위 칸을 보지 않았고,
    # 검증 결과는 「exceptions/3」 순번만 알려 담당이 다른 예외를 고친 뒤 그만둠 → 소득·자산 기준이 사람 확인으로
    text = "\n".join(["--- 1쪽 ---", "■ 소득 : 70% 이하", "- 자녀별 가산 : 1명 10%p, 2명 이상 20%p"])
    income = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][2].items() if k not in ("quoteRefs", "originalText")})

    def item(item_id, written):
        exception = {**income["exceptions"][0], "id": f"{item_id}-two", "originalText": written, "evidence": ["p1.2"]}
        return {**income, "id": item_id, "evidence": ["p1.1"], "exceptions": [exception]}

    turn = AIMessage(content="", tool_calls=[call("add_eligibility", items=[item("joined", "- 자녀별 가산 : 2명 이상 20%p"), item("part", "2명 이상 20%p")])])
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(text), draft=draft, documents=("text",))
    agent = create_agent(
        ToolCallingFake(messages=iter([turn, AIMessage(content="끝")])), tools=[add_tool("eligibility", ("text",))], context_schema=SectionContext
    )
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    answer = json.loads(next(m.content for m in result["messages"] if m.type == "tool"))
    assert answer["added"] == ["part"]  # 한 줄의 이어진 일부는 원문 그대로
    failed = answer["failed"][0]
    assert failed["id"] == "joined" and failed["errors"][0].startswith("/exceptions/0/originalText(joined-two): 「- 자녀별 가산 : 2명 이상 20%p」")
    assert "가장 비슷한 원문 p1.2 「- 자녀별 가산 : 1명 10%p, 2명 이상 20%p」" in failed["errors"][0]
    assert draft.rejected == {("eligibility", "joined"): failed["errors"]}


def test_an_exception_left_without_original_text_is_filled_from_its_own_evidence_when_added_or_changed():
    # 2026-11-07 유료 확인 dudc-8934: 가산표 행을 예외로 넣으며 originalText를 「2인 1인 120%」처럼 줄여 적어 거절 → 고치는 데 차례 2번을 써 호출 상한에 끊김
    text = "\n".join(["--- 1쪽 ---", "■ 소득 : 70% 이하", "- 자녀별 가산 : 1명 10%p, 2명 이상 20%p"])
    income = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][2].items() if k not in ("quoteRefs", "originalText")})
    bare = {k: v for k, v in income["exceptions"][0].items() if k != "originalText"}
    added = {**income, "id": "added", "evidence": ["p1.1"], "exceptions": [{**bare, "id": "own", "evidence": ["p1.2"]}]}
    orphan = {**income, "id": "orphan", "evidence": ["p1.1"], "exceptions": [{**bare, "id": "none"}]}  # 예외 근거가 없으면 항목 근거로 채우지 않음
    turns = [
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[added, orphan])]),
        AIMessage(
            content="",
            tool_calls=[call("update_item", section="eligibility", item_id="added", changes={"exceptions": [{**bare, "id": "later", "evidence": ["p1.2"]}]})],
        ),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(text), draft=draft, documents=("text",))
    tools = [add_tool("eligibility", ("text",)), *WRITE_TOOLS]
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=tools, context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    answers = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert answers[0]["added"] == ["added"] and [f["id"] for f in answers[0]["failed"]] == ["orphan"]
    assert "'originalText' 칸이 필요합니다(이 예외에 evidence를 붙이면" in answers[0]["failed"][0]["errors"][0]
    assert answers[1] == {"ok": "eligibility/added 고침"}  # 고치며 넣은 예외도 채움
    [exception] = draft.items["eligibility"][0]["exceptions"]
    assert exception["id"] == "later" and exception["originalText"] == "- 자녀별 가산 : 1명 10%p, 2명 이상 20%p"


def test_original_text_copied_from_a_table_reading_aid_becomes_the_row_as_written():
    # 2026-11-07 유료 확인 dudc-8934: 기준표 행 누락 메모가 보여 준 읽기 도움 줄(↳, 원문 아님) 「2인 1인 — 적용 소득기준 120%」을 담당이
    # 예외 originalText로 적어 거절 → 고치는 데 차례를 씀
    from mujuthaek_extraction.v2.contract import fill_original_text

    text = "\n".join(
        [
            "--- 1쪽 ---",
            "■ 소득 : 100% 이하",
            "[표 1-1]",
            "| 구분 | 가구원 수 | 적용 소득기준 |",
            "| 대학생 | 2인 | 120% |",
            "  ↳ 대학생 2인 — 적용 소득기준 120%",
            "| 청년 | 2인 | 120% |",
            "  ↳ 청년 2인 — 적용 소득기준 120%",
        ]
    )
    document = parse(text)
    income = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][2].items() if k not in ("quoteRefs", "originalText")})
    bare = {k: v for k, v in income["exceptions"][0].items() if k != "originalText"}

    def written(original, **exception):
        item = {**income, "id": "a", "evidence": ["p1.1"], "exceptions": [{**bare, "id": "e", "originalText": original, **exception}]}
        return fill_original_text("eligibility", item, document)["exceptions"][0]["originalText"]

    assert written("대학생 2인 — 적용 소득기준 120%") == "대학생 2인 120%"  # 도움 줄 하나에만 있는 글은 그 행의 원문으로
    assert written("2인 — 적용 소득기준 120%", evidence=["t1-1.r2"]) == "청년 2인 120%"  # 두 행에 있으면 근거로 든 행
    assert written("2인 — 적용 소득기준 120%") == "2인 — 적용 소득기준 120%"  # 근거가 없으면 정할 수 없어 그대로(넣기 검사가 거절)
    assert written("■ 소득 : 100% 이하") == "■ 소득 : 100% 이하"  # 원문 그대로면 바꾸지 않음
    item = {**income, "id": "b", "originalText": "청년 2인 — 적용 소득기준 120%", "evidence": ["t1-1.r2"]}
    assert fill_original_text("eligibility", item, document)["originalText"] == "청년 2인 120%"  # 항목 originalText도 같음


def test_a_problem_inside_a_part_of_an_item_names_the_part_too():
    candidate = {"eligibility": [{"id": "income", "exceptions": [{"id": "one"}, {"id": "two", "when": {"status": "STRUCTURED"}}]}]}
    assert section._item_of(candidate, "/eligibility/0/exceptions/1/originalText") == {"item": "income", "inner": "two"}
    assert section._item_of(candidate, "/eligibility/0/exceptions/1/when/status") == {"item": "income", "inner": "two"}
    assert section._item_of(candidate, "/eligibility/0/rule") == {"item": "income"}
    assert section._item_of(candidate, "/eligibility/0/exceptions/9") == {"item": "income"}


def test_verification_is_reported_after_each_turn_that_changed_the_draft_and_a_problem_left_after_a_fix_is_marked_again():
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    turns = [
        AIMessage(
            content="", tool_calls=[call("add_schedules", items=[{**schedule, "id": "first", "evidence": ["p1.2"]}, {**schedule, "evidence": ["p1.2"]}])]
        ),
        AIMessage(content="", tool_calls=[call("remove_item", section="schedules", item_id="first")]),  # 앞 항목을 빼 순번이 바뀜
        AIMessage(content="", tool_calls=[call("update_item", section="schedules", item_id="nope", changes={})]),  # 실패: 초안 그대로
        AIMessage(content="끝"),
    ]
    checked = []
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))

    def check():
        checked.append(draft.version)
        index = next(i for i, row in enumerate(draft.items["schedules"]) if row["id"] == "apply")

        return [{"code": "VALUE_NOT_IN_QUOTE", "target": f"/schedules/{index}/startsAt", "item": "apply", "description": "값이 인용에 없어요."}]

    context.check = check
    agent = create_agent(
        ToolCallingFake(messages=iter(turns)),
        tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS],
        middleware=[VerifyMiddleware()],
        context_schema=SectionContext,
    )
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    reports = [m.content for m in result["messages"] if m.type == "human" and m.content.startswith("# 검증 결과")]
    assert checked == [2, 3] and len(reports) == 2  # 바뀐 차례 다음에만(실패한 고치기 뒤에는 다시 보지 않음)
    assert '"schedules": 2' in reports[0] and '"item": "apply"' in reports[0] and '"다시"' not in reports[0]
    assert '"schedules": 1' in reports[1] and '"다시": true' in reports[1]  # 순번이 바뀌어도 같은 항목의 같은 문제
    assert "## 고칠 것 1개" in reports[0] and "다른 방법으로 한 번 더" in reports[0]  # 값이 인용에 없음 = 근거 오류(고칠 것)
    traced = section._trace(result["messages"])
    assert "VALUE_NOT_IN_QUOTE" in traced[0]["verify"] and "verify" in traced[1] and "verify" not in traced[2]


def test_format_errors_that_make_the_assembler_drop_items_or_the_whole_answer_are_reported():
    draft = SectionDraft(("schedules",), items={"schedules": [{"id": "apply"}]})
    part = {
        "quotes": [{"ref": "q1", "documentId": "text", "text": ""}],
        "schedules": [{"id": "apply", "kind": "NOT_A_KIND"}],
        "coverage": {"schedules": {"status": "EXTRACTED", "reason": None}},
        "missingFields": [],
    }
    found = section._format_problems([part], draft)
    whole = [f for f in found if f["target"].startswith("/quotes")]
    assert whole and all("응답 전체를" in f["description"] for f in whole)
    item = [f for f in found if f["target"].startswith("/schedules/0")]
    assert item and all(f["item"] == "apply" and "이 항목을" in f["description"] for f in item)


def test_section_agents_share_one_prefix_add_items_with_typed_tools_and_the_notice_is_published_like_v1(monkeypatch):
    recorded = answers()

    # 구조(공고·위치·공급)는 V1 방식(공급표 코드 + 한 번 호출)이라 시험에서는 그 결과를 꽂음
    monkeypatch.setattr(graph, "AGENTS", {"structure": lambda spec, state, rt: ([json.loads(recorded["structure"][0])], [])})
    part = ai_part(example("housing"))
    line = "p1.1"  # 예시 원문은 한 줄이고 예시의 인용은 그 줄 전체

    def items(name):
        rows = [part[name]] if name == "notice" else part[name]
        return [{**sparse({k: v for k, v in row.items() if k != "quoteRefs"}), "evidence": [line]} for row in rows]

    sections = {
        "schedules": ("schedules", "guidance"),
        "eligibility": ("eligibility",),
        "selection": ("selectionRules",),
        "documents": ("requiredDocuments",),
    }
    prefixes, lengths = [], {}

    class Recording(ToolCallingFake):
        """받은 앞부분(지시·첫 메시지·도구 이름)을 적어 두는 가짜 모델."""

        def bind_tools(self, tools, **kwargs):
            self.__dict__["tool_names"] = tuple(getattr(t, "name", None) or t["function"]["name"] for t in tools)
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            prefixes.append((messages[0].content, messages[1].content, self.__dict__.get("tool_names", ())))
            lengths.setdefault(self.__dict__.get("agent"), len(messages))

            return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)

    def script(name):
        if name == section.PRIME:  # 데우기가 도구를 불러도 실행하지 않고 끝냄
            return iter([AIMessage(content="", tool_calls=[call("add_schedules", items=[])])])

        adds = [call(f"add_{s}", **({"item": items(s)[0]} if s == "notice" else {"items": items(s)})) for s in sections[name]]
        usage = {"input_tokens": 1_000, "output_tokens": 100, "total_tokens": 1_100}

        return iter([AIMessage(content="", tool_calls=adds, usage_metadata=usage), AIMessage(content="다 넣었어요.")])

    def chat(name, **kwargs):
        model = Recording(messages=script(name))
        model.__dict__["agent"] = name

        return model

    models = NoticeModels(RecordedModel({}, "local"), None, Budget("gpt-6-luna", 0.5), {"primary": "local"}, chat=chat)
    outcome = run(raw_event(), models)
    assert outcome.status == "COMPLETED" and outcome.error is None
    assert tools().validate(outcome.event, "events/extraction.completed.v1.json") == []
    calls = outcome.usage["v2"]["calls"]
    assert [c["agent"] for c in calls].count(section.PRIME) == 1 and {c["agent"] for c in calls} == {*sections, section.PRIME}
    assert len(calls) == 2 * len(sections) + 1  # 캐시 데우기 1번 + 담당마다 넣기·끝 2번(검증은 미들웨어가 차례를 쓰지 않고)

    # 데우기와 모든 담당이 같은 앞부분: 지시·첫 메시지(원문 전체)·도구 목록(모든 담당 섹션의 add 도구 + 쓰기 도구)
    assert len(set(prefixes)) == 1 and prefixes[0][1].startswith("# 원문") and "p1.1 " in prefixes[0][1]

    # 데우기 요청은 원문 메시지에서 끝남(OpenAI 캐시는 앞 요청이 끝난 곳까지 다시 씀), 담당은 그 뒤에 맡은 일
    assert lengths[section.PRIME] == 2 and {lengths[name] for name in sections} == {3}
    assert prefixes[0][2][:5] == ("add_schedules", "add_guidance", "add_eligibility", "add_selectionRules", "add_requiredDocuments")
    traces = {t["agent"]: t for t in outcome.usage["v2"]["traces"]}
    assert set(traces) == set(sections) and traces["eligibility"]["turns"][0]["calls"][0]["name"] == "add_eligibility"
    assert "남은 문제가 없습니다" in traces["eligibility"]["turns"][0]["verify"]  # 넣은 차례 다음 검증 결과(문제 없음)
    assert traces["eligibility"]["draft"]["items"]["eligibility"][0]["evidence"] == [line]  # 마지막 초안을 기록


def test_lost_values_the_verifier_moved_to_notes_are_reported_to_the_agent(monkeypatch):
    # 판정 섹션 밖의 근거 문제는 검증기가 메모로 내리고 항목을 뺌 → 담당에게는 검토 이슈처럼 알림(고칠 수 없는 표시는 빼고)
    quality = {
        "reviewIssues": [{"code": "VALUE_NOT_IN_QUOTE", "target": "/selectionRules/0/points", "description": "값이 인용에 없어요."}],
        "notes": [
            {"code": "ITEM_DROPPED_NO_EVIDENCE", "target": "/selectionRules", "description": "근거를 확인하지 못한 항목 1개를 뺐습니다: 50점"},
            {"code": "IMAGE_TRANSCRIBED_VALUES", "target": "/selectionRules", "description": "그림 판독 글자를 근거로 썼어요."},
            {"code": "EVIDENCE_AMBIGUOUS", "target": "/schedules/0", "description": "다른 담당의 섹션"},
        ],
    }
    candidate = {"selectionRules": [{"id": "score-1"}], "quality": quality}
    monkeypatch.setattr(section.pipeline, "evaluate_parts", lambda *args: SimpleNamespace(candidate=candidate, contract_errors=[]))
    spec = SimpleNamespace(name="selection", sections=("selectionRules",))
    state = {"document": parse(TEXT), "material": None, "context": None, "parts": []}
    found = section._issues(spec, SectionDraft(("selectionRules",)), state, None, ("text",))
    assert [(f["code"], f.get("item")) for f in found] == [("VALUE_NOT_IN_QUOTE", "score-1"), ("ITEM_DROPPED_NO_EVIDENCE", None)]


def test_contract_errors_that_the_last_cleanup_would_act_on_are_reported_to_fix_with_how(monkeypatch):
    # 2026-11-07 23건 재조립 sh-310976: 담당이 넣은 소득 70% 조건식이 기준 연도·버전이 비어 마지막 계약 정리에서 원문만 남음(담당은 받지 못했음)
    candidate = {"eligibility": [{"id": "income", "rule": {}}], "quality": {"reviewIssues": [], "notes": []}}
    errors = ["INCOMPLETE_INCOME_BENCHMARK /eligibility/0/rule/expression", "UNRESOLVED_SCOPE /schedules/0/scope"]
    monkeypatch.setattr(section.pipeline, "evaluate_parts", lambda *args: SimpleNamespace(candidate=candidate, contract_errors=errors))
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",))
    state = {"document": parse(TEXT), "material": None, "context": None, "parts": []}
    found = section._issues(spec, SectionDraft(("eligibility",)), state, None, ("text",))
    assert [(f["code"], f["target"], f.get("item")) for f in found] == [("CONTRACT_INCOMPLETE_INCOME_BENCHMARK", "/eligibility/0/rule/expression", "income")]
    text = verify_report(SectionDraft(("eligibility",)), found)
    assert "## 고칠 것 1개" in text and "referenceVersion에 원문의 기준 표현" in text


def test_finish_ends_without_another_model_call_unless_verification_finds_a_new_problem():
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    add = call("add_schedules", items=[{**schedule, "evidence": ["p1.2"]}])

    def agent_run(turns, issues_by_version):
        draft = SectionDraft(("schedules",))
        context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
        context.check = lambda: issues_by_version.get(draft.version, [])
        agent = create_agent(
            ToolCallingFake(messages=iter(turns)),
            tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS],
            middleware=[VerifyMiddleware()],
            context_schema=SectionContext,
        )
        result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)

        return draft, [m for m in result["messages"] if m.type == "ai"]

    # 넣기와 끝내기를 한 차례에: 검증에 문제가 없으면 모델을 다시 부르지 않음
    draft, said = agent_run([AIMessage(content="", tool_calls=[add, call("finish", summary="일정 1개를 넣었어요.")]), AIMessage(content="불리면 안 됨")], {})
    assert len(said) == 1 and draft.finished == "일정 1개를 넣었어요." and len(draft.items["schedules"]) == 1

    # 새 문제가 나오면 끝내기를 거두고 알림 → 고친 뒤 다시 끝내기: 남은 문제가 앞서 알린 확인할 것뿐이면 끝(고칠 것은 아래 시험)
    issue = {"code": "EXCEPTION_SUSPECTED", "target": "/schedules/0/startsAt", "item": "apply", "description": "기준값 뒤에 다른 기준값이 있어요."}
    turns = [
        AIMessage(content="", tool_calls=[add, call("finish", summary="다 넣었어요.")]),
        AIMessage(
            content="", tool_calls=[call("update_item", section="schedules", item_id="apply", changes={"label": "접수"}), call("finish", summary="고쳤어요.")]
        ),
        AIMessage(content="불리면 안 됨"),
    ]
    draft, said = agent_run(turns, {1: [issue], 2: [issue]})
    assert len(said) == 2 and draft.finished == "고쳤어요."


def test_finishing_while_a_fix_shown_only_once_is_left_is_sent_back_once_marked_again():
    # 2026-11-08 최종 비교 bmc-106: 거절된 조건 3개의 고치기가 모두 실패한 차례에 finish도 불러, 담당은 실패를 못 보고 끝나 28값이 빠짐
    # (23건 중 5개 담당이 같은 꼴). 한 번만 알린 고칠 것이 남았으면 「다시」로 한 번 더 알리고, 그 뒤에도 남으면 끝냄
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    kept, later = {**schedule, "id": "kept", "evidence": ["p1.2"]}, {**schedule, "id": "later"}

    def agent_run(*turns, check=None):
        draft = SectionDraft(("schedules",))
        context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
        context.check = check or (lambda: section._not_added(draft))
        agent = create_agent(
            ToolCallingFake(messages=iter([*turns, AIMessage(content="불리면 안 됨")])),
            tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS],
            middleware=[VerifyMiddleware()],
            context_schema=SectionContext,
        )
        result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
        reports = [m.content for m in result["messages"] if m.type == "human" and m.content.startswith("# 검증 결과")]

        return draft, reports, [m for m in result["messages"] if m.type == "ai"]

    add = AIMessage(content="", tool_calls=[call("add_schedules", items=[kept, later])])
    failed = AIMessage(
        content="", tool_calls=[call("update_item", section="schedules", item_id="later", changes={"evidence": ["p9.9"]}), call("finish", summary="고쳤어요.")]
    )
    fixed = AIMessage(
        content="",
        tool_calls=[call("update_item", section="schedules", item_id="later", changes={"evidence": ["p1.2"]}), call("finish", summary="고쳐 넣었어요.")],
    )

    # 고치기가 실패한 차례의 끝내기는 거두고 「다시」로 알림 → 다른 방법으로 고쳐 넣고 끝냄
    draft, reports, said = agent_run(add, failed, fixed)
    assert len(said) == 3 and len(reports) == 2 and '"다시": true' in reports[1] and '"item": "later"' in reports[1]
    assert [row["id"] for row in draft.items["schedules"]] == ["kept", "later"] and draft.finished == "고쳐 넣었어요."

    # 「다시」로 알린 뒤에도 그대로 두고 끝내면 끝(한 번만 돌려보냄)
    draft, reports, said = agent_run(add, failed, AIMessage(content="", tool_calls=[call("finish", summary="원문상 그대로 둬요.")]))
    assert len(said) == 3 and len(reports) == 2 and draft.finished == "원문상 그대로 둬요." and ("schedules", "later") in draft.rejected

    # 확인할 것(의심 경고)만 남았거나, 담당이 PARTIAL로 적은 섹션의 범위 미완료면 돌려보내지 않음
    partial = AIMessage(
        content="",
        tool_calls=[call("add_schedules", items=[kept]), call("set_coverage", section="schedules", status="PARTIAL", reason="표 끝 행을 못 읽었어요.")],
    )

    for issue in (
        {"code": "EXCEPTION_SUSPECTED", "target": "/schedules/0", "item": "kept", "description": "기준값 뒤에 다른 기준값이 있어요."},
        {"code": "CONTRACT_INCOMPLETE_EXTRACTION", "target": "/quality/coverage/schedules", "description": "범위 미완료"},
    ):
        draft, reports, said = agent_run(partial, AIMessage(content="", tool_calls=[call("finish", summary="끝")]), check=lambda issue=issue: [issue])
        assert len(said) == 2 and len(reports) == 1 and draft.finished == "끝"


def test_verification_separates_defects_to_fix_from_warnings_to_check():
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "a"}]})
    report = verify_report(
        draft,
        [
            {"code": "CONTRACT_DUPLICATE_ID", "target": "/eligibility/0/exceptions/0", "item": "a", "description": "DUPLICATE_ID", "다시": True},
            {"code": "EXCEPTION_SUSPECTED", "target": "/eligibility/0", "item": "a", "description": "기준값 뒤 다른 기준값"},
        ],
    )
    fix, check = report.index("## 고칠 것 1개"), report.index("## 확인할 것 1개")
    assert fix < report.index("CONTRACT_DUPLICATE_ID") < check < report.index("EXCEPTION_SUSPECTED")
    assert "다른 방법으로 한 번 더" in report and "원문상 맞으면 그대로" in report


def test_an_agent_that_keeps_failing_stops_alone_and_the_notice_goes_on(monkeypatch):
    # 2026-11-06 23건 측정: 담당 하나의 시간 초과가 그래프·공고·측정 전체를 멈춤 → 재시도로도 안 되면 그 담당만 멈추고 섹션은 사람 확인으로
    monkeypatch.setattr(retry, "FIRST_DELAY_SECONDS", 0.0)
    recorded = answers()
    monkeypatch.setattr(graph, "AGENTS", {"structure": lambda spec, state, rt: ([json.loads(recorded["structure"][0])], [])})

    def chat(name, **kwargs):
        if name == "eligibility":
            model = FlakyFake(messages=iter([]))
            model.__dict__["fail_times"] = 99

            return model

        return ToolCallingFake(messages=iter([AIMessage(content="끝")]))

    outcome = run(raw_event(), NoticeModels(RecordedModel({}, "local"), None, Budget("gpt-6-luna", 0.5), {"primary": "local"}, chat=chat))
    assert outcome.status in ("PARTIAL", "IN_REVIEW") and outcome.candidate is not None
    traces = {t["agent"]: t for t in outcome.usage["v2"]["traces"]}
    assert traces["eligibility"]["stopped"].startswith("APITimeoutError") and traces["schedules"]["stopped"] is None
    failed = [c for c in outcome.usage["v2"]["calls"] if c.get("agent") == "eligibility" and "error" in c]
    assert len(failed) == 1 + retry.RETRIES  # 처음 + 재시도, 시도마다 최악 비용을 예산에 셈


def test_finishing_with_an_omission_warning_left_is_sent_back_once_with_only_those_warnings():
    # 2026-11-09 유료 측정 jbdc-16011: 자격 담당이 기준표 21행 누락 메모(확인할 것)를 「소득표 일부는 가점 기준」으로 보고 끝냄
    # 끝내기를 한 번 거두고 빠진 것 의심만 모아 행마다 정하게 하고, 두 번째 끝내기는 받음
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply", "evidence": ["p1.2"]}
    omission = {
        "code": "SCHEDULE_OMISSION_SUSPECTED",
        "target": "/quality/coverage/schedules",
        "description": "날짜가 적힌 단계가 일정에 없어요: 「서류심사 (7.10.」",
    }
    suspect = {"code": "EXCEPTION_SUSPECTED", "target": "/schedules/0", "item": "apply", "description": "기준값 뒤에 다른 기준값이 있어요."}

    def agent_run(*turns, issues, calls=8):
        draft = SectionDraft(("schedules",))
        context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
        context.check = lambda: list(issues)
        agent = create_agent(
            ToolCallingFake(messages=iter([*turns, AIMessage(content="불리면 안 됨")])),
            tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS],
            middleware=[VerifyMiddleware(calls)],
            context_schema=SectionContext,
        )
        result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
        humans = [m.content for m in result["messages"] if m.type == "human"][1:]

        return draft, humans, [m for m in result["messages"] if m.type == "ai"]

    def finish(summary):
        return AIMessage(content="", tool_calls=[call("finish", summary=summary)])

    add = AIMessage(content="", tool_calls=[call("add_schedules", items=[schedule]), call("finish", summary="다 넣었어요.")])

    # 넣기·끝내기 → 새 문제라 검증 결과로 거둠 → 끝내기 → 빠진 것 의심만 모아 한 번 더 거둠 → 이유를 적은 끝내기는 받음
    reason = "「서류심사」는 공고 일정표가 아니라 내부 절차라 넣지 않아요."
    draft, humans, said = agent_run(add, finish("확인했어요."), finish(reason), issues=[omission, suspect])
    assert len(said) == 3 and humans[0].startswith("# 검증 결과") and humans[1].startswith("# 끝내기 전 확인") and draft.finished == reason
    assert "SCHEDULE_OMISSION_SUSPECTED" in humans[1] and "EXCEPTION_SUSPECTED" not in humans[1]  # 그 메모만

    # 빠진 것 의심이 없으면 확인할 것만 남은 끝내기는 그대로 받음(한 번 더 거두지 않음)
    draft, humans, said = agent_run(add, finish("확인했어요."), issues=[suspect])
    assert len(said) == 2 and len(humans) == 1 and draft.finished == "확인했어요."

    # 호출 상한까지 두 차례가 남지 않았거나(두 번 부른 뒤 상한 3번), 상한을 모르는 해결 담당이면 빠진 것 의심이 남아도 받음
    for calls in (3, None):
        draft, humans, said = agent_run(add, finish("확인했어요."), issues=[omission, suspect], calls=calls)
        assert len(said) == 2 and len(humans) == 1 and draft.finished == "확인했어요."


def test_scoring_rows_left_out_tell_the_selection_agent_the_scoring_table_is_its_own():
    # 2026-11-11 유료 확인 jbdc-16011: 빠진 것 의심 안내는 배점표를 「맡은 섹션이 아닌 것」의 예로 들어, 가점 행 누락 메모에는 선정 담당의 것임을 덧붙임
    draft = SectionDraft(("selectionRules",))
    issue = {"code": "SCORING_OMISSION_SUSPECTED", "target": "/quality/coverage/selectionRules", "description": "원문 배점표 6행의 점수 16단계 …"}
    text = omission_report(draft, [issue])
    assert text.startswith("# 끝내기 전 확인") and "SCORING_OMISSION_SUSPECTED: 선정 담당에게 배점(가점)표의 점수 행은 맡은 섹션입니다" in text
    assert "단계마다 항목을 하나씩" in text


def test_an_agent_cut_off_by_the_call_limit_before_finishing_sends_its_section_to_review(monkeypatch):
    # 2026-11-07 유료 확인 dudc-8934: 자격 담당이 기준표 가산 행을 넣다 8번째 호출에서 끊겼는데 범위가 비어 「다 넣음」이 되어 항목 13개가 빠진 채 게시됨
    assert section.MODEL_CALLS["eligibility"] == 12 > section.MAX_MODEL_CALLS  # 자격 담당만 상한이 큼(기준표 행 예외)
    monkeypatch.setattr(section, "MODEL_CALLS", {"eligibility": 2})
    recorded = answers()
    monkeypatch.setattr(graph, "AGENTS", {"structure": lambda spec, state, rt: ([json.loads(recorded["structure"][0])], [])})
    rows = [{**sparse({k: v for k, v in row.items() if k != "quoteRefs"}), "evidence": ["p1.1"]} for row in ai_part(example("housing"))["eligibility"]]

    def outcome_with(*turns):
        def chat(name, **kwargs):
            if name == "eligibility":
                return ToolCallingFake(messages=iter([AIMessage(content="", tool_calls=[call("add_eligibility", items=rows)]), *turns]))

            return ToolCallingFake(messages=iter([AIMessage(content="끝")]))

        outcome = run(raw_event(), NoticeModels(RecordedModel({}, "local"), None, Budget("gpt-6-luna", 0.5), {"primary": "local"}, chat=chat))

        return outcome, {t["agent"]: t for t in outcome.usage["v2"]["traces"]}

    def fix(n):
        return call("update_item", section="eligibility", item_id=rows[0]["id"], changes={"description": f"고침 {n}"})

    outcome, traces = outcome_with(*(AIMessage(content="", tool_calls=[fix(n)]) for n in range(3)))  # 넣고 고치다 상한에 닿음(끝내기 없음)
    assert traces["eligibility"]["stopped"] == "모델 호출 상한(2번)" and traces["schedules"]["stopped"] is None
    coverage = outcome.candidate["quality"]["coverage"]["eligibility"]
    assert coverage["status"] == "PARTIAL" and "끝내기 전에 멈췄어요" in coverage["reason"] and outcome.candidate["eligibility"]  # 넣은 항목은 남김

    # 마지막 호출에서 끝내기까지 불렀으면 상한 답이 붙어도 끝낸 것입니다
    outcome, traces = outcome_with(AIMessage(content="", tool_calls=[fix(0), call("finish", summary="다 넣었어요.")]))
    assert traces["eligibility"]["stopped"] is None and outcome.candidate["quality"]["coverage"]["eligibility"]["status"] == "EXTRACTED"
    assert traces["eligibility"]["turns"][-1]["text"].startswith(section.CALL_LIMIT_MESSAGE)  # 상한 답은 붙었음


def test_unknown_tool_arguments_and_tool_errors_come_back_as_errors_and_the_agent_goes_on():
    # 2026-11-06 23건 측정: 넣기 도구에 evidence를 항목 밖에 적어 TypeError → 도구 실행기가 오류를 올려 측정 전체가 멈춤
    # 항목 안으로 옮길 수 있는 맨 위 근거는 옮겨 넣고(아래 시험), 옮길 수 없으면(원문에 없는 id) 예전처럼 아무것도 넣지 않음
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}

    @tool
    def broken(note: str) -> str:
        """시험용: 늘 실패하는 도구."""
        raise RuntimeError("도구 결함")

    turns = [
        AIMessage(content="", tool_calls=[call("add_schedules", items=[schedule], evidence=["p9.9"]), call("broken", note="x")]),
        AIMessage(content="", tool_calls=[call("add_schedules", items=[{**schedule, "evidence": ["p1.2"]}])]),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    agent = create_agent(
        ToolCallingFake(messages=iter(turns)),
        tools=[add_tool("schedules", ("text",)), broken],
        middleware=[section.ToolErrorMiddleware()],
        context_schema=SectionContext,
    )
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    answers = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert answers[0]["error"] == "BAD_ARGS" and "evidence" in answers[0]["message"]
    assert answers[1] == {"error": "TOOL_FAILED", "message": "RuntimeError: 도구 결함"}
    assert answers[2]["added"] == ["apply"] and result["messages"][-1].content == "끝"  # 다음 차례에 고쳐 넣고 끝냄


def test_evidence_written_outside_the_item_is_tucked_into_the_item_it_belongs_to():
    # 2026-11-09 유료 측정·확인: 자격 담당이 마지막 항목을 근거 없이 닫고 목록에 「evidence:[」 글을 넣은 뒤 근거 id를 도구 인자 맨 위에 적거나
    # 빠뜨림(LangSmith 원래 인자 6건) → 호출 전체·그 항목이 거절되어, 호출 상한에 끊긴 자격 담당 셋이 이 거절에 2~4차례를 씀
    text = "\n".join(["--- 1쪽 ---", "■ 소득 : 70% 이하", "- 자녀별 가산 : 1명 10%p, 2명 이상 20%p"])
    income = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][2].items() if k not in ("quoteRefs", "originalText")})
    bare = {k: v for k, v in income["exceptions"][0].items() if k != "originalText"}

    def criterion(item_id, **more):
        return {**income, "id": item_id, "exceptions": [{**bare, "id": f"{item_id}-x", "evidence": ["p1.2"]}], **more}

    turns = [
        # 맨 위 근거는 「evidence:[」 바로 앞 항목에(자기 근거가 있는 항목은 그대로)
        AIMessage(
            content="", tool_calls=[call("add_eligibility", items=[criterion("first", evidence=["p1.1"]), criterion("top"), "evidence:["], evidence=["p1.1"])]
        ),
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("lost"), "evidence:["])]),  # 근거 id가 없으면 하위 칸 근거
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("has", evidence=["p1.1"])], evidence=["p1.1"])]),  # 받을 항목이 없음
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("bare")])]),  # 「evidence:[」 없이 빠뜨린 근거는 그대로 거절
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(text), draft=draft, documents=("text",))
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    moved, nested, refused, forgot = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert moved["added"] == ["first", "top"] and moved["failed"] == [] and moved["note"].startswith("top 항목: 도구 인자 맨 위에 적은 근거를 항목 안으로")
    assert nested["added"] == ["lost"] and "하위 칸의 근거(p1.2)" in nested["note"]
    assert refused["error"] == "BAD_ARGS" and forgot["added"] == [] and "evidence 칸이 비었습니다" in forgot["failed"][0]["errors"][0]
    assert {row["id"]: row["evidence"] for row in draft.items["eligibility"]} == {"first": ["p1.1"], "top": ["p1.1"], "lost": ["p1.2"]}


def test_content_free_junk_at_the_top_of_the_arguments_is_ignored_but_real_content_is_still_refused():
    # 2026-11-10 23건 유료 jbdc-16011: 자격 담당 인자가 「…}]},"evidence:["],"note":"."}」처럼 끝나 맨 위 군더더기 칸(note·oops·x·garbage)
    # 하나로 호출 전체가 거절됨(12차례 중 4차례, 첫 차례 항목 29개 포함) → 호출 상한에 끊김
    text = "\n".join(["--- 1쪽 ---", "■ 소득 : 70% 이하", "- 자녀별 가산 : 1명 10%p, 2명 이상 20%p"])
    income = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][2].items() if k not in ("quoteRefs", "originalText")})
    bare = {k: v for k, v in income["exceptions"][0].items() if k != "originalText"}

    def criterion(item_id, **more):
        return {**income, "id": item_id, "exceptions": [{**bare, "id": f"{item_id}-x", "evidence": ["p1.2"]}], **more}

    turns = [
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("first", evidence=["p1.1"]), criterion("lost"), "evidence:["], note=".")]),
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("count", evidence=["p1.1"])], garbage=1, x="x")]),
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("scoped", evidence=["p1.1"])], scope={"level": "NOTICE"})]),
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[criterion("noted", evidence=["p1.1"])], note="소득 기준은 표 3을 따름")]),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(text), draft=draft, documents=("text",))
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    tucked, ignored, scoped, noted = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert tucked["added"] == ["first", "lost"] and "알 수 없는 칸(note)은 담긴 것이 없어 무시했습니다" in tucked["note"]
    assert "하위 칸의 근거(p1.2)" in tucked["note"]  # 「evidence:[」 바로잡기도 그대로
    assert ignored["added"] == ["count"] and "(garbage, x)" in ignored["note"]
    assert scoped["error"] == "BAD_ARGS" and "scope" in scoped["message"]  # 내용이 있는 모르는 칸은 예전처럼 거절
    assert noted["error"] == "BAD_ARGS" and "note" in noted["message"]
    assert [row["id"] for row in draft.items["eligibility"]] == ["first", "lost", "count"]


def test_a_refused_fix_of_an_added_item_keeps_it_and_says_not_to_remove_it():
    # 2026-11-09 유료 확인 jbdc-16011: 고치기가 형식 오류로 두 번 거절된 신생아 자녀 나이를 담당이 뺌 → 사람 확인 대신 값이 사라짐
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply", "evidence": ["p1.2"]}
    turns = [
        AIMessage(content="", tool_calls=[call("add_schedules", items=[schedule])]),
        AIMessage(content="", tool_calls=[call("update_item", section="schedules", item_id="apply", changes={"evidence": ["p9.9"]})]),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS], context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    refused = [json.loads(m.content) for m in result["messages"] if m.type == "tool"][1]
    assert refused["error"] == "BAD_ITEM" and "앞 내용 그대로" in refused["message"] and "빼지 않습니다" in refused["message"]
    assert draft.items["schedules"][0]["evidence"] == ["p1.2"]


def test_items_refused_when_added_are_reported_to_fix_until_they_are_added_again():
    # 2026-11-06 23건 측정: 첫 차례에 근거 없이 거절된 자산·자동차 기준을 담당이 다시 넣지 않고 「등록했어요」로 끝내 16값이 빠짐
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    kept, later = {**schedule, "id": "kept", "evidence": ["p1.2"]}, {**schedule, "id": "later"}
    turns = [
        AIMessage(content="", tool_calls=[call("add_schedules", items=[kept])]),
        # 거절만 있는 차례에 끝내기를 함께 불러도 끝나지 않음(이미 있는 id의 거절은 빠진 것이 아님)
        AIMessage(content="", tool_calls=[call("add_schedules", items=[kept, later]), call("finish", summary="다 넣었어요.")]),
        AIMessage(content="", tool_calls=[call("add_schedules", items=[{**later, "evidence": ["p1.2"]}]), call("finish", summary="고쳐 넣었어요.")]),
        AIMessage(content="불리면 안 됨"),
    ]
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    context.check = lambda: section._not_added(draft)
    agent = create_agent(
        ToolCallingFake(messages=iter(turns)),
        tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS],
        middleware=[VerifyMiddleware()],
        context_schema=SectionContext,
    )
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    reports = [m.content for m in result["messages"] if m.type == "human" and m.content.startswith("# 검증 결과")]
    assert len(reports) == 2 and "남은 문제가 없습니다" in reports[0]
    assert "## 고칠 것 1개" in reports[1] and '"code": "ITEM_NOT_ADDED"' in reports[1] and '"item": "later"' in reports[1] and "update_item" in reports[1]
    assert [row["id"] for row in draft.items["schedules"]] == ["kept", "later"] and draft.rejected == {} and draft.finished == "고쳐 넣었어요."
    assert len([m for m in result["messages"] if m.type == "ai"]) == 3


def test_an_item_refused_when_added_is_fixed_by_changing_only_the_wrong_fields():
    # 2026-11-07 23건 측정: 거절된 항목을 통째로 다시 보내는 데 출력 토큰의 7%(자격 담당 12%)를 씀. 거절된 항목은 남겨 두고 틀린 칸만 고침
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    turns = [
        AIMessage(content="", tool_calls=[call("add_schedules", items=[schedule])]),
        AIMessage(content="", tool_calls=[call("update_item", section="schedules", item_id="apply", changes={"evidence": ["p9.9"]})]),
        AIMessage(content="", tool_calls=[call("update_item", section="schedules", item_id="apply", changes={"evidence": ["p1.2"]})]),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS], context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    added, still, fixed = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert added["added"] == [] and added["failed"][0]["id"] == "apply" and "update_item" in added["hint"]
    assert still["error"] == "BAD_ITEM" and "p9.9" in still["errors"][0] and "아직 넣지 않았습니다" in still["message"]
    assert fixed == {"ok": "schedules/apply 고쳐 넣음"}
    assert [row["id"] for row in draft.items["schedules"]] == ["apply"] and draft.items["schedules"][0]["evidence"] == ["p1.2"]
    assert draft.rejected == {} and draft.pending == {}


def test_a_fix_can_name_the_place_inside_the_item_the_way_the_verification_reports_it():
    # 2026-11-08 최종 비교 bmc-106: 거절된 조건을 고치며 검증 결과가 알린 위치(/exceptions/2/originalText)를 changes 열쇠로 적었는데, 칸 이름으로만
    # 읽어 엉뚱한 칸이 생기고 그대로 거절됨(저장된 실행들에서 이렇게 고친 9번이 모두 실패)
    text = "\n".join(["--- 1쪽 ---", "■ 소득 : 70% 이하", "- 자녀별 가산 : 1명 10%p, 2명 이상 20%p"])
    income = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][2].items() if k not in ("quoteRefs", "originalText")})
    exception = {**income["exceptions"][0], "id": "two", "originalText": "자녀 2명 이상 20%p", "evidence": ["p1.2"]}  # 원문 그대로가 아니라 거절
    refused = {**income, "id": "refused", "evidence": ["p1.1"], "exceptions": [exception]}

    def fix(changes):
        return AIMessage(content="", tool_calls=[call("update_item", section="eligibility", item_id="refused", changes=changes)])

    turns = [
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[refused])]),
        fix({"exceptions/3/originalText": "2명 이상 20%p"}),  # 없는 위치
        fix({"/exceptions/0/originalText": "2명 이상 20%p"}),
        fix({"exceptions/0/id": "two-children", "description": "고침"}),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(text), draft=draft, documents=("text",))
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    added, lost, fixed, changed = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert added["failed"][0]["id"] == "refused"
    assert lost["error"] == "BAD_PATH" and "/exceptions/3" in lost["message"] and "아무것도 바꾸지 않았습니다" in lost["message"]
    assert fixed == {"ok": "eligibility/refused 고쳐 넣음"} and changed == {"ok": "eligibility/refused 고침"}
    [row] = draft.items["eligibility"]
    assert row["exceptions"][0]["originalText"] == "2명 이상 20%p" and row["exceptions"][0]["id"] == "two-children" and row["description"] == "고침"
    assert not any("/" in key for key in row)  # 위치 열쇠가 칸으로 남지 않음


def cut_answer(name, arguments, call_id="cut-1"):
    """출력 한도에서 잘린 Responses API 답의 모양: 잘린 인자는 실행할 수 없는 호출(invalid_tool_calls)로만 오고, 답 내용에 호출 블록이 남음."""

    return AIMessage(
        content=[
            {"type": "reasoning", "id": "rs_1", "summary": []},
            {"type": "function_call", "name": name, "arguments": arguments, "call_id": call_id, "id": "fc_1", "status": "incomplete"},
        ],
        invalid_tool_calls=[{"type": "invalid_tool_call", "id": call_id, "name": name, "args": arguments, "error": "Unterminated string"}],
        response_metadata={"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}},
    )


def test_an_add_call_cut_off_at_the_output_limit_keeps_the_items_that_came_whole_and_the_agent_adds_the_rest():
    # 2026-11-08 최종 비교 dcco-24804: 서류 54개를 넣기 호출 하나에 담다 출력 한도(21,000토큰)에서 잘려, 실행할 호출이 없으니 첫 차례에서 끝나 서류 0개
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply"}
    rows = [{**schedule, "id": item_id, "evidence": ["p1.2"]} for item_id in ("first", "second", "third")]
    whole = json.dumps({"items": rows}, ensure_ascii=False)
    arguments = whole[: whole.index('"third"') + 20]  # 셋째 항목 가운데에서 잘림
    assert complete_items(arguments) == rows[:2] and complete_items(whole[:12]) == [] and complete_items('{"item": {"id": "a"') is None
    turns = [
        cut_answer("add_schedules", arguments),
        AIMessage(content="", tool_calls=[call("add_schedules", items=rows[2:]), call("finish", summary="나머지를 넣었어요.")]),
        AIMessage(content="불리면 안 됨"),
    ]
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    context.check = list
    agent = create_agent(
        ToolCallingFake(messages=iter(turns)),
        tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS],
        middleware=[VerifyMiddleware(), CutCallMiddleware()],
        context_schema=SectionContext,
    )
    result = agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    assert [row["id"] for row in draft.items["schedules"]] == ["first", "second", "third"] and draft.finished == "나머지를 넣었어요."
    first = next(m for m in result["messages"] if m.type == "ai")
    assert first.invalid_tool_calls == [] and first.tool_calls[0]["args"] == {"items": rows[:2]}
    block = next(b for b in first.content if b.get("type") == "function_call")  # 다음 요청에 다시 가는 호출도 살린 항목만
    assert json.loads(block["arguments"]) == {"items": rows[:2]} and block["status"] == "completed"
    answer = json.loads(next(m.content for m in result["messages"] if m.type == "tool"))
    assert answer["added"] == ["first", "second"] and "앞 항목 2개(마지막 second)" in answer["cut"] and "이어서 넣습니다" in answer["cut"]


def test_an_agent_cut_off_without_an_add_call_to_keep_sends_its_section_to_review(monkeypatch):
    # 넣기가 아닌 호출이 잘리면 살릴 것이 없어 실행할 호출 없이 끝남: 끝내기 전에 멈춘 담당처럼 섹션을 사람 확인으로
    recorded = answers()
    monkeypatch.setattr(graph, "AGENTS", {"structure": lambda spec, state, rt: ([json.loads(recorded["structure"][0])], [])})
    rows = [{**sparse({k: v for k, v in row.items() if k != "quoteRefs"}), "evidence": ["p1.1"]} for row in ai_part(example("housing"))["eligibility"]]
    cut = cut_answer("update_item", '{"section": "eligibility", "item_id": "age", "changes": {"description": "고')

    def chat(name, **kwargs):
        if name == "eligibility":
            return ToolCallingFake(messages=iter([AIMessage(content="", tool_calls=[call("add_eligibility", items=rows)]), cut]))

        return ToolCallingFake(messages=iter([AIMessage(content="끝")]))

    outcome = run(raw_event(), NoticeModels(RecordedModel({}, "local"), None, Budget("gpt-6-luna", 0.5), {"primary": "local"}, chat=chat))
    traces = {t["agent"]: t for t in outcome.usage["v2"]["traces"]}
    assert traces["eligibility"]["stopped"].startswith("출력 한도(") and traces["schedules"]["stopped"] is None
    coverage = outcome.candidate["quality"]["coverage"]["eligibility"]
    assert coverage["status"] == "PARTIAL" and "끝내기 전에 멈췄어요" in coverage["reason"] and outcome.candidate["eligibility"]


def test_changing_a_rule_status_clears_the_field_the_new_status_must_leave_empty():
    # 2026-11-07 3건 표본: 조건을 「글로 남김」으로 바꾸며 조건식을 지우지 않아(칸마다 합치므로 앞 값이 남음) 거절 5번, 고치는 차례가 늘어남
    document = parse(TEXT)
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k != "quoteRefs"})
    age = {**age, "evidence": ["p1.2"], "originalText": document.text("p1.2")}
    structured = age["rule"]
    text_only = {"status": "UNSTRUCTURED", "reason": "글로 남겨요."}
    turns = [
        AIMessage(content="", tool_calls=[call("add_eligibility", items=[age, {**age, "id": "later", "evidence": []}])]),
        AIMessage(
            content="",
            tool_calls=[
                call("update_item", section="eligibility", item_id="age", changes={"rule": text_only}),
                call("update_item", section="eligibility", item_id="later", changes={"evidence": ["p1.2"], "rule": {**text_only, "status": "UNSTRUCTURED"}}),
            ],
        ),
        AIMessage(content="", tool_calls=[call("update_item", section="eligibility", item_id="later", changes={"rule": structured})]),
        AIMessage(content="끝"),
    ]
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=document, draft=draft, documents=("text",))
    agent = create_agent(ToolCallingFake(messages=iter(turns)), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], context_schema=SectionContext)
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    answers = [json.loads(m.content) for m in result["messages"] if m.type == "tool"]
    assert (
        answers[1] == {"ok": "eligibility/age 고침"} and answers[2] == {"ok": "eligibility/later 고쳐 넣음"} and answers[3] == {"ok": "eligibility/later 고침"}
    )
    rules = {row["id"]: row["rule"] for row in draft.items["eligibility"]}
    assert rules["age"] == {**text_only, "expression": None}  # 글로 남기면 조건식을 비움
    assert rules["later"]["status"] == "STRUCTURED" and rules["later"]["reason"] is None  # 조건식으로 바꾸면 남김 이유를 비움


def test_the_whole_notice_scope_can_be_left_out_and_defaults_are_filled():
    # 2026-11-07 23건 측정: 넣기 인자 글자의 35~47%(서류·안내·일정·선정)가 공고 전체 범위를 그대로 적은 scope
    item = typed_item_schema("requiredDocuments", ("text",))
    assert "scope" not in item["required"] and {"supplyCategory", "resolution"}.isdisjoint(item["properties"]["scope"]["required"])

    # 2026-11-07 3건 표본: 「모든 공급」 문구 뒤 공급 묶음 id 없이 SUPPLY_GROUP으로 적어 거절 5번(이전 38건 0) → 대상만 다르면 NOTICE + targetGroups
    assert "targetGroups만" in item["properties"]["scope"]["description"]
    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k not in ("quoteRefs", "scope")}), "evidence": ["p1.2"]}
    youth = {"level": "NOTICE", "targetGroups": ["청년"], "description": "청년에게 적용돼요."}
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    turn = AIMessage(content="", tool_calls=[call("add_schedules", items=[{**schedule, "id": "all"}, {**schedule, "id": "youth", "scope": youth}])])
    agent = create_agent(
        ToolCallingFake(messages=iter([turn, AIMessage(content="끝")])), tools=[add_tool("schedules", ("text",)), *WRITE_TOOLS], context_schema=SectionContext
    )
    agent.invoke({"messages": [HumanMessage("일정 담당")]}, context=context)
    whole, partial = draft.items["schedules"]
    assert whole["scope"] == NOTICE_SCOPE
    assert partial["scope"] == {**youth, "supplyCategory": "ALL", "resolution": "RESOLVED"}


def _schema_nodes(node):
    if isinstance(node, dict):
        yield node

        for key, value in node.items():
            yield from _schema_nodes(list(value.values()) if key == "properties" and isinstance(value, dict) else value)
    elif isinstance(node, list):
        for value in node:
            yield from _schema_nodes(value)


def test_tool_definitions_read_every_turn_stay_short_and_deeper_conditions_are_still_accepted():
    # 2026-11-08 저장 결과 23건: 담당 공통 앞부분 평균 5.9만 토큰 중 지시·도구가 3.2만, 자격 도구만 1.65만(조건식이 규칙·예외 발동 조건·
    # 바뀐 기준에 3단계로 펼쳐져 세 번). 담당 출력 조건식 1,800여 개 중 3단계 이상은 10개
    from mujuthaek_extraction.model import strict_schema
    from mujuthaek_extraction.rules.base import call_schema
    from mujuthaek_extraction.v2.tools.typed import _unroll

    # 펼치기는 V1 것과 같은 방법(단계만 다름). strict_schema.py는 V1 호출 캐시 열쇠에 들어가 그 파일을 고치지 않고 따로 둠
    assert _unroll(call_schema(("eligibility",), ["text"]), strict_schema.MAX_DEPTH) == strict_schema._unroll(call_schema(("eligibility",), ["text"]))
    item = typed_item_schema("eligibility", ("text",))
    nodes = list(_schema_nodes(item))
    descriptions = [node["description"] for node in nodes if isinstance(node.get("description"), str)]
    assert len(descriptions) == len(set(descriptions)) and "근거:" in item["properties"]["evidence"]["description"]  # 같은 설명은 가장 얕은 한 곳
    assert not [node for node in nodes if node.get("pattern") == "\\S" or node.get("minLength") == 1 or "uniqueItems" in node]
    composite = [node for node in nodes if ((node.get("properties") or {}).get("kind") or {}).get("enum") == ["ALL", "ANY"]]
    assert composite and all(  # 묶음(ALL·ANY) 안에는 하나짜리 조건만 보여 줌(2단계)
        ((inner.get("properties") or {}).get("kind") or {}).get("const", "ATOMIC") == "ATOMIC"
        for node in composite
        for inner in _schema_nodes(node["properties"]["children"]["items"])
        if "kind" in (inner.get("properties") or {})
    )
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k not in ("quoteRefs", "originalText")})
    atom = age["rule"]["expression"]["children"][0]  # 예시는 ALL[나이 ≥ 19, 나이 ≤ 39]

    # 계약(AI 출력 형식, 결정 E5)이 받는 3단계: ALL[ANY[조건, 조건], 조건]
    age["rule"]["expression"] = {"kind": "ALL", "children": [{"kind": "ANY", "children": [atom, {**atom, "value": 20}]}, atom]}
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    turn = AIMessage(content="", tool_calls=[call("add_eligibility", items=[{**age, "evidence": ["p1.3"]}])])
    agent = create_agent(
        ToolCallingFake(messages=iter([turn, AIMessage(content="끝")])), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], context_schema=SectionContext
    )
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    answer = json.loads(next(m.content for m in result["messages"] if m.type == "tool"))
    assert answer["added"] == [age["id"]] and answer["failed"] == []  # 도구 정의보다 깊은 조건식도 계약대로 받음
    assert draft.items["eligibility"][0]["rule"]["expression"]["children"][0]["kind"] == "ANY"


def test_agent_instructions_leave_out_the_location_and_supply_sections_the_agents_do_not_fill():
    # 위치·공급 묶음은 V1 구조 호출이 자기 지시로 넣음. 담당 지시에서 빼도 V1 지시는 그대로(2026-11-08: 약 3천 토큰을 차례마다 다시 읽음)
    from mujuthaek_extraction.rules.housing_notice import RULES
    from mujuthaek_extraction.v2.agents.prompt import system_prompt

    full, agent = RULES.system_prompt(), system_prompt(RULES)
    assert "(`locations`)" in full and "(`supplyGroups`)" in full and "### 묶음" in full
    assert "(`locations`)" not in agent and "(`supplyGroups`)" not in agent and "### 묶음" not in agent and "### 가격" not in agent
    assert all(head in agent for head in ("## 2-1. 공고", "## 2-4. 일정", "## 2-5. 자격", "## 2-8. 안내", "# 3. 근거(evidence)", "# 6. 도구로 일하는 법"))
    assert "`set_coverage`를 부르지 않습니다" in agent  # 다 넣은 섹션의 EXTRACTED는 기본값: 부르는 데 차례를 쓰지 않음


def test_every_call_that_puts_documents_says_examples_after_a_kind_name_are_one_document():
    # 2026-11-08 jbdc-16011: 「부양가족임을 확인할 수 있는 서류 (주민등록표등본, 가족관계증명서 등)」를 V2 서류 담당이 네 실행 모두 예시 둘로 나눠 넣음
    # 서류 담당의 할 일(둘째 메시지)에만 실어, 같은 공고의 담당들이 함께 쓰는 앞부분(지시)과 구조 호출은 그대로
    from mujuthaek_extraction.rules.housing_notice import DOCUMENT_EXAMPLES_NOTE, DOCUMENT_NAME_NOTE, RULES
    from mujuthaek_extraction.v2.agents.prompt import system_prompt

    calls = [*every_call(RULES), *(call for _, split in RULES.runaway_splits for call in split)]
    documents = [call for call in calls if "requiredDocuments" in call.sections]
    assert {call.name for call in documents} == {"conditions", "documents", "documents-submit", "documents-visit"}
    assert all(DOCUMENT_EXAMPLES_NOTE in call.instructions and DOCUMENT_NAME_NOTE in call.instructions for call in documents)
    assert not any(DOCUMENT_EXAMPLES_NOTE in call.instructions for call in calls if call not in documents)
    assert DOCUMENT_EXAMPLES_NOTE in section.task(graph.workers(RULES)["documents"], {})
    assert "예시마다 서류를 나누지 않습니다" not in system_prompt(RULES) + RULES.system_prompt()


def test_section_rules_go_only_to_the_call_of_that_section():
    # 2026-11-09 23건: 구조 호출은 월까지만 있는 공고일로 공고 범위를 PARTIAL로 적어 공고 전체를 보류, 자격은 자동차 미소유를 글로만,
    # 일정은 선정 결과 발표를 OTHER로 넣음. 호출 지시에만 실어 공통 지시(담당들이 함께 쓰는 앞부분)는 그대로
    from mujuthaek_extraction.rules.housing_notice import RULES
    from mujuthaek_extraction.v2.agents.prompt import system_prompt

    workers = graph.workers(RULES)
    assert "announcedOn은 null" not in system_prompt(RULES)
    assert "announcedOn은 null" in workers["structure"].instructions and "PARTIAL로 두지 않습니다" in workers["structure"].instructions
    assert "CAR_ASSETS_KRW LTE 0" in workers["eligibility"].instructions
    assert "WINNER_ANNOUNCEMENT" in workers["schedules"].instructions and "시작과 끝을 모두" in workers["schedules"].instructions

    # 새 속성(막내 자녀 나이)은 사전에 있어도 공통 지시의 속성 목록에 넣지 않고 자격 호출 지시에만(공통 지시가 바뀌면 모든 호출의 캐시가 바뀜)
    assert "YOUNGEST_CHILD_AGE_YEARS" not in system_prompt(RULES) and "YOUNGEST_CHILD_AGE_YEARS" not in RULES.system_prompt()
    assert "YOUNGEST_CHILD_AGE_YEARS" in workers["eligibility"].instructions and "「4,542」 다음 줄" in workers["eligibility"].instructions
    assert "YOUNGEST_CHILD_AGE_YEARS" not in workers["documents"].instructions + workers["schedules"].instructions


def test_an_item_citing_only_in_its_parts_is_told_to_fill_its_own_evidence_with_what_the_parts_cite():
    # 2026-11-06 5건 재측정 bmc-106: 조건식·예외에만 근거를 붙이고 항목 자체 evidence를 비운 성년·무주택·소득·자산·자동차 기준이
    # 「근거 id를 1개 이상 붙입니다」만 두 번 받고 거절된 채 끝남
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k != "quoteRefs"})
    age["rule"]["expression"]["evidence"] = ["p1.2"]
    draft = SectionDraft(("eligibility",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    turn = AIMessage(content="", tool_calls=[call("add_eligibility", items=[age])])
    agent = create_agent(
        ToolCallingFake(messages=iter([turn, AIMessage(content="끝")])), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], context_schema=SectionContext
    )
    result = agent.invoke({"messages": [HumanMessage("자격 담당")]}, context=context)
    failed = json.loads(next(m.content for m in result["messages"] if m.type == "tool"))["failed"]
    assert failed[0]["id"] == "age" and "항목 자체의 evidence" in failed[0]["errors"][0] and "하위 칸에 붙인 근거: p1.2" in failed[0]["errors"][0]
    assert draft.rejected == {("eligibility", "age"): failed[0]["errors"]}


def test_a_warning_comes_with_how_to_fix_it_from_the_common_rules():
    # 2026-11-06 23건 측정: 출생자녀 수에 따라 한도가 달라지는 자산 기준을 「하나의 조건식으로 표현할 수 없다」며 글로만 남기고 경고도 넘김
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "a"}]})
    issue = {"code": "CRITERION_NOT_STRUCTURED", "target": "/eligibility/0", "item": "a", "description": "기준값 「24,500 )만원 이하」"}
    shown = verify_report(draft, [issue, {**issue, "target": "/eligibility/1", "item": "b"}])
    assert shown.index("## 확인할 것 2개") < shown.index("## 고치는 법") and shown.count("- CRITERION_NOT_STRUCTURED:") == 1
    assert "exceptions(REPLACE" in shown and "그대로 둡니다" in shown
    assert "## 고치는 법" not in verify_report(draft, [{**issue, "code": "EXCEPTION_SUSPECTED"}])
    scoped = verify_report(draft, [{**issue, "code": "DEFINITION_SCOPE_SUSPECTED"}])  # 낱말 정의로 만든 조건의 대상(2026-11-06 dcco-24812)
    assert "## 확인할 것 1개" in scoped and "- DEFINITION_SCOPE_SUSPECTED:" in scoped and "scope.targetGroups" in scoped
    everyone = verify_report(draft, [{**issue, "code": "SCOPE_SUBGROUP_SUSPECTED"}])  # 계층 조건을 대상 없이 넣음(2026-11-08 bmc-106)
    assert "## 확인할 것 1개" in everyone and "- SCOPE_SUBGROUP_SUSPECTED:" in everyone and "계층마다 대상을 따로" in everyone
    assert "CAR_ASSETS_KRW LTE 0" in shown  # 자동차 미소유 기준(2026-11-09 23건: 대학생 4건을 글로만 남김)
    dated = {"code": "SCHEDULE_OMISSION_SUSPECTED", "target": "/quality/coverage/schedules", "description": "날짜가 적힌 단계 1개"}
    steps = verify_report(SectionDraft(("schedules",), items={"schedules": []}), [dated])  # 번호 붙은 글 줄의 계약·입주(2026-11-09 sh-311087)
    assert "## 확인할 것 1개" in steps and "일정표 밖" in steps


def test_tiers_split_into_separate_conditions_must_be_fixed_into_one_condition_with_exceptions():
    # 2026-11-08 유료 확인 dcco-24812: 「확인할 것」으로 받은 구간 조건 누락을 담당이 구간을 그리고로 붙인 조건 9개로 「고쳐」 자동 게시
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "a"}]})

    for code in ("TIER_CONDITION_MISSING", "TIER_CONDITION_CONJOINED"):
        issue = {"code": code, "target": "/eligibility/0", "item": "a", "description": "구간"}
        shown = verify_report(draft, [issue])
        assert "## 고칠 것 1개" in shown and f"- {code}:" in shown
        assert "exceptions(REPLACE" in shown and "ALL로 묶은 조건을 따로 두지 않습니다" in shown


def test_the_cache_warming_call_is_always_sent_even_when_a_saved_answer_exists(monkeypatch):
    # 2026-11-08 다시 재기: 캐시 데우기 답을 평가용 파일 저장소에서 꺼내자 OpenAI에 원문에서 끝나는 요청이 없어 해결 담당 첫 호출 7번이
    # 지시·도구(1.9만)만 캐시에서 읽고 원문 4~9만 토큰을 다시 씀
    asked = []

    def chat(name, **kwargs):
        asked.append((name, kwargs))

    monkeypatch.setattr(section, "_agent", lambda *args: SimpleNamespace(invoke=lambda *a, **k: None))
    data = example("housing")
    state = {"document": parse(TEXT), "material": source_for("housing", data).material}
    section.prime(state, SimpleNamespace(models=SimpleNamespace(chat=chat, budget=None)))
    assert asked == [(section.PRIME, {"max_output_tokens": section.PRIME_OUTPUT_TOKENS, "cached": False})]


def test_criteria_table_rows_left_out_reach_the_eligibility_agent_as_a_check_with_how_to():
    # 2026-11-07 23건 원인 분석: 기준표 행 누락은 화면 메모(자격 섹션을 막지 않음)지만 자격 담당은 고치는 법과 함께 받아야 합니다
    code, target = "CRITERIA_TABLE_OMISSION_SUSPECTED", "/quality/coverage/eligibility"
    assert code in section.LOST_VALUE_NOTES and section._belongs(target, "eligibility") and not section._belongs(target, "requiredDocuments")
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "a"}]})
    shown = verify_report(draft, [{"code": code, "target": target, "description": "원문 자격 기준표 2행의 기준값 119,000,000원"}])
    assert "## 확인할 것 1개" in shown and f"- {code}:" in shown and "행마다 exceptions(REPLACE" in shown


def test_a_lower_bound_in_eligibility_reaches_the_agent_as_a_check_with_how_to():
    # 2026-11-07 유료 확인 jbdc-16011: 「(2단계) … 130% 초과 200% 이하 * 1단계 낙첨자를 포함」을 자격 하한으로 옮김
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "a"}]})
    issue = {"code": "LOWER_BOUND_IN_ELIGIBILITY", "target": "/eligibility/0", "item": "a", "description": "자격 기준에 하한(130% 초과)이 있습니다."}
    shown = verify_report(draft, [issue])
    assert "## 확인할 것 1개" in shown and "- LOWER_BOUND_IN_ELIGIBILITY:" in shown and "낙첨자" in shown and "그대로 둡니다" in shown


def test_a_whole_target_left_out_of_a_criteria_table_is_a_fix_and_section_problems_come_first():
    # 2026-11-07 유료 확인 jbdc-16011: 「일반 공급, 노부모 부양 특별 공급」이 빠졌다는 메모를 「확인할 것」 18개 속에서 받고 넘김
    target = "/quality/coverage/eligibility"
    group = {"code": "CRITERIA_GROUP_OMISSION_SUSPECTED", "target": target, "description": "원문 자격 기준표에서 조건이 하나도 없는 대상: 일반 공급"}
    rows = {"code": "CRITERIA_TABLE_OMISSION_SUSPECTED", "target": target, "description": "원문 자격 기준표 2행의 기준값 120%"}
    item = {"code": "EXCEPTION_SUSPECTED", "target": "/eligibility/0", "item": "a", "description": "기준값 바로 뒤에 다른 기준값"}
    assert group["code"] in section.LOST_VALUE_NOTES  # 화면에서는 메모(자격 섹션을 막지 않음)
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "a"}]})
    shown = verify_report(draft, [item, rows, group])
    assert shown.index("## 고칠 것 1개") < shown.index("CRITERIA_GROUP_OMISSION_SUSPECTED") < shown.index("## 확인할 것 2개")
    checks = shown[shown.index("## 확인할 것 2개") : shown.index("## 고치는 법")]
    assert checks.index("CRITERIA_TABLE_OMISSION_SUSPECTED") < checks.index("EXCEPTION_SUSPECTED")  # 섹션 문제가 항목 경고보다 먼저
    assert "- CRITERIA_GROUP_OMISSION_SUSPECTED:" in shown and "scope.targetGroups에 그 대상 이름" in shown


def test_the_trace_keeps_the_whole_verification_report_the_agent_received():
    # 2026-11-07: 앞 800자만 남겨 담당이 어떤 경고를 받고 끝냈는지 알 수 없었음
    report_text = "# 검증 결과\n" + "가" * 5000
    assert section._trace([AIMessage(content=""), HumanMessage(report_text)])[0]["verify"] == report_text
    assert len(section._trace([AIMessage(content=""), HumanMessage("나" * 20000)])[0]["verify"]) == section.VERIFY_TRACE_CHARS


def test_the_resolver_rewrites_only_warned_items_and_its_draft_is_used_only_when_verification_improves(monkeypatch):
    # 4단계 해결 에이전트(2026-11-07 23건 재조립: 남은 검토 이슈의 절반이 담당이 경고를 받고도 글로 남긴 자격 기준)
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k != "quoteRefs"})
    document = parse(TEXT)
    structured = age["rule"]
    text_only = {**age, "rule": {"status": "UNSTRUCTURED", "reason": "글로 남겨요.", "expression": None}, "evidence": ["p1.2"]}
    text_only["originalText"] = document.text("p1.2")
    other = {**text_only, "id": "other"}  # 경고 없는 항목

    def issues(spec, draft, state, rt, documents):
        rows = draft.items["eligibility"]

        return [
            {"code": "CRITERION_NOT_STRUCTURED", "target": f"/eligibility/{i}/rule", "item": row["id"], "description": "조건식 없이 글로만 남겼습니다."}
            for i, row in enumerate(rows)
            if row["id"] == "age" and row["rule"]["status"] == "UNSTRUCTURED"
        ]

    def resolve_with(*calls):
        turns = iter([AIMessage(content="", tool_calls=[*calls, call("finish", summary="봤어요.")])])
        tools_ = [add_tool("eligibility", ("text",)), *WRITE_TOOLS]
        monkeypatch.setattr(
            section,
            "_agent",
            lambda model, name, state, documents, middleware: create_agent(
                ToolCallingFake(messages=turns), tools=tools_, middleware=middleware, context_schema=SectionContext
            ),
        )
        draft = SectionDraft(("eligibility",), items={"eligibility": [dict(text_only), dict(other)]})
        spec = SimpleNamespace(name="eligibility", sections=("eligibility",), max_output_tokens=1000)
        rt = SimpleNamespace(models=SimpleNamespace(budget=None))
        resolved, record = section._resolve(spec, draft, {"document": document}, rt, ("text",), lambda name, max_output_tokens=None: None, [])

        return draft, resolved, record

    monkeypatch.setattr(section, "_issues", issues)
    draft, resolved, record = resolve_with(call("update_item", section="eligibility", item_id="age", changes={"rule": {**structured, "reason": None}}))
    assert record["adopted"] and (record["targets"], record["before"], record["after"]) == (1, 1, 0)
    assert resolved.items["eligibility"][0]["rule"] == {**structured, "reason": None} and draft.items["eligibility"][0]["rule"]["status"] == "UNSTRUCTURED"
    draft, resolved, record = resolve_with(call("remove_item", section="eligibility", item_id="age"))  # 경고를 없애려고 뺌
    assert resolved is None and record["adopted"] is False
    draft, resolved, record = resolve_with(  # 경고 없는 항목까지 바꿈
        call("update_item", section="eligibility", item_id="age", changes={"rule": {**structured, "reason": None}}),
        call("update_item", section="eligibility", item_id="other", changes={"description": "바꿨어요."}),
    )
    assert resolved is None and record["adopted"] is False
    monkeypatch.setattr(section, "_issues", lambda *args: [])
    assert resolve_with() == (resolve_with()[0], None, {})  # 경고가 없으면 부르지 않음


def _text_only(document):
    """경고를 받은 자격 항목(조건식 없이 글로 남김)과 그 항목을 조건식으로 고친 규칙."""
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k != "quoteRefs"})
    row = {**age, "rule": {"status": "UNSTRUCTURED", "reason": "글로 남겨요.", "expression": None}, "evidence": ["p1.2"]}
    row["originalText"] = document.text("p1.2")

    return row, {**age["rule"], "reason": None}


def resolver_agents(replies, conversations, tasks):
    """해결 담당 과제 글에 든 항목 id로 답을 고르는 가짜 모델의 에이전트(동시에 도는 대화마다 다른 답). replies의 앞 id부터 맞춰 봅니다."""

    class ByItem(ToolCallingFake):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            task = next(str(m.content) for m in messages if isinstance(m, HumanMessage) and "해결 담당" in str(m.content))
            tasks.append(task)
            item = next(item for item in replies if f'"id": "{item}"' in task)
            reply = AIMessage(content="", tool_calls=[*replies[item], call("finish", summary="봤어요.")])

            return ChatResult(generations=[ChatGeneration(message=reply)])

    def agent(model, name, state, documents, middleware):
        conversations.append(name)
        tools_ = [add_tool("eligibility", ("text",)), *WRITE_TOOLS]

        return create_agent(ByItem(messages=iter([])), tools=tools_, middleware=middleware, context_schema=SectionContext)

    return agent


def test_items_with_the_same_warning_are_resolved_in_one_conversation_and_other_warnings_in_their_own(monkeypatch):
    # 2026-11-10 유료 확인 jbdc-16011: 경고 21개 중 14개가 같은 원문 값(110%)을 가리킴. 항목마다 따로 본 대화 14개 중 하나가 그 기준을 넣자
    # 나머지 13개 경고도 함께 풀림(해결 담당 51호출 $0.136) → 같은 경고는 한 대화에서 봄. 묶음마다 고른 결과만 합침
    document = parse(TEXT)
    age, structured = _text_only(document)
    suspected = "기준값 바로 뒤에 다른 기준값(110%)이 있는데 예외로 넣지 않았습니다. 가산·완화 기준이 빠졌는지 확인하세요 「{}」"

    def issues(spec, draft, state, rt, documents):
        rows = draft.items["eligibility"]
        shared = all(row["rule"]["status"] == "UNSTRUCTURED" for row in rows if row["id"] in ("age", "age2"))
        found = []

        for i, row in enumerate(rows):
            if row["id"] in ("age", "age2") and shared:  # 한 항목이 그 값을 쓰면 같은 값을 가리키던 경고가 함께 풀림
                found.append({"code": "EXCEPTION_SUSPECTED", "target": f"/eligibility/{i}", "item": row["id"], "description": suspected.format(row["id"])})

            if row["id"] == "age3" and row["rule"]["status"] == "UNSTRUCTURED":
                found.append(
                    {"code": "CRITERION_NOT_STRUCTURED", "target": f"/eligibility/{i}/rule", "item": "age3", "description": "조건식 없이 글로만 남겼습니다."}
                )

        return found

    replies = {
        "age": [call("update_item", section="eligibility", item_id="age", changes={"rule": structured})],
        "age3": [call("remove_item", section="eligibility", item_id="age3")],  # 경고를 없애려고 뺌: 쓰지 않음
    }
    conversations, tasks = [], []
    monkeypatch.setattr(section, "_agent", resolver_agents(replies, conversations, tasks))
    monkeypatch.setattr(section, "_issues", issues)
    draft = SectionDraft(("eligibility",), items={"eligibility": [dict(age), {**age, "id": "age2"}, {**age, "id": "age3"}]})
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), max_output_tokens=1000)
    rt = SimpleNamespace(models=SimpleNamespace(budget=None))
    resolved, record = section._resolve(spec, draft, {"document": document}, rt, ("text",), lambda name, max_output_tokens=None: None, [])
    assert conversations == ["resolver", "resolver"] and record["runs"] == 2  # 경고 묶음마다 새 대화(동시에)
    group = next(task for task in tasks if '"id": "age2"' in task)
    assert '"id": "age"' in group and "같은 경고(같은 원문 값)" in group and "적용되지 않는 항목은 그대로" in group
    assert {item: (run["group"], run["adopted"]) for item, run in record["items"].items()} == {"age": (["age", "age2"], True), "age3": (["age3"], False)}
    assert record["adopted"] and (record["targets"], record["before"], record["after"]) == (3, 3, 1) and "left" not in record
    statuses = [(row["id"], row["rule"]["status"]) for row in resolved.items["eligibility"]]
    assert statuses == [("age", "STRUCTURED"), ("age2", "UNSTRUCTURED"), ("age3", "UNSTRUCTURED")]
    assert [row["rule"]["status"] for row in draft.items["eligibility"]] == ["UNSTRUCTURED"] * 3  # 담당 초안은 그대로


def test_the_resolver_is_on_by_default_and_runs_three_conversations_at_a_time_up_to_six(monkeypatch):
    # 2026-11-08 유료 확인 dudc-8934: 경고 항목 12개를 한꺼번에 자격 출력 한도(3.6만)로 불러, 호출마다 최악 비용을 미리 잡는 예산이 공고
    # 상한에 닿아 10개가 시작도 못 함. 사용자 결정으로 기본 켬(false로 끔). 2026-11-10: 대화는 RESOLVER_RUNS개까지(남은 경고는 사람 확인)
    monkeypatch.delenv(section.RESOLVER_ENV, raising=False)
    assert section.resolver_on()
    monkeypatch.setenv(section.RESOLVER_ENV, "FALSE")
    assert not section.resolver_on()
    monkeypatch.setenv(section.RESOLVER_ENV, "true")
    assert section.resolver_on()

    document = parse(TEXT)
    age, structured = _text_only(document)
    names = [f"age{n}" for n in range(8)]

    def issues(spec, draft, state, rt, documents):  # 항목마다 다른 경고
        return [
            {"code": "CRITERION_NOT_STRUCTURED", "target": f"/eligibility/{i}/rule", "item": row["id"], "description": f"글로만 남겼습니다({row['id']})."}
            for i, row in enumerate(draft.items["eligibility"])
            if row["rule"]["status"] == "UNSTRUCTURED"
        ]

    replies = {name: [call("update_item", section="eligibility", item_id=name, changes={"rule": structured})] for name in names}
    workers, limits, conversations, tasks = [], [], [], []
    pool = section.ThreadPoolExecutor
    monkeypatch.setattr(section, "ThreadPoolExecutor", lambda max_workers: workers.append(max_workers) or pool(max_workers=max_workers))
    monkeypatch.setattr(section, "_agent", resolver_agents(replies, conversations, tasks))
    monkeypatch.setattr(section, "_issues", issues)
    draft = SectionDraft(("eligibility",), items={"eligibility": [{**age, "id": name} for name in names]})
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), max_output_tokens=36_000)
    rt = SimpleNamespace(models=SimpleNamespace(budget=None))

    def chat(name, max_output_tokens=None):
        limits.append(max_output_tokens)

    resolved, record = section._resolve(spec, draft, {"document": document}, rt, ("text",), chat, [])
    assert workers == [section.RESOLVER_WORKERS] * 2 == [3, 3] and limits == [section.RESOLVER_OUTPUT_TOKENS] * 6
    assert record["runs"] == section.RESOLVER_RUNS == 6 and record["left"] == [["age6"], ["age7"]]
    assert [row["rule"]["status"] for row in resolved.items["eligibility"]] == ["STRUCTURED"] * 6 + ["UNSTRUCTURED"] * 2


def test_after_each_round_the_resolver_skips_warnings_that_earlier_fixes_cleared(monkeypatch):
    # 차례마다 고친 것을 합쳐 다시 검증: 앞 차례 고침으로 풀린 경고는 보지 않음(같은 원문 값을 여러 항목이 가리키던 jbdc-16011처럼)
    document = parse(TEXT)
    age, structured = _text_only(document)
    names = ["age0", "age1", "age2", "age3"]

    def issues(spec, draft, state, rt, documents):
        rows = draft.items["eligibility"]
        found = [
            {"code": "CRITERION_NOT_STRUCTURED", "target": f"/eligibility/{i}/rule", "item": row["id"], "description": f"글로만 남겼습니다({row['id']})."}
            for i, row in enumerate(rows)
            if row["id"] != "age3" and row["rule"]["status"] == "UNSTRUCTURED"
        ]

        if rows[0]["rule"]["status"] == "UNSTRUCTURED":  # age0을 고치면 풀리는 age3 경고
            found.append({"code": "EXCEPTION_SUSPECTED", "target": "/eligibility/3", "item": "age3", "description": "다른 기준값(110%)"})

        return found

    replies = {name: [call("update_item", section="eligibility", item_id=name, changes={"rule": structured})] for name in names}
    conversations, tasks = [], []
    monkeypatch.setattr(section, "_agent", resolver_agents(replies, conversations, tasks))
    monkeypatch.setattr(section, "_issues", issues)
    draft = SectionDraft(("eligibility",), items={"eligibility": [{**age, "id": name} for name in names]})
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), max_output_tokens=1000)
    rt = SimpleNamespace(models=SimpleNamespace(budget=None))
    resolved, record = section._resolve(spec, draft, {"document": document}, rt, ("text",), lambda name, max_output_tokens=None: None, [])
    assert len(conversations) == 3 and not any('"id": "age3"' in task for task in tasks)
    assert (record["runs"], record["before"], record["after"]) == (3, 4, 0) and "left" not in record
    assert [row["rule"]["status"] for row in resolved.items["eligibility"]] == ["STRUCTURED"] * 3 + ["UNSTRUCTURED"]


def test_warnings_pointing_at_the_same_source_values_are_one_group_and_bigger_groups_come_first(monkeypatch):
    suspected = "기준값 바로 뒤에 다른 기준값({})이 있는데 예외로 넣지 않았습니다. 가산·완화 기준이 빠졌는지 확인하세요 「{}」"
    issues = [
        {"code": "CRITERION_NOT_STRUCTURED", "item": "a", "description": "조건식 없이 글로만 남겼습니다."},
        {"code": "EXCEPTION_SUSPECTED", "item": "b", "description": suspected.format("110%", "120%, 2명 110%")},
        {"code": "EXCEPTION_SUSPECTED", "item": "c", "description": suspected.format("110%", "100%, 2인 110%")},  # 글은 달라도 같은 값
        {"code": "EXCEPTION_SUSPECTED", "item": "a", "description": suspected.format("110%", "140%, 110%")},  # a는 첫 경고 묶음에서 함께 봄
        {"code": "EXCEPTION_SUSPECTED", "item": "d", "description": suspected.format("110%, 150%", "…")},  # 다른 값이면 다른 묶음
        {"code": "LOWER_BOUND_IN_ELIGIBILITY", "item": "e", "description": "하한"},  # 해결 담당이 보지 않는 경고
        {"code": "EXCEPTION_SUSPECTED", "description": "항목 없음"},
    ]
    groups = section._warned_groups(issues, set())
    assert [(signature, [issue["item"] for issue in members]) for signature, members in groups] == [
        (("EXCEPTION_SUSPECTED", "110%"), ["b", "c"]),
        (("CRITERION_NOT_STRUCTURED", "조건식 없이 글로만 남겼습니다."), ["a", "a"]),
        (("EXCEPTION_SUSPECTED", "110%, 150%"), ["d"]),
    ]
    assert section._warned_groups(issues, {groups[0][0]}) == groups[1:]  # 이미 본 묶음은 뺌
    monkeypatch.setattr(section, "RESOLVER_GROUP_ITEMS", 1)
    assert [issue["item"] for issue in section._warned_groups(issues, set())[0][1]] == ["b"]


def test_criteria_table_helpers_add_their_rows_first_and_the_eligibility_agent_is_told_what_they_did(monkeypatch):
    # 2026-11-10 유료 확인 jbdc-16011: 32행 소득표를 자격 담당 혼자 넣으며 회차마다 27값·15값만 넣음 → 표를 대상이 바뀌는 곳에서 나눠
    # 묶음마다 새 대화가 그 행만 넣고(동시에), 넣은 항목은 표 id를 앞에 붙여 자격 담당 초안에 합침. 끝내지 못한 묶음은 남은 행을 담당에게 넘김
    document = parse(criteria_text())
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k not in ("quoteRefs", "originalText")})
    tasks = []

    class ByChunk(ToolCallingFake):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            task = str(messages[1].content)
            tasks.append(task)
            first = "r16~r19" not in task
            add = call("add_eligibility", items=[{**age, "id": "income", "evidence": ["t1-1.r0" if first else "t1-1.r16"]}])
            calls = [add, call("finish", summary="넣었어요.")] if first else [add]  # 둘째 묶음은 끝내지 못하고 호출 상한

            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=calls))])

    names, limits = [], []

    def agent(model, name, state, documents, middleware):
        names.append(name)
        tools_ = [add_tool("eligibility", ("text",)), *WRITE_TOOLS]

        return create_agent(ByChunk(messages=iter([])), tools=tools_, middleware=middleware, context_schema=SectionContext)

    def chat(name, max_output_tokens=None):
        limits.append((name, max_output_tokens))

    monkeypatch.setattr(section, "_agent", agent)
    monkeypatch.setattr(section, "_table_issues", lambda *args: [])
    monkeypatch.setattr(section, "TABLE_CALLS", 1)
    draft = SectionDraft(("eligibility",))
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), instructions="자격을 넣습니다.", max_output_tokens=36_000)
    rt = SimpleNamespace(models=SimpleNamespace(budget=None))
    records = section._tables(spec, draft, {"document": document}, rt, ("text",), chat, [])
    assert names == [section.TABLE] * 2 and limits == [("eligibility", section.TABLE_OUTPUT_TOKENS)] * 2  # 응답 대기 한도는 자격 담당과 같게
    assert [row["id"] for row in draft.items["eligibility"]] == ["t1-1-income", "t1-1-income-2"] and draft.version > 0
    assert [(r["rows"], r["items"], r["stopped"]) for r in records] == [
        ("t1-1 행 r0~r15", ["t1-1-income"], None),
        ("t1-1 행 r16~r19", ["t1-1-income-2"], "모델 호출 상한(1번)"),
    ]
    first = next(task for task in tasks if "r0~r15" in task)
    assert "맡은 행: t1-1.r0, t1-1.r1, " in first and "다른 표·본문 글" in first and "t1-1.r16" not in first
    note = section.task(spec, {}, records)
    assert "# 기준표 담당이 먼저 넣은 것" in note and "t1-1-income: 대상 전체 — STRUCTURED" in note
    assert "t1-1 행 r0~r15(일반공급, 다자녀가구 특별공급, 노부모부양 특별공급, 신혼부부 특별공급): 항목 1개" in note
    assert "t1-1 행 r16~r19(신생아 특별공급): 기준표 담당이 다 넣지 못했습니다(모델 호출 상한(1번)). 넣은 항목 1개 말고" in note
    assert section.task(spec, {}) == section.task(spec, {}, [])  # 기준표 담당이 없으면 할 일 글은 그대로


def test_a_criteria_table_helper_hears_only_its_own_problems_and_the_missing_rows_it_was_given(monkeypatch):
    # 다른 기준·다른 표의 누락(자격 담당 몫)을 알리면 맡은 행 밖의 일을 함
    document = parse(criteria_text())
    _, newborn = criteria_chunks(document)
    candidate = {"eligibility": [condition("신생아 특별공급", 100)], "selectionRules": []}
    found = [
        {"code": "EXCEPTION_SUSPECTED", "target": "/eligibility/0", "item": "newborn", "description": "예외 의심"},
        {"code": "EXCEPTION_SUSPECTED", "target": "/eligibility/1", "item": "general", "description": "다른 담당의 항목"},
        {"code": "ELIGIBILITY_OMISSION_SUSPECTED", "target": "/quality/coverage/eligibility", "description": "다른 자격 기준이 없습니다"},
        {"code": "ITEM_NOT_ADDED", "target": "/eligibility", "item": "refused", "description": "거절"},
    ]
    monkeypatch.setattr(section, "_checked", lambda *args: (found, candidate))
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "newborn"}]}, rejected={("eligibility", "refused"): ["틀림"]})
    issues = section._table_issues(SimpleNamespace(sections=("eligibility",)), draft, {"document": document}, None, ("text",), newborn)
    codes = [(issue["code"], issue.get("item")) for issue in issues]
    assert codes == [("CRITERIA_TABLE_OMISSION_SUSPECTED", None), ("EXCEPTION_SUSPECTED", "newborn"), ("ITEM_NOT_ADDED", "refused")]
    assert issues[0]["description"].startswith("원문 자격 기준표 3행의 기준값 140%, 120%, 200%")  # 맡은 신생아 행만


def run_after_helpers(monkeypatch, found, given=None):
    """기준표 담당이 항목 하나를 넣은 뒤 자격 담당을 돌림. 자격 담당(가짜)은 차례마다 끝내기만 부르고, 받은 메시지를 차례마다 남김."""
    document = parse(TEXT)
    age, _ = _text_only(document)
    merged = {**age, "id": "t1-1-age"}

    def tables(spec, draft, state, rt, documents, chat, usage):
        draft.items.setdefault("eligibility", []).append(dict(merged))
        draft.version += 1
        usage.append({"agent": section.TABLE, "costUsd": 0.001})

        return [{"table": "t1-1", "rows": "t1-1 행 r0~r15", "groups": ["일반공급"], "stopped": None, "items": ["t1-1-age"], "brief": ["t1-1-age: …"]}]

    turns = []

    class Main(ToolCallingFake):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            turns.append(list(messages))
            reply = AIMessage(content="", tool_calls=[call("finish", summary="기준표 담당 항목을 봤어요.")])

            return ChatResult(generations=[ChatGeneration(message=reply)])

    def agent(model, name, state, documents, middleware):
        return create_agent(
            Main(messages=iter([])), tools=[add_tool("eligibility", ("text",)), *WRITE_TOOLS], middleware=middleware, context_schema=SectionContext
        )

    monkeypatch.setattr(section, "_tables", given or tables)
    monkeypatch.setattr(section, "_issues", lambda *args: found(*args) if callable(found) else list(found))
    monkeypatch.setattr(section, "document_ids", lambda material: ["text"])
    monkeypatch.setattr(section, "_agent", agent)
    monkeypatch.setenv(section.RESOLVER_ENV, "false")
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), instructions="자격을 넣습니다.", max_output_tokens=1000)
    rt = SimpleNamespace(models=SimpleNamespace(chat=lambda name, max_output_tokens=None: None, budget=None))

    return (turns, *section.run_section(spec, {"document": document, "material": None}, rt))


def test_the_eligibility_agent_starts_with_the_helpers_items_and_note_and_no_report_before_its_first_turn(monkeypatch):
    turns, parts, usage, trace = run_after_helpers(monkeypatch, [])
    assert len(turns[0]) == 2 and "# 기준표 담당이 먼저 넣은 것" in turns[0][1].content  # 원문·할 일만(시작하자마자 검증 결과를 붙이지 않음)
    assert trace["tables"][0]["items"] == ["t1-1-age"] and [row["id"] for row in trace["draft"]["items"]["eligibility"]] == ["t1-1-age"]
    assert [row["id"] for row in parts[0]["eligibility"]] == ["t1-1-age"] and usage[0]["agent"] == section.TABLE


def test_a_first_turn_that_only_finishes_after_the_helpers_is_sent_back_with_the_verification(monkeypatch):
    # 코드 검토(2026-11-10): 기준표 담당 항목을 넣은 뒤 검증을 「이미 봄」으로 두어, 첫 차례가 끝내기뿐이면 검증 없이 끝나 본문 자격 기준이 빠진 채
    # 기준표 항목만으로 다 넣음이 됨. 검증을 미리 해 두고 끝내기를 그 결과로 거둠
    found = [{"code": "ELIGIBILITY_OMISSION_SUSPECTED", "target": "/quality/coverage/eligibility", "description": "원문의 무주택 기준이 없습니다"}]
    turns, parts, usage, trace = run_after_helpers(monkeypatch, found)
    assert len(turns) >= 2 and len(turns[0]) == 2  # 첫 차례 전에는 그대로, 끝내기를 거두고 차례를 더 받음
    assert any(isinstance(m, HumanMessage) and "원문의 무주택 기준이 없습니다" in str(m.content) for m in turns[1])


def test_a_failing_check_after_the_helpers_stops_only_this_agent(monkeypatch):
    # 재검토(2026-11-10): 미리 하는 검증이 try 밖이라, 검증이 예외를 내면 담당만이 아니라 공고 처리 전체가 실패했음
    def broken(*args):
        raise RuntimeError("검증기 결함")

    turns, parts, usage, trace = run_after_helpers(monkeypatch, broken)
    assert trace["stopped"] and "검증기 결함" in trace["stopped"]
    assert [row["id"] for row in trace["draft"]["items"]["eligibility"]] == ["t1-1-age"]  # 넣은 항목은 두고 이 담당만 멈춤


def test_rows_a_stopped_table_helper_left_send_the_section_to_review_when_still_missing(monkeypatch):
    # 2026-11-10 재검토: 기준표 담당이 호출 상한에 끊긴 묶음의 남은 행은 할 일 글로만 넘어가, 자격 담당이 넣지 않고 끝내면 EXTRACTED로 남았음
    def stopped_tables(spec, draft, state, rt, documents, chat, usage):
        document = state["document"]
        age, _ = _text_only(document)
        draft.items.setdefault("eligibility", []).append({**age, "id": "t1-1-age"})
        draft.version += 1

        return [
            {"table": "t1-1", "rows": "t1-1 행 r0~r15", "groups": [], "stopped": "모델 호출 상한(6번)", "items": ["t1-1-age"], "brief": [], "spots": [3, 4]}
        ]

    seen = []
    monkeypatch.setattr(section, "_checked", lambda *args: ([], {"eligibility": [], "selectionRules": []}))

    def missed(candidate, text, rows):
        seen.append(rows)
        return ([("| 신생아 | 140% |", ["140%"], None)], {})

    monkeypatch.setattr(section, "missed_criteria_rows", missed)
    turns, parts, usage, trace = run_after_helpers(monkeypatch, [], given=stopped_tables)
    assert seen == [frozenset({3, 4})]  # 끝내지 못한 묶음의 행만 셈
    assert trace["draft"]["coverage"]["eligibility"]["status"] == "PARTIAL" and "1행" in trace["draft"]["coverage"]["eligibility"]["reason"]

    # 남은 행을 자격 담당이 넣었으면 그대로
    monkeypatch.setattr(section, "missed_criteria_rows", lambda candidate, text, rows: ([], {}))
    turns, parts, usage, trace = run_after_helpers(monkeypatch, [], given=stopped_tables)
    assert "eligibility" not in trace["draft"]["coverage"]


def test_rows_a_criteria_table_helper_could_not_add_are_handed_to_the_eligibility_agent(monkeypatch):
    # 코드 검토(2026-11-10): 기준표 담당이 PARTIAL로 끝내거나 거절된 항목을 남겨도 합칠 때 버려, 자격 담당은 「항목 N개, 다시 넣지 않음」만 받음
    document = parse(criteria_text())
    age = sparse({k: v for k, v in ai_part(example("housing"))["eligibility"][0].items() if k not in ("quoteRefs", "originalText")})

    class Partial(ToolCallingFake):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            add = call("add_eligibility", items=[{**age, "id": "income", "evidence": ["t1-1.r0"]}, {**age, "id": "bad", "evidence": []}])
            cover = call("set_coverage", section="eligibility", status="PARTIAL", reason="기관추천 행을 넣지 못함")
            reply = AIMessage(content="", tool_calls=[add, cover, call("finish", summary="일부만 넣었어요.")])

            return ChatResult(generations=[ChatGeneration(message=reply)])

    def agent(model, name, state, documents, middleware):
        tools_ = [add_tool("eligibility", ("text",)), *WRITE_TOOLS]
        return create_agent(Partial(messages=iter([])), tools=tools_, middleware=middleware, context_schema=SectionContext)

    monkeypatch.setattr(section, "_agent", agent)
    monkeypatch.setattr(section, "_table_issues", lambda *args: [])
    monkeypatch.setattr(section, "criteria_chunks", lambda document: criteria_chunks(document)[1:])  # 신생아 묶음 하나
    draft = SectionDraft(("eligibility",))
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), instructions="자격을 넣습니다.", max_output_tokens=36_000)
    rt = SimpleNamespace(models=SimpleNamespace(budget=None))
    records = section._tables(spec, draft, {"document": document}, rt, ("text",), lambda name, max_output_tokens=None: None, [])
    assert [(r["items"], r["refused"], r["partial"], r["stopped"]) for r in records] == [(["t1-1-income"], ["t1-1-bad"], "기관추천 행을 넣지 못함", None)]
    assert ("eligibility", "t1-1-bad") in draft.pending and draft.pending[("eligibility", "t1-1-bad")]["id"] == "t1-1-bad"
    assert [issue["item"] for issue in section._not_added(draft)] == ["t1-1-bad"]  # 자격 담당이 「고칠 것」으로 받음
    assert draft.coverage == {}  # 섹션 상태는 자격 담당이 정함
    note = section.table_note(records)
    assert "기준표 담당이 다 넣지 못했습니다(기관추천 행을 넣지 못함)" in note and "이 행의 남은 기준은 이 담당이 넣습니다" in note
    assert "넣을 때 거절된 항목(update_item으로 틀린 칸만 고쳐 넣음): t1-1-bad" in note


def test_criteria_table_helpers_are_on_by_default_and_a_failure_in_them_leaves_the_rows_to_the_eligibility_agent(monkeypatch):
    monkeypatch.delenv(section.TABLE_ENV, raising=False)
    assert section.tables_on()
    monkeypatch.setenv(section.TABLE_ENV, "FALSE")
    assert not section.tables_on()
    document = parse(criteria_text())
    draft = SectionDraft(("eligibility",))
    spec = SimpleNamespace(name="eligibility", sections=("eligibility",), max_output_tokens=36_000)
    rt = SimpleNamespace(models=SimpleNamespace(budget=None))

    def broken(*args, **kwargs):
        raise RuntimeError("고장")

    monkeypatch.setattr(section, "_agent", broken)  # 대화를 만들다 오류: 그 묶음만 멈추고 남은 행은 자격 담당이 넣음
    records = section._tables(spec, draft, {"document": document}, rt, ("text",), lambda name, max_output_tokens=None: None, [])
    assert [record["stopped"] for record in records] == ["RuntimeError: 고장"] * 2 and draft.items == {}
    assert section.table_note(records).count("이 행의 남은 기준은 이 담당이 넣습니다") == 2
    monkeypatch.setattr(section, "criteria_chunks", broken)  # 기준표를 찾다 오류: 기준표 담당 없이 진행
    assert section._tables(spec, draft, {"document": document}, rt, ("text",), None, []) == []


def test_the_resolver_copy_keeps_items_that_were_not_added():
    # 2026-11-10 코드 검토: 해결 담당이 고쳐 볼 사본이 거절·대기 항목을 버려, 사본 검증에서 ITEM_NOT_ADDED가 사라져 「문제가 줄었다」로
    # 보였음 → 아무것도 풀지 않은 답도 채택 관문을 지남
    draft = SectionDraft(("eligibility",), items={"eligibility": [{"id": "e1"}]})
    draft.rejected[("eligibility", "e2")] = ["/eligibility/1/rule: 형식 오류"]
    draft.pending[("eligibility", "e2")] = {"id": "e2"}
    copied = section._copy(SimpleNamespace(sections=("eligibility",)), draft)
    assert copied.rejected == draft.rejected and copied.pending == draft.pending
    copied.rejected.clear()
    assert draft.rejected  # 사본을 고쳐도 원래 초안은 그대로

    # 재검토: 실제로 버그였던 채택 관문까지 봄. 아무것도 풀지 않은 사본은 넣지 못한 항목 문제가 그대로라 채택하지 않음
    spec = SimpleNamespace(sections=("eligibility",))
    untouched = section._copy(spec, draft)
    before, after = section._not_added(draft), section._not_added(untouched)
    assert before and not section._settled(draft, untouched, {"e1"}, before, after)
    solved = section._copy(spec, draft)
    solved.items["eligibility"].append(solved.pending.pop(("eligibility", "e2")))
    solved.rejected.clear()
    assert section._settled(draft, solved, {"e1"}, before, section._not_added(solved))  # 풀면 채택


def test_an_update_writes_to_the_item_where_it_is_now_even_if_an_earlier_item_was_removed_meanwhile(monkeypatch):
    # 2026-11-10 코드 검토: 한 차례의 update_item·remove_item은 동시에 돌아, 고치기가 자리를 먼저 찾고 검사하는 사이 앞 항목이 빠지면
    # 다른 항목(e5)을 덮어써 사라지고 옛 항목이 남았음
    from mujuthaek_extraction.v2.tools import write

    rows = [{"id": "e2", "description": "앞"}, {"id": "e4", "description": "고칠 것"}, {"id": "e5", "description": "자산"}]
    draft = SectionDraft(("eligibility",), items={"eligibility": [dict(r) for r in rows]})
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))

    def remove_e2_meanwhile(*args, **kwargs):
        draft.items["eligibility"].pop(0)  # 같은 차례의 remove_item(e2)이 검사 사이에 끝남
        return []

    monkeypatch.setattr(write, "_problems", remove_e2_meanwhile)
    monkeypatch.setattr(write, "fill_original_text", lambda section, item, document: item)
    monkeypatch.setattr(write, "fill_scope", lambda section, item, documents: item)
    answer = json.loads(write.update_item.func("eligibility", "e4", {"description": "고침"}, SimpleNamespace(context=context)))
    assert answer == {"ok": "eligibility/e4 고침"}
    assert draft.items["eligibility"] == [{"id": "e4", "description": "고침"}, {"id": "e5", "description": "자산"}]


def _same_turn(monkeypatch, name, calls):
    """한 차례의 도구가 동시에 도는 것을 흉내: 두 호출이 모두 고칠 항목을 읽은 뒤(name 함수 앞)에야 쓰게 하고 답을 돌려줍니다."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from mujuthaek_extraction.v2.tools import write

    barrier, real = threading.Barrier(len(calls)), getattr(write, name)

    def after_both_read(*args, **kwargs):
        barrier.wait(timeout=5)
        return real(*args, **kwargs)

    monkeypatch.setattr(write, name, after_both_read)

    with ThreadPoolExecutor(len(calls)) as pool:
        return [json.loads(answer) for answer in pool.map(lambda run: run(), calls)]


def test_two_fixes_of_the_same_item_in_one_turn_keep_one_and_tell_the_other_to_fix_again(monkeypatch):
    # 2026-11-10 재검토: 고칠 항목을 잠금 밖에서 읽어, 같은 항목을 고치는 두 호출이 둘 다 「고침」으로 답하고 앞 고침이 사라짐
    from mujuthaek_extraction.v2.tools import write

    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply", "evidence": ["p1.2"]}
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    assert json.loads(write.add(context, "schedules", [schedule]))["added"] == ["apply"]
    runtime = SimpleNamespace(context=context)
    fixes = [
        lambda label=label: write.update_item.func("schedules", "apply", {"description": label}, runtime) for label in ("신청 기간이에요.", "접수 기간이에요.")
    ]
    answers = _same_turn(monkeypatch, "_apply", fixes)
    assert sorted(answer.get("error", "ok") for answer in answers) == ["CHANGED_MEANWHILE", "ok"]
    kept = ("신청 기간이에요.", "접수 기간이에요.")[next(i for i, answer in enumerate(answers) if "ok" in answer)]
    assert len(draft.items["schedules"]) == 1 and draft.items["schedules"][0]["description"] == kept

    # 넣을 때 거절된 항목을 같은 차례에 두 번 고쳐도 한 번만 넣음
    later = {**schedule, "id": "later", "evidence": ["p9.9"]}
    assert json.loads(write.add(context, "schedules", [later]))["failed"][0]["id"] == "later"
    monkeypatch.undo()
    fixes = [lambda: write.update_item.func("schedules", "later", {"evidence": ["p1.2"]}, runtime) for _ in range(2)]
    answers = _same_turn(monkeypatch, "_apply", fixes)
    assert sorted(answer.get("error", "ok") for answer in answers) == ["CHANGED_MEANWHILE", "ok"]
    assert [row["id"] for row in draft.items["schedules"]] == ["apply", "later"] and draft.pending == {} and draft.rejected == {}


def test_the_same_id_added_twice_in_one_turn_is_added_once(monkeypatch):
    # 2026-11-10 재검토: 같은 id 검사가 잠금 밖이라, 한 차례에 같은 항목을 두 번 넣으면 둘 다 들어감
    from mujuthaek_extraction.v2.tools import write

    schedule = {**sparse({k: v for k, v in ai_part(example("housing"))["schedules"][0].items() if k != "quoteRefs"}), "id": "apply", "evidence": ["p1.2"]}
    draft = SectionDraft(("schedules",))
    context = SectionContext(document=parse(TEXT), draft=draft, documents=("text",))
    answers = _same_turn(monkeypatch, "_problems", [lambda: write.add(context, "schedules", [schedule]) for _ in range(2)])
    assert sorted(len(answer["added"]) for answer in answers) == [0, 1]
    assert "이미 있는 id" in next(answer for answer in answers if not answer["added"])["failed"][0]["errors"][0]
    assert [row["id"] for row in draft.items["schedules"]] == ["apply"]


def test_a_section_left_with_items_refused_when_added_goes_to_review():
    # 2026-11-10 재검토: 거절된 항목(소득 상한 등)을 끝내 넣지 못하고 끝난 섹션이 「다 넣음」으로 남아 그 기준이 조용히 빠진 채 게시됨
    draft = SectionDraft(("eligibility", "schedules", "documents"))
    draft.items["eligibility"] = [{"id": "age"}]
    draft.rejected[("eligibility", "income")] = ["/evidence: 근거가 없습니다."]
    draft.coverage["schedules"] = {"status": "PARTIAL", "reason": "표 끝 행을 못 읽었어요."}
    draft.rejected[("schedules", "late")] = ["/startsAt: 날짜 형식"]
    draft.coverage["documents"] = {"status": "EXTRACTED"}
    section._mark_not_added(draft)
    assert draft.coverage["eligibility"]["status"] == "PARTIAL" and "1개(income)" in draft.coverage["eligibility"]["reason"]
    assert draft.coverage["schedules"] == {"status": "PARTIAL", "reason": "표 끝 행을 못 읽었어요."}  # 담당이 적은 이유를 둠
    assert draft.coverage["documents"] == {"status": "EXTRACTED"}  # 거절이 남지 않은 섹션은 그대로
