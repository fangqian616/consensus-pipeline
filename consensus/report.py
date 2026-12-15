"""Render the same public decision record used by every client."""

LABELS = {
    "insufficient": "信息不足",
    "tie": "综合评分并列",
    "blocked": "存在执行阻碍",
    "unanimous": "本轮首选一致",
    "disputed": "仍有分歧",
    "unstable": "首选尚未稳定",
}


def _cell(value):
    import html

    return html.escape(str(value)).replace("|", "&#124;").replace("\n", " ")


def markdown(view):
    cfg = view["config"]
    lines = ["# " + _cell(cfg["topic"]), "", _cell(cfg["context"]), ""]
    if view.get("decision"):
        choice = view["decision"]
        lines += [
            "**人工裁定**　" + _cell(choice["option"] or "暂缓"),
            _cell(choice["reason"]),
            "",
        ]
    if view["recommendation"]:
        lines += [
            "**共同建议**　" + _cell(view["recommendation"]),
            "连续两轮全员首选一致，首选方案无待处理的执行阻碍。",
        ]
    elif view["stop"]:
        lines += [
            "**保留决策**　"
            + LABELS[view["history"][-1]["outcome"]]
            + "。已达到轮数上限，交由决策人判断。"
        ]
    else:
        lines += [
            f"进行中，第 {view['round']} 轮等待 "
            + "、".join(map(_cell, view["waiting"]))
        ]
    lines += [
        "",
        "评价标准及权重　"
        + " · ".join(f"{_cell(k)} × {v}" for k, v in cfg["criteria"].items()),
        "",
        (
            "每位评审等权。综合分按各项权重计算，范围 1–5，弃权不计分。首选票只计唯一首选。"
            "角色一致不表示事实已经核实，材料编号仅用于追溯。"
        ),
    ]
    if view.get("changes"):
        lines += ["", "## 首选变化", ""]
        for change in view["changes"]:
            before = " / ".join(change["before"] or ["弃权"])
            after = " / ".join(change["after"] or ["弃权"])
            lines.append(
                f"- 第 {change['round']} 轮 · {_cell(change['role'])}　"
                f"{_cell(before)} → {_cell(after)}。{_cell(change['reply'])}"
            )
    for rnd in reversed(view["history"]):
        lines += ["", f"## 第 {rnd['number']} 轮 · {LABELS[rnd['outcome']]}", ""]
        if rnd["ranking"]:
            lines += [
                "| 方案 | 综合分 | 首选票 | "
                + " | ".join(map(_cell, cfg["criteria"]))
                + " |",
                "|" + "---|" * (3 + len(cfg["criteria"])),
            ]
        for row in rnd["ranking"]:
            lines.append(
                f"| {_cell(row['option'])} | {row['score']} | {row['first']} | "
                + " | ".join(str(row["criteria"][k]) for k in cfg["criteria"])
                + " |"
            )
        for key, alternatives in rnd.get("sensitivity", {}).items():
            lines += [
                "",
                f"去掉「{_cell(key)}」后，得分领先的方案变为 "
                + " / ".join(map(_cell, alternatives)),
            ]
        for role, vote in rnd["votes"].items():
            pref = rnd["preferences"][role]
            lines += [
                "",
                f"### {_cell(role)} · "
                + (" / ".join(map(_cell, pref)) if pref else "弃权"),
                "",
            ]
            for key, title in (
                ("reason", "理由"),
                ("challenge", "质疑"),
                ("reply", "回应"),
                ("next_step", "下一步"),
            ):
                if vote[key]:
                    lines.append(f"- **{title}**　{_cell(vote[key])}")
            for opt, reason in vote["blocks"].items():
                lines.append(f"- **执行阻碍 · {_cell(opt)}**　{_cell(reason)}")
            lines.append(
                "- **材料**　"
                + ("、".join(map(_cell, vote["sources"])) or "未引用提供的材料")
            )
    if cfg["evidence"]:
        lines += ["", "## 提供的材料", ""]
        lines += [f"- **{_cell(k)}**　{_cell(v)}" for k, v in cfg["evidence"].items()]
    lines += ["", f"会话 ID　{view['id']}"]
    return "\n".join(lines) + "\n"
