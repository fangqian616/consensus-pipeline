"""python -m consensus --help"""

import argparse
import json
import sys
from pathlib import Path

from . import sessions
from .demo import demo
from .report import markdown


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(
        description="多角色决策工作台，默认离线。只有 run 调用模型。"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    web = sub.add_parser("web", help="启动本地工作台")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--open", action="store_true", help="自动打开浏览器")
    sub.add_parser("demo", help="运行离线示例")
    sub.add_parser("list", help="最近的会话")
    sub.add_parser("new", help="从 JSON 建立会话").add_argument("file")
    for name, help_text in (
        ("task", "获取角色任务"),
        ("submit", "从 JSON 提交意见"),
        ("show", "查看公开记录"),
        ("report", "导出 Markdown"),
        ("run", "调用已配置的模型"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("id")
        if name in ("task", "submit"):
            p.add_argument("role")
        if name == "submit":
            p.add_argument("round", type=int)
            p.add_argument("file")
        if name == "run":
            p.add_argument("--profiles", help="本地可信模型路由文件")
            p.add_argument("--max-calls", type=int, required=True, help="本次调用上限")
        if name == "report":
            p.add_argument("--out")
    a = parser.parse_args()
    if a.cmd == "web":
        from .server import serve

        return serve(a.port, open_browser=a.open)
    if a.cmd == "run":
        from .models import run

        result = run(a.id, read(a.profiles) if a.profiles else {}, a.max_calls)
    elif a.cmd == "list":
        result = sessions.recent()
    elif a.cmd == "demo":
        print(markdown(demo()))
        return
    elif a.cmd == "new":
        result = sessions.create(read(a.file))
    elif a.cmd == "task":
        result = sessions.pending_task(a.id, a.role)
    elif a.cmd == "submit":
        result = sessions.respond(a.id, a.round, a.role, read(a.file))
    else:
        result = sessions.get(a.id)
    if a.cmd == "report":
        if a.out:
            with open(a.out, "x", encoding="utf-8") as f:
                f.write(markdown(result))
        else:
            print(markdown(result))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, IndexError) as error:
        sys.exit(f"操作失败，已保存的意见不受影响。{error}")
