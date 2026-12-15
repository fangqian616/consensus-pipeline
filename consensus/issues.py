"""Persistent objections. Only a completed round changes the public ledger."""


def prior(history):
    if not history:
        return []
    last = history[-1]
    if "closed" in last:
        return last["blocks"]
    # In-flight v1 sessions did not record resolutions. Rebuild conservatively.
    active = []
    for rnd in history:
        active, _ = advance(active, rnd["votes"], rnd["number"])
    return active


def validate(active, role, vote, require_sources):
    owned = {item["id"]: item for item in active if item["role"] == role}
    for key in vote["resolutions"]:
        if key not in owned:
            raise ValueError("只能解除本角色此前提出且尚未关闭的异议")
        if owned[key]["option"] in vote["blocks"]:
            raise ValueError("同一方案不能同时提出阻碍和解除异议")
        if require_sources and not vote["sources"]:
            raise ValueError("解除异议须提供已登记的材料编号")


def advance(active, votes, number):
    remaining, closed = [], []
    for issue in active:
        vote = votes[issue["role"]]
        resolution = vote.get("resolutions", {}).get(issue["id"])
        if resolution:
            closed.append(
                {
                    **issue,
                    "resolved": number,
                    "explanation": resolution,
                    "sources": vote["sources"],
                }
            )
        else:
            remaining.append(issue)
    seen = {(i["role"], i["option"], i["reason"]) for i in remaining}
    for role, vote in votes.items():
        for option, why in sorted(vote["blocks"].items()):
            if (role, option, why) not in seen:
                remaining.append(
                    {
                        "id": f"R{number}-{len(remaining) + 1}",
                        "opened": number,
                        "role": role,
                        "option": option,
                        "reason": why,
                    }
                )
    return remaining, closed
