"""Opt-in CLI adapter for chat completions. No keys or endpoints in session data."""

import json
import os
import urllib.request
from urllib.parse import urlsplit

from . import sessions


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _profile(role, profiles):
    p = profiles.get(role, profiles.get("default", {}))
    if not isinstance(p, dict) or set(p) - {"base_url", "model", "key_env"}:
        raise ValueError(f"{role} 的配置只允许 base_url、model、key_env")
    if any(not isinstance(v, str) or not v.strip() for v in p.values()):
        raise ValueError(f"{role} 的模型设置需要非空字符串")
    base = p.get(
        "base_url", os.getenv("CONSENSUS_BASE_URL", "https://api.deepseek.com/v1")
    ).rstrip("/")
    model = (
        p.get("model") or os.getenv("CONSENSUS_MODEL") or os.getenv("DEEPSEEK_MODEL")
    )
    url = urlsplit(base)
    if (
        not model
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
    ):
        raise ValueError("请配置模型名和有效的服务地址")
    local = url.hostname in ("localhost", "127.0.0.1", "::1")
    if url.scheme != "https" and not (local and url.scheme == "http"):
        raise ValueError("远程模型需要 HTTPS")
    key_env = p.get(
        "key_env",
        "DEEPSEEK_API_KEY"
        if url.hostname == "api.deepseek.com"
        else "CONSENSUS_API_KEY",
    )
    key = os.getenv(key_env)
    if not key and not local:
        raise ValueError(f"未设置 {key_env}")
    return base + "/chat/completions", model, key


def complete(task, profile, timeout=120):
    url, model, key = profile
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": task["system"]},
            {"role": "user", "content": json.dumps(task["input"], ensure_ascii=False)},
        ],
        "max_tokens": 2000,
    }
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as res:
        message = json.load(res)["choices"][0]["message"]["content"].strip()
    if message.startswith("```") and message.endswith("```"):
        message = message.split("\n", 1)[-1][:-3]
    return json.loads(message)


def run(id, profiles, budget):
    if type(budget) is not int or budget < 1:
        raise ValueError("请指定本次允许的最大 API 调用次数")
    view = sessions.get(id)
    if view["stop"]:
        return view
    if not isinstance(profiles, dict) or set(profiles) - set(
        view["config"]["roles"]
    ) - {"default"}:
        raise ValueError("模型配置包含未知角色")
    routes = {role: _profile(role, profiles) for role in view["config"]["roles"]}
    for _ in range(budget):
        role = view["waiting"][0]
        task = sessions.pending_task(id, role)
        reply = complete(task, routes[role])
        view = sessions.record(id, task["round"], role, reply, model=routes[role][1])
        if view["stop"]:
            break
    if not view["stop"]:
        return {**view, "pause": "call_limit"}
    return view
