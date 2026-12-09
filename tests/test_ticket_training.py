"""工单教学验收。外部模型和检索返回固定结果，审批与合并使用真实 SQLite。"""

import tempfile
import base64
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services import ticket_training as storage


def test_version_specific_knowledge_and_image_protocol(http_workspace, monkeypatch):
    client, api = http_workspace
    import httpx
    from openai import OpenAI
    from app.services.bm25_service import BM25Service

    docs = [
        SimpleNamespace(metadata={"source": f"身份服务 v{version} 手册"}, page_content=f"锁定处理步骤 {version}")
        for version in ("2.10", "2.1.1", "2.1")
    ]
    docs.append(SimpleNamespace(metadata={"source": "支付 v2.1 手册"}, page_content="支付故障"))
    index = BM25Service()
    index.build_index(docs)
    monkeypatch.setattr("app.services.bm25_service.bm25_service", index)
    actor = {"x-actor": "teacher"}
    result = client.post("lookup", headers=actor, json={"service": "身份服务", "version": "2.1", "text": "锁定"})
    assert result.json() == {"sources": ["【身份服务 v2.1 手册】锁定处理步骤 2.1"]}

    raw = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+iX1sAAAAASUVORK5CYII=")
    cfg = SimpleNamespace(TICKET_VISION_MODEL="", TICKET_VISION_BASE_URL="https://vision.test/v1",
                          TICKET_VISION_API_KEY="test-only")
    monkeypatch.setattr(api, "get_settings", lambda: cfg)
    upload = {"file": ("shot.png", raw, "image/png")}
    assert client.post("read-image", headers=actor, files=upload).status_code == 503
    assert client.post("read-image", headers=actor, files={"file": ("invalid.png", b"plain text")}).status_code == 415
    cfg.TICKET_VISION_MODEL = "demo-vision"

    def vision_endpoint(request):
        body = json.loads(request.content)
        assert request.url.host == "vision.test" and body["model"] == "demo-vision"
        image = body["messages"][0]["content"][1]["image_url"]["url"]
        prefix, encoded = image.split(",", 1)
        assert prefix == "data:image/png;base64" and base64.b64decode(encoded) == raw
        return httpx.Response(200, json={"id": "vision", "created": 1, "model": "demo-vision",
            "object": "chat.completion", "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": "ERR_TIMEOUT"}}]})

    monkeypatch.setattr(api, "OpenAI", lambda **kw: OpenAI(**kw, http_client=httpx.Client(transport=httpx.MockTransport(vision_endpoint))))
    assert client.post("read-image", headers=actor, files=upload).json() == {"text": "ERR_TIMEOUT"}


DEMONSTRATION = {
    "name": "登录账号锁定",
    "service": "身份服务",
    "version": "2.1",
    "example": "多次输入错误密码后，页面提示账号已锁定。",
    "cause": "连续认证失败触发账号临时锁定",
    "steps": ["search", "draft", "approve"],
    "reply": "请等待自动解锁，或按账号解锁手册联系值班。",
    "on_call": "on-call",
    "sources": ["账号解锁手册"],
}
CORRECTION = "五分钟内至少三位不同报告人确认同一锁定根因，合并后经人工批准通知值班。"
RULE = {"mode": "merge", "threshold": 3, "window_minutes": 5, "notify": True}
ASSESSMENT = {"match": "same", "evidence": "页面明确显示账户因连续密码错误暂停使用。"}
SOURCES = ["认证错误码索引", "账号解锁手册"]


@pytest.fixture
def database():
    with tempfile.TemporaryDirectory(prefix="ticket-training-") as directory:
        yield storage.TrainingStore(Path(directory) / "training.sqlite3")


@pytest.fixture
def published(database):
    skill = database.create("teacher", DEMONSTRATION)
    return database.publish("teacher", skill["id"], CORRECTION, RULE)


def request_data(reporter, text="密码输错几回后账户暂时不可用", **overrides):
    return {
        "request_id": str(uuid4()),
        "service": DEMONSTRATION["service"],
        "version": DEMONSTRATION["version"],
        "reporter": reporter,
        "text": text,
        **overrides,
    }


def test_merges_only_distinct_reporters_in_same_scope_and_window(database, published, monkeypatch):
    times = iter([1000, 1301, 1302, 1303, 1304, 1305, 1306])
    monkeypatch.setattr(storage, "time", SimpleNamespace(time=lambda: next(times)))
    skill = published["id"]
    expired = database.submit("teacher", skill, request_data("旧报告人"), ASSESSMENT, SOURCES)
    first = database.submit("teacher", skill, request_data("Alice"), ASSESSMENT, SOURCES)
    repeated = database.submit("colleague", skill, request_data("alice"), ASSESSMENT, SOURCES)
    wrong_version = database.submit("teacher", skill, request_data("其他版本", version="2.0"), ASSESSMENT, SOURCES)
    timeout = database.submit("teacher", skill, request_data("超时用户", "连接超时"), {"match": "different"}, SOURCES)
    second = database.submit("colleague", skill, request_data("Bob"), ASSESSMENT, SOURCES)
    third = database.submit("teacher", skill, request_data("Carol"), ASSESSMENT, SOURCES)

    assert not second["event_id"]
    assert third["event_id"]
    assert CORRECTION in third["reason"]
    assert third["sources"] == SOURCES
    history = {ticket["id"]: ticket for actor in ("teacher", "colleague") for ticket in database.dashboard(actor)["tickets"]}
    for ticket in (first, repeated, second, third):
        assert history[ticket["id"]]["event_id"] == third["event_id"]
    for ticket in (expired, wrong_version, timeout):
        assert history[ticket["id"]]["event_id"] is None
    assert wrong_version["match"] == timeout["match"] == "different"
    assert wrong_version["status"] == timeout["status"] == "clarify"


def test_uncertain_assessments_require_followup_without_approval(database, published):
    ticket = database.submit(
        "teacher", published["id"], request_data("A", "进不去"),
        {"match": "same", "reply": "请直接解锁。"}, [],
    )

    assert ticket["match"] == "uncertain"
    assert ticket["status"] == "clarify"
    assert ticket["question"]
    assert ticket["reply"] == ""
    with pytest.raises(storage.TrainingError) as error:
        database.approve("teacher", ticket["id"], True)
    assert error.value.status == 409
    assert database.dashboard("on-call")["notices"] == []


def test_approval_is_private_idempotent_and_persists_one_notice(database, published):
    skill = published["id"]
    submission = request_data("A")
    first = database.submit("teacher", skill, submission, ASSESSMENT, SOURCES)
    second = database.submit("colleague", skill, request_data("B"), ASSESSMENT, SOURCES)
    third = database.submit("teacher", skill, request_data("C"), ASSESSMENT, SOURCES)

    assert database.get_submission("teacher", skill, submission)["id"] == first["id"]
    with pytest.raises(storage.TrainingError) as error:
        database.get_submission("teacher", skill, {**submission, "text": "另一份工单"})
    assert error.value.status == 409

    assert database.dashboard("on-call")["notices"] == []
    with pytest.raises(storage.TrainingError) as error:
        database.approve("on-call", first["id"], True)
    assert error.value.status == 404
    assert database.approve("teacher", third["id"], False)["status"] == "rejected"
    assert database.dashboard("on-call")["notices"] == []
    with pytest.raises(storage.TrainingError) as error:
        database.approve("teacher", third["id"], True)
    assert error.value.status == 409

    accepted = database.approve("teacher", first["id"], True)
    assert accepted["status"] == "approved"
    assert database.approve("teacher", first["id"], True) == accepted
    assert database.approve("colleague", second["id"], True)["status"] == "approved"
    reopened = storage.TrainingStore(database.path)
    assert reopened.get_skill("colleague", skill)["correction"] == CORRECTION
    assert reopened.dashboard("teacher")["notices"] == []
    assert reopened.dashboard("on-call")["tickets"] == []
    notice, = reopened.dashboard("on-call")["notices"]
    assert notice["event_id"] == third["event_id"]
    assert notice["ticket_id"] == first["id"]
    assert reopened.get_submission("teacher", skill, submission) == accepted


@pytest.fixture
def http_workspace(database, monkeypatch):
    fastapi = pytest.importorskip("fastapi")
    for dependency in ("httpx", "jose", "passlib", "python_multipart"):
        pytest.importorskip(dependency)
    from fastapi.testclient import TestClient

    from app.api import ticket_training as api

    app = fastapi.FastAPI()
    app.include_router(api.router, prefix="/api/ticket-training")
    app.dependency_overrides[api.get_store] = lambda: database

    def current_user(x_actor: str = fastapi.Header()):
        return {"sub": x_actor}

    app.dependency_overrides[api.get_current_user] = current_user
    monkeypatch.setattr(api, "known_user", lambda username: username == DEMONSTRATION["on_call"])
    with TestClient(app, base_url="http://testserver/api/ticket-training/") as client:
        yield client, api


def test_teach_correct_and_submit_through_http(http_workspace, monkeypatch):
    client, api = http_workspace
    teacher = {"x-actor": "teacher"}
    colleague = {"x-actor": "colleague"}
    on_call = {"x-actor": "on-call"}
    png = b"\x89PNG\r\n\x1a\n" + b"test payload"
    lookup_calls = []

    def read_image(raw, mime):
        assert (raw, mime) == (png, "image/png")
        return "连续输入错误密码后，系统提示账户已锁定"

    def lookup_sources(service, version, text):
        assert (service, version) == (DEMONSTRATION["service"], DEMONSTRATION["version"])
        lookup_calls.append(text)
        return SOURCES

    def model_answer(instruction, data):
        text = data["ticket"]
        if text == "密码输错太多次，现在这个账号不能用了":
            return {"match": "same", "cause": DEMONSTRATION["cause"], "evidence": "密码输错太多次", "question": ""}
        if text == "请求超出了时间限制，客户端没有收到响应":
            return {"match": "different", "cause": "请求超时", "evidence": "请求超出了时间限制", "question": ""}
        if text == "客户端无法完成认证":
            return {"match": "same", "cause": DEMONSTRATION["cause"], "evidence": "页面提示账号已锁定", "question": ""}
        return {"match": "uncertain", "cause": "", "evidence": "", "question": "请提供报错或错误码。"}

    monkeypatch.setattr(api, "read_screenshot", read_image)
    monkeypatch.setattr(api, "lookup_sources", lookup_sources)
    monkeypatch.setattr(api, "_json_answer", model_answer)

    image = client.post("read-image", headers=teacher, files={"file": ("report.png", png, "image/png")})
    assert image.status_code == 200, image.text
    example = image.json()["text"]
    assert "账户已锁定" in example
    lookup = client.post("lookup", headers=teacher, json={
        "service": DEMONSTRATION["service"], "version": DEMONSTRATION["version"], "text": example,
    })
    assert lookup.status_code == 200, lookup.text
    demonstration = {**DEMONSTRATION, "example": example, "sources": lookup.json()["sources"]}
    draft = client.post("skills", headers=teacher, json=demonstration)
    assert draft.status_code == 200, draft.text
    draft = draft.json()
    assert draft["status"] == "draft"
    assert draft["counterexample"]["reporter_count"] == 20
    assert draft["counterexample"]["window_minutes"] == 1
    assert client.get("workspace", headers=colleague).json()["skills"] == []
    skill = f"skills/{draft['id']}"
    assert client.post(f"{skill}/tickets", headers=teacher, json=request_data("A")).status_code == 409

    correction = {"correction": "5分钟内2位不同报告人反馈同一故障时就合并事件并通知值班人"}
    result = client.post(f"{skill}/publish", headers=teacher, json=correction)
    assert result.status_code == 200, result.text
    assert result.json()["rule"] == {**RULE, "threshold": 2}
    assert client.post(f"{skill}/publish", headers=colleague, json=correction).status_code == 404

    submission = request_data("A", "密码输错太多次，现在这个账号不能用了")
    result = client.post(f"{skill}/tickets", headers=teacher, json=submission)
    assert result.status_code == 200, result.text
    first = result.json()
    assert first["match"] == "same"
    assert first["status"] == "pending_approval"
    assert first["event_id"] is None
    assert first["evidence"] == "密码输错太多次"
    assert first["reply"] == DEMONSTRATION["reply"]
    assert submission["text"] in lookup_calls
    lookup_count = len(lookup_calls)
    assert client.post(f"{skill}/tickets", headers=teacher, json=submission).json() == first
    assert len(lookup_calls) == lookup_count
    conflict = client.post(f"{skill}/tickets", headers=teacher, json={**submission, "text": "另一条报修"})
    assert conflict.status_code == 409

    for text, match, version in (
        ("请求超出了时间限制，客户端没有收到响应", "different", DEMONSTRATION["version"]),
        ("进不去", "uncertain", DEMONSTRATION["version"]),
        ("客户端无法完成认证", "uncertain", DEMONSTRATION["version"]),
        (example, "different", "2.0"),
    ):
        result = client.post(f"{skill}/tickets", headers=colleague, json=request_data("B", text, version=version))
        assert result.status_code == 200, result.text
        ticket = result.json()
        assert ticket["match"] == match
        assert ticket["status"] == "clarify"
        assert ticket["question"]
        assert ticket["event_id"] is None

    result = client.post(f"{skill}/tickets", headers=colleague, json=request_data("B", example))
    assert result.status_code == 200, result.text
    second = result.json()
    assert second["event_id"]
    assert client.get("workspace", headers=on_call).json()["notices"] == []
    assert client.post(f"tickets/{first['id']}/decision", headers=colleague, json={"approve": True}).status_code == 404
    for actor, ticket in ((teacher, first), (colleague, second), (teacher, first)):
        decision = client.post(f"tickets/{ticket['id']}/decision", headers=actor, json={"approve": True})
        assert decision.status_code == 200, decision.text
        assert decision.json()["status"] == "approved"
    notice, = client.get("workspace", headers=on_call).json()["notices"]
    assert notice["event_id"] == second["event_id"]


def test_timeout_symptom_without_taught_cause_cannot_join_incident(http_workspace, monkeypatch):
    client, api = http_workspace
    actor = {"x-actor": "teacher"}
    demonstration = {
        **DEMONSTRATION,
        "name": "连接池问题",
        "cause": "连接池耗尽导致接口超时",
        "example": "监控显示连接池耗尽导致接口超时。",
        "reply": "请联系值班查看连接池占用。",
    }

    def offline_model(*args):
        raise ConnectionError("验收环境禁止访问外部模型")

    monkeypatch.setattr(api, "_json_answer", offline_model)
    monkeypatch.setattr(api, "lookup_sources", lambda *args: [])
    draft = client.post("skills", headers=actor, json=demonstration)
    assert draft.status_code == 200, draft.text
    skill = f"skills/{draft.json()['id']}"
    result = client.post(f"{skill}/publish", headers=actor, json={
        "correction": "5分钟内2位不同报告人反馈同一故障时就合并事件并通知值班人",
    })
    assert result.status_code == 200, result.text

    for report in ("客户端报连接超时，DNS 解析失败", "接口超时，连接池耗尽已排除", "页面提示账户已锁定"):
        result = client.post(f"{skill}/tickets", headers=actor, json=request_data("A", report))
        assert result.status_code == 200, result.text
        assert result.json()["status"] == "clarify"
        assert result.json()["event_id"] is None
        assert result.json()["reply"] == ""

    report = "接口一直未返回而逾时，监控确认连接池耗尽"
    result = client.post(f"{skill}/tickets", headers=actor, json=request_data("B", report))
    assert result.status_code == 200, result.text
    assert result.json()["match"] == "same"
    assert result.json()["evidence"] == "连接池耗尽"
    assert result.json()["status"] == "pending_approval"
    assert result.json()["event_id"] is None


def test_only_demonstrated_actions_run_and_approval_must_be_last(http_workspace, monkeypatch):
    client, api = http_workspace
    teacher = {"x-actor": "teacher"}
    calls = []

    def lookup_sources(*args):
        calls.append(args)
        return SOURCES

    monkeypatch.setattr(api, "lookup_sources", lookup_sources)
    bad_order = client.post("skills", headers=teacher, json={**DEMONSTRATION, "steps": ["approve", "draft"]})
    assert bad_order.status_code == 422
    draft = client.post("skills", headers=teacher, json={**DEMONSTRATION, "steps": ["approve"]})
    assert draft.status_code == 200, draft.text
    skill = f"skills/{draft.json()['id']}"
    publication = client.post(f"{skill}/publish", headers=teacher, json={"correction": "逐单处理"})
    assert publication.status_code == 200, publication.text

    result = client.post(f"{skill}/tickets", headers=teacher, json=request_data("A", DEMONSTRATION["example"]))
    assert result.status_code == 200, result.text
    ticket = result.json()
    assert ticket["status"] == "pending_approval"
    assert ticket["reply"] == ""
    assert ticket["sources"] == []
    assert ticket["steps"] == ["approve"]
    assert [step["action"] for step in ticket["step_results"]] == ticket["steps"]
    assert calls == []

    draft = client.post("skills", headers=teacher, json={
        **DEMONSTRATION,
        "steps": ["clarify", "search", "draft", "approve"],
        "reply": "{报修人}，请查看 {服务} {版本} 的处理手册。",
    })
    assert draft.status_code == 200, draft.text
    skill = f"skills/{draft.json()['id']}"
    publication = client.post(f"{skill}/publish", headers=teacher, json={"correction": "逐单处理"})
    assert publication.status_code == 200, publication.text
    result = client.post(f"{skill}/tickets", headers=teacher, json=request_data("A", "客户端连接超时"))
    assert result.status_code == 200, result.text
    ticket = result.json()
    assert ticket["status"] == "clarify"
    assert ticket["steps"] == ["clarify"]
    assert ticket["step_results"] == [{"action": "clarify", "detail": ticket["question"]}]
    assert ticket["reply"] == ""
    assert ticket["sources"] == []
    assert calls == []

    result = client.post(f"{skill}/tickets", headers=teacher, json=request_data("小程", DEMONSTRATION["example"]))
    assert result.status_code == 200, result.text
    ticket = result.json()
    assert ticket["steps"] == ["clarify", "search", "draft", "approve"]
    assert [step["action"] for step in ticket["step_results"]] == ticket["steps"]
    assert ticket["reply"] == "小程，请查看 身份服务 2.1 的处理手册。"
    assert ticket["sources"] == SOURCES
