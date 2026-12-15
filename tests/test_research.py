"""Regression cases for the legacy academic workflow. No network access."""

import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import mcp_server
import run_pipeline_v2 as v2
import stance_quant_v2 as stance
from academic.report_generator import ReportGenerator
from academic.search_engine import AcademicSearchEngine, PaperCandidate
from quality_controller import QualityController
from requirement import citation_verifier as cv

TEXT = "实证研究发现工业电价上调后企业用电量下降约3.5%[1]。"


def paper(title, key, level="S"):
    return PaperCandidate(
        title=title,
        doi="10.0000/" + key,
        authors=["Example"],
        journal="Demo",
        year=2024,
        quality_level=level,
        abstract="Industrial electricity consumption and prices. " * 12,
    )


def fake_llm(system, user):
    if "metadata auditor" in system:
        return '{"items":{"1":"yes"}}'
    if "NLI system" in system:
        return '{"label":"entail","confidence":0.9}'
    return json.dumps({"claims": [user]})


class Research(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = paper("Not the target", "a", "U")
        self.b = paper("Electricity demand", "b")
        self.text = TEXT + ReportGenerator._references([self.b], [1])
        for obj, attr, value in [
            (v2.v1, "OUTPUT_DIR", tmp.name),
            (v2.v1, "log", lambda *a: None),
            (cv.ReferenceResolver, "fetch_fulltext", lambda *a: ""),
            (v2, "_verify_llm_raises", fake_llm),
        ]:
            p = patch.object(obj, attr, value)
            p.start()
            self.addCleanup(p.stop)

    def test_qc_protocol(self):
        for result in [
            "Paper 2: Yes — relevant\nPaper 1: No — unrelated",
            "论文1：否\n论文2：是",
        ]:
            q = QualityController(
                lambda *a, answer=result, **kw: answer,
                {"llm_classify_prompt": "classify"},
                str(self.root),
            )
            self.assertEqual(q.llm_classify([self.a, self.b]), ([self.b], [self.a]))
        q.llm_call_fn = lambda *a, **kw: "Paper 1: Yes\nPaper 1: No"
        self.assertEqual(q.llm_classify([self.a, self.b]), ([], []))
        self.assertEqual(len(q.pending_review), 2)

    def test_real_bibliography_not_cache_position(self):
        claims = (
            cv.CitationVerifier()
            .verify(self.text, [self.a.to_dict(), self.b.to_dict()])
            .claim_verifications
        )
        self.assertEqual(claims[0].nli_results[0].ref_doi, self.b.doi)
        with self.assertRaises(ValueError):
            cv.CitationVerifier().verify(self.text, [self.a.to_dict()])
        self.assertFalse(
            cv.CitationVerifier().verify(TEXT, [self.b.to_dict()]).total_claims
        )

    def test_disambiguate_titles(self):
        prefix = "The impact of electricity prices on "
        pair = [paper(prefix + suffix, suffix) for suffix in ("trade", "jobs")]
        self.assertEqual(len(AcademicSearchEngine()._deduplicate(pair)), 2)

    def test_cross_review_and_no_positional_confidence(self):
        writer = ReportGenerator(str(self.root), llm_call_fn=lambda *a, **kw: "")
        with patch.object(writer, "_llm_call_long", return_value="") as llm:
            paths = writer.generate(
                "Demo",
                [self.a],
                [],
                [],
                [],
                consensus_points=["claim"],
                cross_debate_results=[{"result": "STOP_CAUSAL"}],
            )
            self.assertIn("STOP_CAUSAL", llm.call_args.args[1])
        draft = Path(paths["final_report"]).read_text(encoding="utf8")
        self.assertNotIn("置信度：高", draft)
        self.assertIn(self.a.title, draft)

    def test_neutral_fulltext_stays_in_denominator(self):
        claim = cv.AtomicClaim(TEXT, TEXT, [1])
        rows = []
        for label in ("entail", "neutral", "neutral"):
            n = cv.NLIResult(
                TEXT, 1, "Demo", self.b.doi, label=label, evidence="fulltext"
            )
            status, conf = cv.NLIVerifier._aggregate([n])
            rows.append(cv.ClaimVerification(claim, [n], status, conf))
        rep = cv.rederive_report_aggregates(
            cv.CitationVerificationReport(claim_verifications=rows)
        )
        self.assertEqual((rep.needs_fulltext, rep.overall_confidence), (0, 1 / 3))

    def test_separate_fulltext(self):
        old = self.b.abstract
        v2._inject_fulltext_to_papers([self.b], {self.b.doi: "source excerpt " * 300})
        self.assertEqual(old, self.b.abstract)
        self.assertIn("source excerpt", v2._build_papers_summary([self.b]))
        self.assertIn(
            "electricity", cv._passages("x" * 5200 + "electricity", "electricity")
        )

    def test_partial_coverage_not_validated(self):
        body = "\n\n".join(
            str(i) + TEXT for i in range(30)
        ) + ReportGenerator._references([self.b], [1])
        v2._publish_review(body, [self.b])
        ledger = json.loads(
            (self.root / "citation_verification.json").read_text(encoding="utf8")
        )
        self.assertEqual(
            (ledger["checked_contexts"], ledger["total_citations"]), (15, 30)
        )
        self.assertTrue((self.root / "final_report_review.md").exists())
        self.assertFalse((self.root / "final_report_validated.md").exists())

    def test_failure_and_recovery(self):
        v2._publish_review(self.text, [self.b])
        self.assertTrue((self.root / "final_report_validated.md").exists())
        v2._archive_review(str(self.root))
        with (
            patch.object(
                cv.CitationVerifier, "verify", side_effect=RuntimeError("failed")
            ),
            self.assertRaises(RuntimeError),
        ):
            v2._publish_review(self.text, [self.b])
        self.assertFalse((self.root / "final_report_validated.md").exists())
        self.assertTrue(list(self.root.glob("final_report_validated.md.bak_*")))

    def test_no_rank_no_convergence(self):
        tied = {"a": {"x": 3, "y": 3}, "b": {"x": 3, "y": 3}}
        self.assertIsNone(stance.kendall_w(tied, ["x", "y"]))
        self.assertFalse(stance.check_termination([0.0])[0])
        self.assertFalse(stance.check_termination([0.0, None], w=1)[0])

    def test_checkpoint(self):
        cfg = {"departments": {k: {} for k in "abcd"}}
        with patch.object(
            v2, "_debate_department_v2", return_value={"consensus": "sample"}
        ):
            for sl in [(0, 3), (3, None)]:
                v2.phase5_debate_v2(cfg, [], [], str(self.root), dept_slice=sl)
        self.assertEqual(
            v2._load_state(str(self.root))["phase5_depts_completed"], list("abcd")
        )

    def test_bad_resume_exit_code(self):
        proc = subprocess.run(
            [
                sys.executable,
                str(Path(v2.__file__)),
                "--resume",
                "--topic",
                "test",
                "--output-dir",
                str(self.root),
            ],
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)

    def test_mcp_error(self):
        async def check():
            with patch.object(
                mcp_server,
                "_run_v2_pipeline",
                AsyncMock(return_value='{"status":"error","error":"timeout"}'),
            ):
                info = json.loads(
                    await mcp_server._handle_run_full_pipeline({"topic": "offline"})
                )
                job = mcp_server.JOBS[info["job_id"]]
                await job["task"]
                self.assertEqual(job["status"], "error")

        asyncio.run(check())
