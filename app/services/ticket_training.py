"""SQLite storage for demonstrated ticket workflows and in-app approvals."""

import json
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4


class TrainingError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


_SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    skill_id TEXT NOT NULL REFERENCES skills(id),
    service TEXT NOT NULL,
    version TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    actor TEXT NOT NULL,
    skill_id TEXT NOT NULL REFERENCES skills(id),
    request_id TEXT NOT NULL,
    request TEXT NOT NULL,
    service TEXT NOT NULL,
    version TEXT NOT NULL,
    reporter TEXT NOT NULL,
    match TEXT NOT NULL,
    status TEXT NOT NULL,
    event_id TEXT REFERENCES events(id),
    reason TEXT NOT NULL,
    created_at REAL NOT NULL,
    data TEXT NOT NULL,
    UNIQUE(actor, request_id)
);
CREATE INDEX IF NOT EXISTS tickets_window ON tickets(skill_id, service, version, match, created_at);
CREATE INDEX IF NOT EXISTS tickets_actor ON tickets(actor, created_at);
CREATE INDEX IF NOT EXISTS events_window ON events(skill_id, service, version, updated_at);
CREATE TABLE IF NOT EXISTS notices (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE REFERENCES events(id),
    ticket_id TEXT NOT NULL REFERENCES tickets(id),
    skill_id TEXT NOT NULL REFERENCES skills(id),
    recipient TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS notices_recipient ON notices(recipient, created_at);
"""


def _json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def _text(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise TrainingError(422, f"请提供 {key}。")
    return value.strip()


def _strings(data, key):
    values = data.get(key, [])
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise TrainingError(422, f"{key} 必须是字符串列表。")
    return [value.strip() for value in values if value.strip()]


def _skill(row):
    return {**json.loads(row["data"]), "id": row["id"], "owner": row["owner"], "status": row["status"]}


def _ticket(row):
    return {
        "step_results": [],
        **json.loads(row["request"]),
        **json.loads(row["data"]),
        **{key: row[key] for key in ("id", "skill_id", "status", "match", "event_id", "reason", "created_at")},
    }


def _steps(skill):
    # 早期可以把审批选在中间，回放时把它作为最后一道门。
    steps = skill["steps"]
    return [step for step in steps if step != "approve"] + (["approve"] if "approve" in steps else [])


def _matched(assessment):
    return assessment.get("match") == "same" and bool(str(assessment.get("evidence") or "").strip())


def should_search(skill: dict, assessment: dict) -> bool:
    """在开启写事务前准备可到达的检索，未用到的资料不会进入回放。"""
    for step in _steps(skill):
        if step == "search":
            return True
        if not _matched(assessment):
            return False
    return False


def _record_step(detail, action, message):
    for result in detail["step_results"]:
        if result["action"] == action:
            result["detail"] = message
            return
    if action not in detail["steps"]:
        detail["steps"].append(action)
    detail["step_results"].append({"action": action, "detail": message})


class TrainingStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connection(self, *, write=False):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _get_skill(conn, actor, skill_id, *, owner_only=False):
        row = conn.execute("SELECT * FROM skills WHERE id = ?", (skill_id,)).fetchone()
        if not row or (row["owner"] != actor and (owner_only or row["status"] != "published")):
            raise TrainingError(404, "未找到可访问的流程。")
        return _skill(row)

    def create(self, owner: str, data: dict) -> dict:
        skill = {key: _text(data, key) for key in ("name", "service", "version", "example", "cause", "on_call")}
        skill["steps"] = _strings(data, "steps")
        skill["reply"] = _text(data, "reply") if "draft" in skill["steps"] else ""
        if (not skill["steps"] or len(set(skill["steps"])) != len(skill["steps"])
                or not set(skill["steps"]) <= {"search", "clarify", "draft", "approve"}):
            raise TrainingError(422, "请选择示范步骤，每个步骤只能选择一次。")
        if "approve" in skill["steps"] and skill["steps"][-1] != "approve":
            raise TrainingError(422, "审批须为示范的最后一步。")
        skill["sources"] = _strings(data, "sources")
        skill["counterexample"] = {
            "service": skill["service"],
            "version": skill["version"],
            "window_minutes": 1,
            "reporter_count": 20,
            "text": f"刚才你为「{skill['cause']}」示范了一张工单。如果 {skill['service']} "
                    f"{skill['version']} 在 1 分钟内收到 20 位不同报修人的同类反馈，"
                    "还逐单回复吗？告诉我何时合成事件，以及是否需要通知值班人。",
        }
        skill_id = uuid4().hex
        with self._connection(write=True) as conn:
            conn.execute("INSERT INTO skills VALUES (?, ?, 'draft', ?)", (skill_id, owner, _json(skill)))
        return {**skill, "id": skill_id, "owner": owner, "status": "draft"}

    def publish(self, owner: str, skill_id: str, correction: str, rule: dict) -> dict:
        correction = _text({"correction": correction}, "correction")
        mode = rule.get("mode")
        threshold, window, notify = (rule.get(key) for key in ("threshold", "window_minutes", "notify"))
        if (mode not in ("merge", "individual", "clarify") or type(threshold) is not int or threshold < 1
                or type(window) is not int or window < 1 or type(notify) is not bool):
            raise TrainingError(422, "请提供有效的处理方式、报告人数、时间窗和通知选项。")
        revision = {
            "correction": correction,
            "rule": {"mode": mode, "threshold": threshold, "window_minutes": window, "notify": notify},
        }
        with self._connection(write=True) as conn:
            skill = self._get_skill(conn, owner, skill_id, owner_only=True)
            if skill["status"] == "published":
                if any(skill[key] != value for key, value in revision.items()):
                    raise TrainingError(409, "此流程已按另一份修订发布。")
                return skill
            data = {key: value for key, value in skill.items() if key not in ("id", "owner", "status")}
            data.update(revision)
            conn.execute("UPDATE skills SET status = 'published', data = ? WHERE id = ?", (_json(data), skill_id))
            return {**data, "id": skill_id, "owner": owner, "status": "published"}

    def get_skill(self, actor: str, skill_id: str) -> dict:
        with self._connection() as conn:
            return self._get_skill(conn, actor, skill_id)

    def dashboard(self, actor: str) -> dict:
        with self._connection() as conn:
            conn.execute("BEGIN")
            skills = conn.execute("SELECT * FROM skills WHERE owner = ? OR status = 'published' ORDER BY rowid DESC",
                                  (actor,))
            tickets = conn.execute("SELECT * FROM tickets WHERE actor = ? ORDER BY created_at DESC, rowid DESC",
                                   (actor,))
            notices = conn.execute("SELECT * FROM notices WHERE recipient = ? ORDER BY created_at DESC", (actor,))
            return {"skills": [_skill(row) for row in skills], "tickets": [_ticket(row) for row in tickets],
                    "notices": [dict(row) for row in notices]}

    @staticmethod
    def _request(data):
        request = {key: _text(data, key) for key in ("request_id", "service", "version", "reporter", "text")}
        try:
            request["request_id"] = str(UUID(request["request_id"]))
        except ValueError as exc:
            raise TrainingError(422, "request_id 必须是有效的 UUID。") from exc
        return request

    @staticmethod
    def _existing(conn, actor, skill_id, request):
        row = conn.execute("SELECT * FROM tickets WHERE actor = ? AND request_id = ?",
                           (actor, request["request_id"])).fetchone()
        if row and (row["skill_id"] != skill_id or json.loads(row["request"]) != request):
            raise TrainingError(409, "此 request_id 已用于另一份工单。")
        return _ticket(row) if row else None

    def get_submission(self, actor: str, skill_id: str, data: dict) -> dict | None:
        request = self._request(data)
        with self._connection() as conn:
            return self._existing(conn, actor, skill_id, request)

    @staticmethod
    def _assess(skill, request, assessment):
        same_scope = (skill["service"].casefold(), skill["version"].casefold()) == (
            request["service"].casefold(), request["version"].casefold(),
        )
        match = assessment.get("match") if same_scope else "different"
        detail = {key: str(assessment.get(key) or "").strip() for key in ("cause", "evidence", "question")}
        detail.update({"reply": "", "steps": [], "step_results": [], "sources": []})
        if match not in ("same", "different") or (match == "same" and not _matched(assessment)):
            match = "uncertain"
        if not same_scope:
            detail["cause"] = ""
            detail["evidence"] = ""
            reason = "服务或版本与示范范围不匹配，需单独核实。"
            detail["question"] = "请核实受影响的服务和版本，或选择对应的已发布流程。"
        elif match == "same":
            detail["cause"] = detail["cause"] or skill["cause"]
            detail["question"] = ""
            reason = "根因与示范匹配。"
        elif match == "different":
            reason = "根因与示范不同，需单独核实。"
        else:
            reason = "证据不足以确认示范根因。"
        return match, reason, detail

    @staticmethod
    def _replay(skill, request, detail, sources, *, clarify):
        if clarify and not detail["question"]:
            detail["question"] = "请补充发生时间、影响范围及显示的错误信息。"
        for step in _steps(skill):
            if step == "search":
                detail["sources"] = sources
                message = f"找到 {len(sources)} 条本次服务和版本的资料。" if sources else "本次未找到对应服务和版本的资料。"
                if skill["sources"]:
                    message += "示范附有参考资料，保留在示范中。"
                _record_step(detail, step, message)
            elif step == "clarify":
                if clarify:
                    _record_step(detail, step, detail["question"])
                    return "clarify"
                _record_step(detail, step, "已核对服务、版本及报错证据，根因与示范匹配。")
            elif clarify:
                break
            elif step == "draft":
                fields = {
                    "报修人": request["reporter"], "服务": request["service"],
                    "版本": request["version"], "报错": request["text"],
                }
                detail["reply"] = re.sub(r"\{(报修人|服务|版本|报错)\}", lambda m: fields[m[1]], skill["reply"])
                _record_step(detail, step, "已根据本次工单填充回复草稿。")
            elif step == "approve":
                _record_step(detail, step, "已到达审批步骤，等待经办人确认。")
                return "pending_approval"
        return "clarify" if clarify else "draft"

    @staticmethod
    def _window(conn, skill, request, now):
        rule = skill["rule"]
        scope = (skill["id"], request["service"].casefold(), request["version"].casefold())
        cutoff = now - 60 * rule["window_minutes"]
        params = (*scope, cutoff)
        reporters = conn.execute(
            """SELECT COUNT(*) FROM (
                   SELECT reporter FROM tickets
                   WHERE skill_id = ? AND service = ? AND version = ? AND match = 'same' AND created_at >= ?
                   UNION SELECT ?
               )""",
            (*params, request["reporter"].casefold()),
        ).fetchone()[0]
        return params, reporters

    @staticmethod
    def _merge(conn, skill, params, count_note, now):
        active = conn.execute(
            """SELECT id FROM events WHERE skill_id = ? AND service = ? AND version = ? AND updated_at >= ?
               ORDER BY updated_at DESC LIMIT 1""",
            params,
        ).fetchone()
        event_id = active["id"] if active else uuid4().hex
        if active:
            conn.execute("UPDATE events SET updated_at = ? WHERE id = ?", (now, event_id))
        else:
            conn.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?)", (event_id, *params[:3], now))

        reason = (
            f"{count_note} 已归入同一故障事件。已结单可计入人数，审批决定保留。修订依据：{skill['correction']}"
        )
        eligible = conn.execute(
            """SELECT id, data FROM tickets
               WHERE skill_id = ? AND service = ? AND version = ? AND match = 'same' AND created_at >= ?
                 AND event_id IS NULL AND status IN ('pending_approval', 'draft')""",
            params,
        ).fetchall()
        for ticket in eligible:
            detail = json.loads(ticket["data"])
            detail.setdefault("step_results", [])
            message = "合并事件等待确认，批准后向值班人发送一次站内通知。" if skill["rule"]["notify"] else "合并事件等待确认。"
            _record_step(detail, "approve", message)
            conn.execute(
                "UPDATE tickets SET event_id = ?, reason = ?, status = 'pending_approval', data = ? WHERE id = ?",
                (event_id, reason, _json(detail), ticket["id"]),
            )

    def submit(self, actor: str, skill_id: str, data: dict, assessment: dict, sources: list[str]) -> dict:
        request = self._request(data)
        with self._connection(write=True) as conn:
            previous = self._existing(conn, actor, skill_id, request)
            if previous:
                return previous
            skill = self._get_skill(conn, actor, skill_id)
            if skill["status"] != "published":
                raise TrainingError(409, "请先发布流程，再提交工单。")
            match, reason, detail = self._assess(skill, request, assessment)
            ticket_id = uuid4().hex
            now = time.time()
            rule = skill["rule"]
            reached = False
            clarify = match != "same"
            if match == "same":
                params, reporters = self._window(conn, skill, request, now)
                reached = reporters >= rule["threshold"]
                count_note = (
                    f"最近 {rule['window_minutes']} 分钟内有 {reporters} 位匹配的报告人，"
                    f"触发阈值为 {rule['threshold']} 位。"
                )
                if reached and rule["mode"] == "clarify":
                    clarify = True
                    detail["question"] = "已收到多位报告人的反馈，请核实是否同时受同一故障影响及其影响范围。"
                    reason = f"{count_note} 按多人规则先澄清。修订依据：{skill['correction']}"
                elif reached and rule["mode"] == "individual":
                    reason = f"{count_note} 按多人规则继续逐单处理。修订依据：{skill['correction']}"
                elif not reached:
                    reason = f"{count_note} 继续按示范逐单处理。"
            status = self._replay(
                skill, request, detail, list(dict.fromkeys(_strings({"sources": sources}, "sources"))),
                clarify=clarify,
            )
            conn.execute(
                """INSERT INTO tickets(id, actor, skill_id, request_id, request, service, version, reporter,
                                       match, status, reason, created_at, data)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (ticket_id, actor, skill_id, request["request_id"], _json(request),
                 request["service"].casefold(), request["version"].casefold(), request["reporter"].casefold(),
                 match, status, reason, now, _json(detail)),
            )
            if reached and rule["mode"] == "merge":
                self._merge(conn, skill, params, count_note, now)
            return _ticket(conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone())

    def approve(self, actor: str, ticket_id: str, decision: bool) -> dict:
        if type(decision) is not bool:
            raise TrainingError(422, "请提供批准或拒绝决定。")
        status = "approved" if decision else "rejected"
        with self._connection(write=True) as conn:
            ticket = conn.execute("SELECT * FROM tickets WHERE id = ? AND actor = ?", (ticket_id, actor)).fetchone()
            if not ticket:
                raise TrainingError(404, "未找到可访问的工单。")
            if ticket["status"] == status:
                return _ticket(ticket)
            if ticket["status"] != "pending_approval":
                raise TrainingError(409, "此工单当前无法审批。")
            detail = json.loads(ticket["data"])
            detail.setdefault("step_results", [])
            _record_step(detail, "approve", "经办人已批准。" if decision else "经办人已拒绝。")
            conn.execute("UPDATE tickets SET status = ?, data = ? WHERE id = ?", (status, _json(detail), ticket_id))
            if decision and ticket["event_id"]:
                skill = self._get_skill(conn, actor, ticket["skill_id"])
                if skill["rule"]["notify"]:
                    conn.execute(
                        """INSERT INTO notices VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING""",
                        (uuid4().hex, ticket["event_id"], ticket_id, skill["id"], skill["on_call"],
                         f"{skill['service']} {skill['version']} 的已合并故障事件已通过审批。示范根因：{skill['cause']}。",
                         time.time()),
                    )
            return {**_ticket(ticket), **detail, "status": status}
