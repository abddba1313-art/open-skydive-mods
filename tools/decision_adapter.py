"""Minimal /v1/decisions adapter for Open Skydive's `decisions` dual-brain provider.

Open Skydive's SKYDIVE_DUAL_DECIDER=decisions expects a Valen-style endpoint:
POST /v1/decisions  {model, input, questions:[{name,type:'choice',instructions,choices:[{value,description}]}]}
  -> {model, answers:[{name,type:'choice',choice,probabilities:[{value,probability}...]}]}

This adapter answers those choice questions with a chat model behind longctx 8082
(default deepseek-flash; set DECISION_MODEL or pass model in the request to use the
local qwen4 model instead). It turns the model's pick+confidence into a valid
probability distribution so Open Skydive's choiceAnswer() accepts it.

Run: python -I -X utf8 decision_adapter.py [port]   (default 8088)
Env: DECISION_ADAPTER_PORT (default 8088), DECISION_UPSTREAM (default http://127.0.0.1:8082/v1/chat/completions),
     DECISION_MODEL (default deepseek-flash)
"""
import json
import os
import re
import sys
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get('DECISION_ADAPTER_PORT', '8088'))
UPSTREAM = os.environ.get('DECISION_UPSTREAM', 'http://127.0.0.1:8082/v1/chat/completions')
DEFAULT_MODEL = os.environ.get('DECISION_MODEL', 'deepseek-flash')
LOG = os.environ.get('DECISION_ADAPTER_LOG', r'D:\OpenSkydive_dl\decision_adapter.log')

SYSTEM = (
    "You are a strict UI-decision classifier for a desktop agent. For every choice question pick exactly one "
    "option value from its choices based on the observation (text and optional screenshot). "
    "Prefer the option that best matches the evidence; choose 'unknown' when the evidence is insufficient. "
    "Never invent option values. For a bbox question, return a normalized bounding box [x1,y1,x2,y2] in 0..1 "
    "of the image, its centre point [x,y] in 0..1, and a confidence 0..1. "
    "Answer with ONLY a JSON object: "
    "{\"answers\":[{\"name\":\"<name>\",\"type\":\"choice\",\"choice\":\"<value>\",\"confidence\":0.0-1.0}]} "
    "or for bbox: {\"name\":\"<name>\",\"type\":\"bbox\",\"bbox\":[x1,y1,x2,y2],\"point\":[x,y],\"confidence\":0.0-1.0}"
)


def log(msg):
    try:
        with open(LOG, 'a', encoding='utf-8') as fh:
            fh.write(time.strftime('%H:%M:%S ') + msg + '\n')
    except OSError:
        pass


def extract_text_image(payload_input):
    """Return (text, image_url_or_None) from the decisions-protocol input."""
    text = ''
    image = None
    if isinstance(payload_input, str):
        text = payload_input
    elif isinstance(payload_input, list):
        for turn in payload_input:
            if not isinstance(turn, dict):
                continue
            content = turn.get('content')
            if isinstance(content, str):
                text += content
                continue
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get('type') == 'input_text' and part.get('text'):
                    text += str(part['text'])
                elif part.get('type') == 'input_image' and part.get('image_url') and image is None:
                    iu = part['image_url']
                    image = iu if isinstance(iu, str) else iu.get('url')
    return text, image


def build_user_content(text, image, questions):
    obs = {
        'observation': text[:12000],
        'questions': [
            {
                'name': q.get('name'),
                'instructions': q.get('instructions'),
                'choices': [{'value': c.get('value'), 'description': c.get('description')}
                            for c in (q.get('choices') or [])],
            }
            for q in questions if isinstance(q, dict)
        ],
    }
    content = [{'type': 'text', 'text': json.dumps(obs, ensure_ascii=False)}]
    if image:
        content.append({'type': 'image_url', 'image_url': {'url': image}})
    return content


def call_model(model, text, image, questions):
    body = {
        'model': model,
        'temperature': 0,
        'max_tokens': 400,
        'stream': False,
        'messages': [
            {'role': 'system', 'content': SYSTEM},
            {'role': 'user', 'content': build_user_content(text, image, questions)},
        ],
    }
    # Local thinking models (qwen4 nocvec via Strata 8080) would blow the 2.2 s
    # decision timeout; turn thinking off for non-deepseek models.
    if not str(model).lower().startswith('deepseek'):
        body['chat_template_kwargs'] = {'enable_thinking': False}
    req = urllib.request.Request(UPSTREAM, data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer 1'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    msg = ((data.get('choices') or [{}])[0].get('message') or {})
    return msg.get('content') or ''


def parse_json_object(content):
    s = content.strip()
    s = re.sub(r'^```(?:json)?\s*', '', s)
    s = re.sub(r'\s*```$', '', s)
    try:
        return json.loads(s)
    except Exception:
        pass
    m = re.search(r'\{.*\}', s, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def make_answers(questions, parsed):
    by_name = {}
    for a in (parsed or {}).get('answers', []) if isinstance(parsed, dict) else []:
        if isinstance(a, dict) and isinstance(a.get('name'), str):
            by_name[a['name']] = a
    answers = []
    for q in questions:
        if not isinstance(q, dict):
            continue
        name = q.get('name')
        if q.get('type') == 'bbox':
            got = by_name.get(name) or {}
            bbox, point, conf = got.get('bbox'), got.get('point'), got.get('confidence')
            try:
                bbox = [float(v) for v in bbox]
                point = [float(v) for v in point]
                conf = float(conf) if conf is not None else 0.7
            except (TypeError, ValueError):
                continue
            if len(bbox) == 4 and len(point) == 2 and all(0.0 <= v <= 1.0 for v in bbox + point)                     and bbox[2] > bbox[0] and bbox[3] > bbox[1]                     and bbox[0] <= point[0] <= bbox[2] and bbox[1] <= point[1] <= bbox[3]:
                answers.append({'name': name, 'type': 'bbox', 'bbox': bbox, 'point': point,
                                'confidence': max(0.0, min(1.0, conf))})
            continue
        if q.get('type') != 'choice':
            continue
        values = [c.get('value') for c in (q.get('choices') or []) if isinstance(c, dict)]
        values = [v for v in values if isinstance(v, str) and v]
        if not name or len(values) < 2:
            continue
        got = by_name.get(name) or {}
        choice = got.get('choice')
        if isinstance(choice, str):
            choice = choice.strip()
            if choice not in values:
                low = {v.lower(): v for v in values}
                choice = low.get(choice.lower())
        if choice not in values:
            choice = 'unknown' if 'unknown' in values else None
        if choice is None:
            continue
        conf = got.get('confidence')
        try:
            conf = float(conf)
        except (TypeError, ValueError):
            conf = 0.85
        conf = max(0.55, min(0.99, conf))
        n = len(values)
        rest = round((1.0 - conf) / (n - 1), 4) if n > 1 else 0.0
        probs = []
        for v in values:
            probs.append({'value': v, 'probability': round(conf, 4) if v == choice else rest})
        total = sum(p['probability'] for p in probs)
        if abs(total - 1.0) > 0.0009:
            # absorb rounding drift into the chosen value
            for p in probs:
                if p['value'] == choice:
                    p['probability'] = round(p['probability'] + (1.0 - total), 4)
        answers.append({'name': name, 'type': 'choice', 'choice': choice, 'probabilities': probs})
    return answers


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.rstrip('/') in ('', '/health', '/v1/models'):
            self._send(200, {'ok': True, 'upstream': UPSTREAM, 'default_model': DEFAULT_MODEL})
        else:
            self._send(404, {'error': 'not found'})

    def do_POST(self):
        if not self.path.rstrip('/').endswith('/decisions'):
            self._send(404, {'error': 'not found'})
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            model = str(body.get('model') or '').strip() or DEFAULT_MODEL
            questions = body.get('questions') or []
            text, image = extract_text_image(body.get('input'))
            t0 = time.time()
            content = call_model(model, text, image, questions)
            parsed = parse_json_object(content)
            answers = make_answers(questions, parsed)
            qtypes = ','.join(f"{q.get('name')}:{q.get('type')}" for q in questions if isinstance(q, dict))
            chosen = ','.join(str(a.get('choice', a.get('type'))) for a in answers)
            log(f'model={model} q={len(questions)}[{qtypes}] image={bool(image)} -> answers={len(answers)} [{chosen}] '
                f'{int((time.time()-t0)*1000)}ms' + ('' if answers else ' content=' + content[:200].replace(chr(10), ' ')))
            self._send(200, {'model': model, 'answers': answers, 'usage': None})
        except Exception as exc:
            log(f'ERROR {type(exc).__name__}: {exc}')
            self._send(502, {'error': str(exc)[:300]})


if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    print(f'decision adapter on 127.0.0.1:{PORT} -> {UPSTREAM} (default model {DEFAULT_MODEL})', flush=True)
    srv.serve_forever()
