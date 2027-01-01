import json, time, re, threading
from pathlib import Path
from mitmproxy import http

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
LOCK = threading.Lock()
SENSITIVE = re.compile(r'(device|iid|install|openudid|cdid|token|session|passport|sig|signature)', re.I)

def clean_query(q):
    out = {}
    for k, v in q.items():
        out[k] = '<redacted>' if SENSITIVE.search(k) else v
    return out

class Capture:
    def __init__(self):
        self.pending = {}
    def _target(self, flow):
        host = flow.request.pretty_host
        if 'fqnovel.com' not in host and 'snssdk.com' not in host:
            return False
        path = flow.request.path.split('?')[0]
        if not path.startswith(('/reading/', '/novel/', '/api/', '/author/', '/user/', '/ugc/')):
            return False
        return True
    def request(self, flow):
        if not self._target(flow):
            return
        self.pending[id(flow)] = {
            'ts': time.strftime('%Y-%m-%d %H:%M:%S'),
            'method': flow.request.method,
            'host': flow.request.pretty_host,
            'path': flow.request.path.split('?')[0],
            'query': clean_query(flow.request.query),
            'req_headers': {k: v for k, v in flow.request.headers.items() if k.lower() in ('user-agent','content-type','accept-encoding')},
            'signed': [h for h in ('x-argus','x-ladon','x-gorgon','x-khronos') if h in flow.request.headers],
            'req_body_len': len(flow.request.content or b''),
        }
        if flow.request.content and len(flow.request.content) <= 20000:
            try:
                self.pending[id(flow)]['req_body'] = flow.request.get_text(strict=False)
            except Exception:
                pass
    def response(self, flow):
        rec = self.pending.pop(id(flow), None)
        if not rec:
            return
        ct = (flow.response.headers.get('content-type') or '').lower()
        rec['status'] = flow.response.status_code
        rec['content_type'] = ct
        rec['resp_len'] = len(flow.response.content or b'')
        if 'json' in ct or 'text' in ct:
            try:
                body = flow.response.content.decode('utf-8', errors='replace')
            except Exception:
                body = ''
            rec['resp_body'] = body[:2000000]
        with LOCK:
            with open(LOG, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False, separators=(',', ':')) + '\n')
                f.flush()
    def error(self, flow):
        rec = self.pending.pop(id(flow), None)
        if rec:
            rec['error'] = str(flow.error)
            with LOCK:
                with open(LOG, 'a', encoding='utf-8') as f:
                    f.write(json.dumps(rec, ensure_ascii=False, separators=(',', ':')) + '\n')
                    f.flush()

addons = [Capture()]
