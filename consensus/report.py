"""Render the same public decision record used by every client."""

LABELS = {
    "insufficient": "信息不足",
    "tie": "综合评分并列",
    "blocked": "存在执行阻碍",
    "unanimous": "本轮首选一致",
    "disputed": "仍有分歧",
    "fragile": "首选一致，权重敏感",
    "missing_sources": "材料引用不足",
    "unstable": "首选尚未稳定",
}


def _cell(value):
    import html

    return html.escape(str(value)).replace("|", "&#124;").replace("\n", " ")


def diagnostics(rnd):
    """Plain-text explanations shared by the local browser and Markdown."""
    d = rnd.get("checks")
    if not d:
        return
    if rnd["voters"]:

        def group(key):
            return " / ".join(d[key]) or "无唯一胜者"

        yield ("方法分歧　" if d["conflict"] else "方法一致　") + (
            f"均分 {group('mean')} · 中位数 {group('median')} · 排序积分 {group('borda')} · 两两对决 {group('condorcet')}"
        )
        for diff in d.get("disagreements", []):
            yield (
                f"「{diff['criterion']}」上，{'、'.join(diff['for_a'])}更看好「{diff['a']}」，"
                f"{'、'.join(diff['for_b'])}更看好「{diff['b']}」。"
            )
        for role, options in d["leave_one_out"].items():
            yield f"剔除「{role}」后，均分领先者变为 {' / '.join(options)}。"
        if d["stress"]:
            risk = d["stress"][0]
            yield (
                f"首个平局临界点约为 ±{risk['critical_pct']}%。降低「{'、'.join(risk['decrease'])}」并提高「{'、'.join(risk['increase'])}」的权重，"
                f"「{risk['rival']}」的均分可追平「{rnd['leader']}」。"
            )
        if rnd["leader"] and d["weight_pct"]:
            changed = any(r["at_risk"] for r in d["stress"])
            yield (
                f"各权重相对浮动 ±{d['weight_pct']}% 时，均分第一{'可能改变或并列' if changed else '保持不变'}。"
                + (
                    "首选可能变化的评审　" + "、".join(d["fragile_roles"])
                    if d["fragile_roles"]
                    else ""
                )
            )
    cov = rnd["coverage"]
    yield (
        f"引用 {len(cov['used'])} 个材料编号，按文本去重后 {cov['distinct_texts']} 份。"
        + ("未引用材料的评分者　" + "、".join(cov["uncited"]) if cov["uncited"] else "")
    )
    for model, roles in cov["models"].items():
        if len(roles) > 1:
            yield f"「{'、'.join(roles)}」共用模型名 {model}，意见可能相关。"
    for b in rnd["blocks"]:
        yield f"待处理 {b['id']} · {b['role']} · {b['option']}　{b['reason']}"
    for b in rnd["closed"]:
        yield f"已解除 {b['id']} · {b['role']} · {b['option']}　{b['explanation']}"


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
    if view.get("rules_version") == 1:
        lines += ["旧版记录，未按新版规则重算。", ""]
    if view["recommendation"]:
        lines += [
            "**共同建议**　" + _cell(view["recommendation"]),
            "连续两轮全员首选一致，首选方案无待处理的执行阻碍。",
        ]
    elif view["stop"]:
        lines += [
            "**保留决策**　"
            + LABELS[view["history"][-1]["outcome"]]
            + {
                "conditional": "。连续两轮权重敏感，请先确认权重。",
                "stalled": "。连续三轮未有变化，暂停重复评审。",
            }.get(view["stop"], "。已达到轮数上限，交由决策人判断。")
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
        for note in diagnostics(rnd):
            lines.append("- " + _cell(note))
        lines.append("")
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
        checks = rnd.get("checks", {})
        if checks.get("pairs"):
            lines += ["", "两两对决（前者胜、后者胜、平票）", ""]
            for pair in checks["pairs"]:
                lines.append(
                    f"- {_cell(pair['a'])} vs {_cell(pair['b'])}　{pair['left']} / {pair['right']} / {pair['tied']}"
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
