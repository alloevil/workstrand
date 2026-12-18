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


def reader(server, instruction, payload, schemas, invoke):
    """Offline fixture. Select scoped records through the real tool callbacks."""
    if 'question' in payload:
        rows=invoke('look_up',dict(query=payload['question']))
        if not rows:
            rows=invoke('tasks',{})
        payload=dict(payload,records=rows+payload['records'])
    return server.chat(instruction,json.dumps(payload,ensure_ascii=False))


def loopback(server,instruction,payload,schemas,invoke):
    """Exercise the actual evaluator budget gateway with synthetic chat completions."""
    from http.client import HTTPConnection
    from urllib.parse import urlsplit
    url = urlsplit(server.opt('MODEL_URL'))
    assert url.hostname=='127.0.0.1' and not schemas
    conn=HTTPConnection(url.hostname,url.port,timeout=10)
    try:
        body=json.dumps(dict(model=server.opt('MODEL_NAME'),messages=[
            dict(role='system',content=instruction),dict(role='user',content=payload)]))
        conn.request('POST',url.path,body,{'Authorization':'Bearer '+server.opt('MODEL_KEY')})
        return json.load(conn.getresponse())['choices'][0]['message']['content']
    finally:
        conn.close()
