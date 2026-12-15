"""Deterministic second pass for existing transport, cache and UI fixtures."""
import json
from backend.intelligence import REVIEW


def supported(payload):
    return json.dumps(dict(verdicts=[
        dict(index=claim['index'], verdict='supported') for claim in json.loads(payload)['claims']
    ]))


def scripted(generate):
    def chat(instruction, payload):
        if instruction == REVIEW:
            return supported(payload)
        return generate(instruction, payload)
    return chat
