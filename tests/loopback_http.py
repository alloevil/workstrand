"""OpenAI-compatible streaming transport for the local Hermes fixtures."""
import json
from http.server import BaseHTTPRequestHandler

from backend import memory_engine as mem


class LocalModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != '/v1/chat/completions':
            return self.send_error(404)
        req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        msg = self.respond(req)
        finish='tool_calls' if 'tool_calls' in msg else 'stop'
        def chunk(**kw):
            return mem.wire(dict(id='chatcmpl-test',model='test',created=123,object='chat.completion.chunk' if req.get('stream') else 'chat.completion',choices=[dict(index=0,**kw)]))
        if req.get('stream'):
            body=('data: '+chunk(delta=msg,finish_reason=None)+'\n\ndata: '+chunk(delta={},finish_reason=finish)+'\n\ndata: [DONE]\n\n').encode()
        else:
            body=chunk(message=msg,finish_reason=finish).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream' if req.get('stream') else 'application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
