"""Register the external-agent workflow without importing the academic stack."""

import json

from . import sessions
from .report import markdown


def register(add):
    string = {"type": "string", "minLength": 1}
    strings = {"type": "array", "items": string, "uniqueItems": True}
    mapping = {"type": "object", "additionalProperties": string}

    def obj(properties, *required):
        return {
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        }

    spec = obj(
        {
            "topic": string,
            "context": string,
            "options": strings,
            "roles": mapping,
            "criteria": {
                "type": "object",
                "additionalProperties": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 1000,
                },
            },
            "evidence": mapping,
            "require_sources": {"type": "boolean"},
            "weight_pct": {"type": "integer", "minimum": 0, "maximum": 99},
            "rounds": {"type": "integer", "minimum": 2, "maximum": 8},
        },
        "topic",
        "options",
        "criteria",
    )
    scores = {
        "type": "object",
        "additionalProperties": {
            "type": "object",
            "additionalProperties": {"type": "integer", "minimum": 1, "maximum": 5},
        },
    }
    vote = obj(
        {
            "scores": {"anyOf": [scores, {"type": "null"}]},
            "reason": string,
            "challenge": string,
            "reply": {"type": "string"},
            "sources": strings,
            "blocks": mapping,
            "resolutions": mapping,
            "next_step": string,
        },
        "scores",
        "reason",
        "challenge",
        "next_step",
    )

    def tool(name, description, schema, fn):
        async def call(args):
            result = fn(**args)
            return (
                result
                if isinstance(result, str)
                else json.dumps(result, ensure_ascii=False)
            )

        add(name, description, schema, call)

    tool(
        "start_decision",
        "Create a local general decision. Supply 2+ options, positive integer weights "
        "(higher scores are better), optional role-to-brief and evidence-ID-to-text maps. No API calls.",
        spec,
        lambda **cfg: sessions.create(cfg),
    )
    tool(
        "get_decision_task",
        "Get one waiting role's instructions, previous round and answer format. "
        "Give this to an evaluator without showing other current-round replies.",
        obj({"id": string, "role": string}, "id", "role"),
        sessions.pending_task,
    )
    tool(
        "submit_decision",
        "Record one role's assessment. Scores must cover every option and criterion "
        "or be null to abstain. Reply is required after round 1. Blocks persist. Resolve only your own open IDs via resolutions mapping IDs to reasons.",
        obj(
            {
                "id": string,
                "round": {"type": "integer"},
                "role": string,
                "response": vote,
            },
            "id",
            "round",
            "role",
            "response",
        ),
        sessions.respond,
    )
    tool(
        "get_decision",
        "Read a decision by ID, including waiting roles, completed rounds and dissent.",
        obj({"id": string}, "id"),
        sessions.get,
    )
    tool(
        "decision_report",
        "Render completed rounds of a decision in Markdown. No model calls.",
        obj({"id": string}, "id"),
        lambda id: markdown(sessions.get(id)),
    )
