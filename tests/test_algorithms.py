"""Counterexamples, deterministic reference calculations and cross-round invariants."""

import itertools
import json
import random
import unittest

from consensus import engine
from consensus.report import markdown


def new(n=3, options="AB", weights=(1,), **kwargs):
    return engine.start(
        dict(
            topic="决策",
            roles={str(i): "评审" for i in range(n)},
            options=list(options),
            criteria=dict(zip("xyzw", weights)),
            rounds=6,
            evidence={"e": "结果 1", "copy": "结果   1"},
            **kwargs,
        )
    )


def reply(rows=((4,), (3,)), **kwargs):
    return {
        "reason": "依据",
        "challenge": "反例",
        "reply": "答复",
        "next_step": "复查",
        "scores": {o: dict(zip("xyzw", row)) for o, row in zip("ABC", rows)},
        **kwargs,
    }


def advance(s, *votes):
    for i, v in enumerate(votes):
        s = engine.submit(s, len(s["history"]) + 1, str(i), v)
    return s


def uniform(s, v):
    return advance(s, *[v] * len(s["config"]["roles"]))


class Ranking(unittest.TestCase):
    def test_outlier_changes_mean_but_not_majority(self):
        for a, b, leader in [(1, 5, "B"), (3, 4, "A")]:
            s = advance(new(), reply(), reply(), reply([[a], [b]]))
            r = s["history"][0]
            self.assertEqual(r["outcome"], "disputed")
            c = r["checks"]
            self.assertEqual(c["mean"], [leader])
            self.assertTrue(
                all(c[k] == ["A"] for k in ["median", "borda", "condorcet"])
            )
            self.assertEqual(c["conflict"], leader == "B")
            if leader == "B":
                self.assertEqual(c["leave_one_out"], {"2": ["A"]})
                self.assertIn("方法分歧", markdown({"id": "test", **engine.public(s)}))

    def test_targeted_challenge(self):
        s = advance(new(), reply(), reply(), reply([[1], [5]]))
        focus = engine.task(s, "2")["input"]["focus"]
        self.assertIn("回应0、1", focus[0])
        self.assertIn("「x」", focus[0])
        self.assertFalse(
            uniform(new(), reply())["history"][0]["checks"]["disagreements"]
        )

    def test_cycle(self):
        s = advance(
            new(options="ABC"),
            *[reply([[a], [b], [c]]) for a, b, c in [(5, 3, 1), (1, 5, 3), (3, 1, 5)]],
        )
        d = s["history"][0]["checks"]
        self.assertEqual(d["condorcet"], [])
        self.assertEqual(d["borda"], list("ABC"))
        self.assertFalse(engine.public(s)["recommendation"])

    def test_tied_ranks_and_abstentions(self):
        s = advance(
            new(options="ABC"),
            reply([[5], [5], [1]]),
            reply([[1], [5], [2]]),
            reply(scores=None),
        )
        d = s["history"][0]["checks"]
        self.assertEqual(d["borda_points"], {"A": 1.5, "B": 3.5, "C": 1.0})
        self.assertEqual(d["pairs"][0]["tied"], 1)
        self.assertEqual(d["condorcet"], ["B"])
        self.assertEqual(s["history"][0]["outcome"], "insufficient")

    def test_boundary_and_reversal(self):
        vote = reply([[5, 3], [3, 5]])
        for x, p, leader, stop in [
            (51, 2, "A", "conditional"),
            (51, 1, "A", "stable"),
            (50, 10, None, None),
            (49, 10, "B", "conditional"),
        ]:
            s = uniform(uniform(new(weights=(x, 100 - x), weight_pct=p), vote), vote)
            self.assertEqual(s["stop"], stop)
            self.assertEqual(s["history"][-1]["leader"], leader)
            if leader:
                self.assertEqual(
                    s["history"][-1]["checks"]["stress"][0]["critical_pct"], 2
                )
            self.assertEqual(
                engine.public(s)["recommendation"], leader if stop == "stable" else None
            )

    def test_individual_weight_risk(self):
        s = advance(
            new(weights=(51, 49)),
            reply([[5, 3], [3, 5]]),
            *[reply([[5, 5], [1, 1]])] * 2,
        )
        r = s["history"][0]
        self.assertEqual(r["checks"]["stress"], [])
        self.assertEqual(r["checks"]["fragile_roles"], ["0"])
        self.assertEqual(r["outcome"], "fragile")

    def test_stress_matches_all_box_corners(self):
        rng = random.Random(20261215)
        for _ in range(200):
            w = [rng.randint(1, 10) for _ in range(4)]
            pct = rng.randrange(100)
            votes = [
                reply([[rng.randint(1, 5) for _ in w] for _ in range(3)])
                for _ in range(3)
            ]
            r = advance(new(options="ABC", weights=w, weight_pct=pct), *votes)[
                "history"
            ][0]
            if not r["leader"]:
                continue
            for i, subset in enumerate([votes, *[[v] for v in votes]]):
                if i and r["preferences"][str(i - 1)] != [r["leader"]]:
                    continue
                risks = set()
                for signs in itertools.product((-1, 1), repeat=4):
                    values = {
                        o: sum(
                            weight * (100 + sign * pct) * v["scores"][o][key]
                            for key, weight, sign in zip("xyzw", w, signs)
                            for v in subset
                        )
                        for o in "ABC"
                    }
                    risks.update(
                        o
                        for o in "ABC"
                        if o != r["leader"] and values[o] >= values[r["leader"]]
                    )
                if i:
                    self.assertEqual(
                        bool(risks), str(i - 1) in r["checks"]["fragile_roles"]
                    )
                else:
                    self.assertEqual(
                        risks,
                        {x["rival"] for x in r["checks"]["stress"] if x["at_risk"]},
                    )

    def test_policy_fields(self):
        for k, v in [
            ("weight_pct", True),
            ("weight_pct", 100),
            ("weight_pct", -1),
            ("require_sources", "no"),
        ]:
            with self.assertRaises(ValueError):
                new(**{k: v})


class Deliberation(unittest.TestCase):
    def test_no_silent_drop_or_duplicate(self):
        first = reply(blocks={"A": "没测试"})
        s = advance(new(2), first, reply())
        s = advance(s, first, reply())
        s = uniform(json.loads(json.dumps(s)), reply())
        self.assertEqual(len(engine.public(s)["open_issues"]), 1)
        self.assertEqual(s["history"][-1]["outcome"], "blocked")
        self.assertIn("没测试", str(engine.task(s, "1")["input"]["focus"]))
        self.assertIsNone(engine.public(s)["recommendation"])

    def test_resolution_authorization_and_blinding(self):
        s = advance(new(2), reply(blocks={"A": "没测试"}), reply())
        key = engine.public(s)["open_issues"][0]["id"]
        answer = reply(resolutions={key: "执行完毕"})
        for role, v in [
            ("1", answer),
            ("0", reply(resolutions={"bad": "ok"})),
            ("0", reply(resolutions={key: "   "})),
            ("0", {**answer, "blocks": {"A": "新风险"}}),
        ]:
            with self.assertRaises(ValueError):
                engine.submit(s, 2, role, v)
        partial = engine.submit(s, 2, "0", answer)
        self.assertNotIn("执行完毕", str(engine.task(partial, "1")))
        self.assertTrue(engine.public(partial)["open_issues"])
        s = engine.submit(partial, 2, "1", reply())
        self.assertFalse(engine.public(s)["open_issues"])
        self.assertEqual(s["history"][-1]["closed"][0]["id"], key)
        self.assertFalse(s["stop"])
        with self.assertRaises(ValueError):
            engine.submit(s, 3, "0", answer)
        self.assertEqual(uniform(s, reply())["stop"], "stable")

    def test_legacy_recovery(self):
        s = advance(new(2), reply(blocks={"A": "遗留问题"}), reply())
        old = s["history"][0]
        for k in ("checks", "coverage", "closed"):
            old.pop(k)
        old["blocks"] = [{"option": "A", "role": "0", "reason": "遗留问题"}]
        self.assertEqual(engine.public(s)["rules_version"], 1)
        self.assertEqual(uniform(s, reply())["history"][-1]["outcome"], "blocked")

    def test_citation_mode(self):
        s = advance(new(2, require_sources=True), reply(sources=["e"]), reply())
        self.assertEqual(s["history"][0]["outcome"], "missing_sources")
        s = advance(s, reply(sources=["copy"]), reply(sources=["e"]))
        self.assertEqual(s["history"][-1]["coverage"]["distinct_texts"], 1)
        self.assertFalse(s["stop"])
        self.assertEqual(uniform(s, reply(sources=["e"]))["stop"], "stable")

    def test_resolution_requires_sources_if_enabled(self):
        s = uniform(new(2, require_sources=True), reply(blocks={"A": "风险"}))
        with self.assertRaises(ValueError):
            engine.submit(s, 2, "0", reply(resolutions={"R1-1": "解决"}))

    def test_no_progress(self):
        s = new(2)
        for _ in range(4):
            s = advance(s, reply(), reply([[2], [4]]))
        self.assertEqual(s["stop"], "stalled")
        self.assertFalse(engine.public(s)["recommendation"])

    def test_new_arguments_prevent_stall(self):
        s = new(2)
        for n in range(4):
            s = advance(s, reply(reason=str(n)), reply([[2], [4]]))
        self.assertFalse(s["stop"])
