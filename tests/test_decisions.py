"""Offline acceptance tests, including real local HTTP and stdio transports."""

import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from consensus import engine, models, sessions
from consensus.demo import demo
from consensus.report import markdown

ROOT = Path(__file__).resolve().parents[1]
CFG = {
    "topic": "Release?",
    "options": ["A", "B"],
    "roles": {"x": "user", "y": "dev"},
    "criteria": {"value": 3, "cost": 1},
    "rounds": 3,
    "evidence": {"s": "source"},
}


def vote(a=4, b=2, **extra):
    return {
        "scores": {"A": {"value": a, "cost": 2}, "B": {"value": b, "cost": 4}},
        "reason": "benefit",
        "challenge": "uncertainty",
        "reply": "check it",
        "next_step": "test",
        "sources": ["s"],
        **extra,
    }


def play(rounds):
    state = engine.start({**CFG, "rounds": max(2, len(rounds))})
    for n, pair in enumerate(rounds, 1):
        for role, entry in zip(CFG["roles"], pair):
            state = engine.submit(state, n, role, entry)
    return engine.public(state)


class DecisionRules(unittest.TestCase):
    def test_invalid_config(self):
        for bad in (
            {"rounds": 0},
            {"criteria": {"x": True}},
            {"options": ["A", "A"]},
            {"roles": {"x": "alone"}},
            {"extra": 0},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                engine.start({**CFG, **bad})

    def test_invalid_submission(self):
        for v in (
            vote(True),
            vote(0),
            vote(6),
            vote(scores={}),
            vote(sources=["unknown"]),
            vote(scores={"A": {}, "B": {}}),
            vote(blocks={"C": "bad"}),
            vote(reply=""),
        ):
            with self.subTest(v=v), self.assertRaises(ValueError):
                engine.ballot(CFG, v, 2)

    def test_blind_first_round(self):
        state = engine.submit(engine.start(CFG), 1, "x", vote(reason="hidden"))
        self.assertNotIn("hidden", json.dumps(engine.public(state)))
        self.assertEqual(engine.task(state, "y")["input"]["previous"], {})
        state = engine.submit(state, 1, "y", vote())
        self.assertEqual(
            engine.task(state, "y")["input"]["previous"]["x"]["reason"], "hidden"
        )
        with self.assertRaises(ValueError):
            engine.submit(state, 1, "x", vote())

    def test_stable_and_sensitive(self):
        result = play([(vote(), vote())] * 2)
        self.assertEqual(result["recommendation"], "A")
        self.assertEqual(result["history"][0]["ranking"][0]["score"], 3.5)
        self.assertEqual(result["history"][0]["sensitivity"], {"value": ["B"]})

    def test_no_false_consensus(self):
        neutral = vote(
            scores={"A": {"value": 3, "cost": 3}, "B": {"value": 3, "cost": 3}}
        )
        for pair, status in [
            ((neutral, neutral), "tie"),
            ((vote(), vote(scores=None)), "insufficient"),
            ((vote(scores=None), vote(scores=None)), "insufficient"),
            ((vote(), vote(blocks={"A": "cost"})), "blocked"),
            ((vote(5, 1), vote(2, 3)), "disputed"),
        ]:
            with self.subTest(status=status):
                r = play([pair] * 2)
                self.assertEqual(r["history"][-1]["outcome"], status)
                self.assertIsNone(r["recommendation"])
                self.assertEqual(r["stop"], "round_limit")

    def test_change_including_abstention(self):
        r = play([(vote(scores=None), vote()), (vote(), vote())])
        self.assertEqual(
            r["changes"],
            [
                {
                    "round": 2,
                    "role": "x",
                    "before": None,
                    "after": ["A"],
                    "reply": "check it",
                }
            ],
        )
        self.assertIn("弃权 → A。check it", markdown({"id": "test", **r}))

    def test_reversal(self):
        r = play([(vote(), vote()), (vote(1, 5), vote(1, 5))])
        self.assertEqual(r["history"][-1]["outcome"], "unstable")
        self.assertIsNone(r["recommendation"])


class Persistence(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env = patch.dict(os.environ, CONSENSUS_HOME=home.name)
        env.start()
        self.addCleanup(env.stop)

    def test_concurrent_roles(self):
        k = sessions.create(CFG)["id"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(sessions.respond, k, 1, role, vote())
                for role in CFG["roles"]
            ]
            for f in futures:
                f.result()
        self.assertEqual(sessions.get(k)["round"], 2)

    def test_duplicate_rejected_after_restart(self):
        k = sessions.create(CFG)["id"]
        sessions.respond(k, 1, "x", vote())
        with self.assertRaises(ValueError):
            sessions.respond(k, 1, "x", vote())
        proc = subprocess.run(
            [sys.executable, "-m", "consensus", "show", k],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(proc.stdout)["waiting"], ["y"])

    def test_human_decision_is_separate(self):
        r = demo()
        self.assertEqual(len(r["history"]), 3)
        self.assertEqual(r["recommendation"], "小范围试用")
        done = sessions.decide(r["id"], "推迟一周", "待回滚测试")
        self.assertEqual(done["recommendation"], r["recommendation"])
        self.assertIn("待回滚测试", markdown(done))
        with self.assertRaises(ValueError):
            sessions.decide(r["id"], None, "again")

    def test_model_failure_budget_resume(self):
        k = sessions.create(CFG)["id"]
        p = {"default": {"model": "local", "base_url": "http://localhost:1212/v1"}}
        with patch.object(
            models, "complete", side_effect=[vote(), TimeoutError()]
        ) as call:
            with self.assertRaises(TimeoutError):
                models.run(k, p, 5)
            self.assertEqual(call.call_count, 2)
        self.assertEqual(sessions.get(k)["waiting"], ["y"])
        with patch.object(models, "complete", return_value=vote()) as call:
            r = models.run(k, p, 1)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(r["round"], 2)
            self.assertEqual(r["pause"], "call_limit")
            self.assertIsNone(sessions.get(k)["stop"])
            self.assertEqual(
                r["history"][0]["coverage"]["models"], {"local": ["x", "y"]}
            )
            self.assertNotIn(
                "model", sessions.pending_task(k, "x")["input"]["previous"]["y"]
            )
            self.assertIn("共用模型名", markdown(r))

    def test_real_local_chat_endpoint(self):
        requests = []

        class FakeModel(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, data["model"]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {"choices": [{"message": {"content": json.dumps(vote())}}]}
                    ).encode()
                )

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), FakeModel) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                p = {
                    r: {
                        "model": r,
                        "base_url": f"http://127.0.0.1:{server.server_port}/v1",
                    }
                    for r in CFG["roles"]
                }
                result = models.run(sessions.create(CFG)["id"], p, 8)
            finally:
                server.shutdown()
        self.assertEqual(requests, [("/v1/chat/completions", r) for r in "xyxy"])
        self.assertEqual(result["stop"], "stable")

    def test_decision_only_mcp(self):
        query = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        res = subprocess.run(
            [sys.executable, "-S", "mcp_server.py", "--decisions-only"],
            cwd=ROOT,
            input=(query + "\n").encode(),
            capture_output=True,
            check=True,
            timeout=10,
        )
        tools = json.loads(res.stdout)["result"]["tools"]
        self.assertEqual(
            {t["name"] for t in tools},
            {
                "start_decision",
                "get_decision_task",
                "submit_decision",
                "get_decision",
                "decision_report",
            },
        )

    def test_mcp_stdio(self):
        with subprocess.Popen(
            [sys.executable, "mcp_server.py"],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as p:
            try:

                def call(name, **args):
                    msg = {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": args},
                    }
                    p.stdin.write(json.dumps(msg).encode() + b"\n")
                    p.stdin.flush()
                    result = json.loads(p.stdout.readline())["result"]
                    self.assertFalse(result.get("isError"), result)
                    return result["content"][0]["text"]

                k = json.loads(call("start_decision", **CFG))["id"]
                for n in [1, 2]:
                    for role in CFG["roles"]:
                        task = json.loads(call("get_decision_task", id=k, role=role))
                        self.assertEqual(task["round"], n)
                        call(
                            "submit_decision", id=k, round=n, role=role, response=vote()
                        )
                self.assertEqual(
                    json.loads(call("get_decision", id=k))["recommendation"], "A"
                )
                self.assertIn("共同建议", call("decision_report", id=k))
            finally:
                p.stdin.close()
                p.wait(timeout=5)
