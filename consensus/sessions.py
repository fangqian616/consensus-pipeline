"""Local, restartable sessions shared by CLI, web and MCP."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from . import engine


@contextmanager
def _database():
    root = Path(
        os.environ.get("CONSENSUS_HOME")
        or Path(__file__).resolve().parents[1] / ".decision-data"
    )
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(root / "sessions.db", timeout=10)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, data TEXT NOT NULL)"
        )
        yield db


def _load(db, key):
    row = db.execute("SELECT data FROM sessions WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("找不到该决策，请检查会话 ID")
    return json.loads(row[0])


def _view(key, state):
    return {"id": key, **engine.public(state)}


def create(config):
    key, state = uuid4().hex, engine.start(config)
    with _database() as db:
        db.execute(
            "INSERT INTO sessions VALUES (?, ?)",
            (key, json.dumps(state, ensure_ascii=False)),
        )
    return _view(key, state)


def get(id):
    with _database() as db:
        return _view(id, _load(db, id))


def pending_task(id, role):
    with _database() as db:
        return engine.task(_load(db, id), role)


def respond(id, round, role, response):
    return record(id, round, role, response, model=None)


def record(id, round, role, response, *, model):
    with _database() as db:
        db.execute("BEGIN IMMEDIATE")
        state = engine.submit(_load(db, id), round, role, response, model=model)
        db.execute(
            "UPDATE sessions SET data=? WHERE id=?",
            (json.dumps(state, ensure_ascii=False), id),
        )
    return _view(id, state)


def decide(id, option, reason):
    """Record a human choice separately from the model-derived recommendation."""
    from datetime import datetime, timezone

    with _database() as db:
        db.execute("BEGIN IMMEDIATE")
        state = _load(db, id)
        if not state["stop"] or state.get("decision"):
            raise ValueError("只能为已结束且未裁定的会话记录一次决定")
        if option is not None and option not in state["config"]["options"]:
            raise ValueError("未知方案")
        state["decision"] = {
            "option": option,
            "reason": engine.text(reason, "裁定理由"),
            "time": datetime.now(timezone.utc).isoformat(),
        }
        db.execute(
            "UPDATE sessions SET data=? WHERE id=?",
            (json.dumps(state, ensure_ascii=False), id),
        )
    return _view(id, state)


def recent():
    with _database() as db:
        return [
            {"id": key, "topic": topic, "stop": stop}
            for key, topic, stop in db.execute(
                "SELECT id, json_extract(data,'$.config.topic'), json_extract(data,'$.stop') "
                "FROM sessions ORDER BY rowid DESC LIMIT 30"
            )
        ]
