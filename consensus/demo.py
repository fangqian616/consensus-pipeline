"""A reproducible example with a change of mind. No model calls."""

import json
from pathlib import Path

from . import sessions


def example(name="launch"):
    if name not in ("launch", "storyboard"):
        raise ValueError("未知示例")
    return json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "examples"
            / "decisions"
            / (name + ".json")
        ).read_text(encoding="utf-8")
    )


def demo():
    cfg = example()
    view = sessions.create(cfg)
    product = [
        (
            [5, 3, 5],
            [3, 5, 3],
            [2, 5, 1],
            "全量发布能尽快覆盖断网用户。",
            "迁移失败后如何恢复？",
            "",
            "核对断网用户规模。",
        ),
        (
            [5, 1, 5],
            [4, 5, 4],
            [2, 5, 1],
            "先让常断网的用户试用，保留退出路径。",
            "试用者能代表全部用户吗？",
            "接受工程意见，下调全量回滚评分。",
            "邀请不同设备用户试用。",
        ),
        (
            [5, 1, 5],
            [4, 5, 4],
            [2, 5, 1],
            "维持试用，暂缓全量迁移。",
            "小样本可能遗漏低频故障。",
            "按设备分层收集反馈。",
            "一周后复查失败记录。",
        ),
    ]
    for n, first in enumerate(product, 1):
        others = [
            (
                [4, 1, 4],
                [4, 5, 4],
                [2, 5, 1],
                "先限制迁移范围，旧版仍能工作。",
                "退出后文件能否正常打开？",
                "把旧版读回测试列为试用前置检查。",
                "演练备份与读回。",
            ),
            (
                [4, 1, 3],
                [4, 4, 4],
                [2, 5, 1],
                "可退出的试用更方便隔离故障。",
                "试用本身也可能造成数据丢失。",
                "用副本验证读回，首批仅邀请自愿用户。",
                "遇到不可恢复文件即停止扩量。",
            ),
        ]
        for role, (a, b, c, reason, challenge, reply, step) in zip(
            cfg["roles"], [first, *others]
        ):
            scores = {
                o: dict(zip(cfg["criteria"], values))
                for o, values in zip(cfg["options"], [a, b, c])
            }
            view = sessions.respond(
                view["id"],
                n,
                role,
                {
                    "scores": scores,
                    "reason": reason,
                    "challenge": challenge,
                    "reply": reply,
                    "sources": ["E1", "E2"],
                    "next_step": step,
                    "blocks": {"全量发布": "迁移回滚尚未演练"}
                    if role == "工程"
                    else {},
                },
            )
    return view
