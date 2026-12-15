"""Recheck the original draft using the same evidence and output policy as v2."""
import sys, os, json, time

_script_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _script_dir)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import run_pipeline_v2 as v2  # noqa: E402  (import run_pipeline → load_dotenv .env)
import run_pipeline as v1      # noqa: E402


def _find_run_dir():
    base = os.path.join(_script_dir, "v2_run_output")
    if not os.path.isdir(base):
        return None
    cands = []
    for name in os.listdir(base):
        p = os.path.join(base, name)
        if os.path.isdir(p):
            cands.append(p)
    cands.sort(key=os.path.getmtime, reverse=True)
    return cands[0] if cands else None


def _write_progress(stage, done=0, total=0):
    """写进度到项目根目录 reverify_progress.json，供面板轮询显示。"""
    try:
        prog = {"stage": stage, "done": done, "total": total, "updated_at": time.time()}
        path = os.path.join(_script_dir, "reverify_progress.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(prog, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def main():
    run_dir = sys.argv[1] if len(sys.argv) > 1 else None
    if run_dir:
        run_dir = os.path.abspath(run_dir)
    else:
        run_dir = _find_run_dir()
    if not run_dir or not os.path.isdir(run_dir):
        print("[ERROR] 找不到运行目录")
        return 1

    print(f"[reverify77] run_dir = {run_dir}")
    v1.OUTPUT_DIR = run_dir
    from requirement.citation_verifier import set_progress_hook
    config = v2._load_json_file(run_dir, "v2_run_config.json") or {}
    v1.OUTPUT_LANG = config.get("lang", "zh")
    v1.TOPIC = config.get("topic", "")
    _write_progress("starting")
    try:
        papers = v2._report_papers(run_dir)
        if not papers:
            raise ValueError("Missing cached papers")
        with open(os.path.join(run_dir, "final_report.md"), encoding="utf-8") as f:
            report = f.read()
        set_progress_hook(_write_progress)
        v2._archive_review(run_dir)
        v2._publish_review(v1.check_seed_citations(report, papers), papers)
    except Exception as exc:
        _write_progress("error")
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    finally:
        set_progress_hook(None)
    _write_progress("done", 1, 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
