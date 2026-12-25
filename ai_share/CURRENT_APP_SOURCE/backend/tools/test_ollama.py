#!/usr/bin/env python3
"""Diagnose local Ollama /api/chat without printing model thinking content."""
from __future__ import annotations
import argparse, json, urllib.request, urllib.error

def post(url, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base-url', default='http://127.0.0.1:11434')
    p.add_argument('--model', default='qwen3.5:9b')
    p.add_argument('--timeout', type=int, default=180)
    args=p.parse_args()
    base=args.base_url.rstrip('/')
    print('OLLAMA BASE:',base)
    # /api/show reveals model metadata/capabilities; avoid printing full model template.
    try:
        show=post(base+'/api/show', {"model":args.model}, args.timeout)
        mi=show.get('model_info') or {}
        caps=show.get('capabilities') or []
        print('SHOW: OK')
        print('CAPABILITIES:', ', '.join(map(str,caps)) if caps else 'not declared in response')
        print('MODEL_INFO_KEYS:', ', '.join(list(mi.keys())[:12]) if mi else 'not present')
    except Exception as exc:
        print('SHOW: FAILED:',type(exc).__name__,str(exc)[:300])
    tests=[
        ('plain', {"model":args.model,"messages":[{"role":"user","content":"Return exactly one JSON object with keys ok and note. Set ok to true and note to hello."}],"stream":False,"options":{"temperature":0,"num_predict":128}}),
        ('json_mode', {"model":args.model,"messages":[{"role":"user","content":"Return a JSON object with boolean ok=true and string note=hello."}],"stream":False,"format":"json","options":{"temperature":0,"num_predict":192}}),
        ('json_schema', {"model":args.model,"messages":[{"role":"system","content":"Return only JSON. No extra text."},{"role":"user","content":"Set ok to true and note to hello."}],"stream":False,"format":{"type":"object","properties":{"ok":{"type":"boolean"},"note":{"type":"string"}},"required":["ok","note"],"additionalProperties":False},"options":{"temperature":0,"num_predict":192}}),
    ]
    for name,body in tests:
        print('\nTEST:',name)
        try:
            data=post(base+'/api/chat',body,args.timeout)
            msg=data.get('message') or {}
            content=msg.get('content') or ''
            try: json.loads(content); json_valid=True
            except Exception: json_valid=False
            print('HTTP: OK')
            print('DONE:',data.get('done'))
            print('DONE_REASON:',data.get('done_reason'))
            print('CONTENT_CHARS:',len(content))
            print('THINKING_CHARS:',len(msg.get('thinking') or ''))
            print('EVAL_COUNT:',data.get('eval_count'))
            print('PROMPT_EVAL_COUNT:',data.get('prompt_eval_count'))
            print('JSON_VALID:',json_valid)
            print('ERROR_FIELD:',str(data.get('error') or '')[:200])
            # Do not print private model reasoning or potentially user-sensitive generations.
        except urllib.error.HTTPError as exc:
            body=exc.read().decode(errors='replace')
            print('HTTP ERROR:',exc.code,body[:500])
        except Exception as exc:
            print('FAILED:',type(exc).__name__,str(exc)[:400])
    # Controlled thinking=false probe (not persisted to .env). If unsupported, server reports it.
    print('\nTEST: think_false_json_schema')
    body={"model":args.model,"messages":[{"role":"system","content":"Return only the required JSON object."},{"role":"user","content":"Set ok to true and note to hello."}],"stream":False,"think":False,"format":{"type":"object","properties":{"ok":{"type":"boolean"},"note":{"type":"string"}},"required":["ok","note"],"additionalProperties":False},"options":{"temperature":0,"num_predict":192}}
    try:
        data=post(base+'/api/chat',body,args.timeout); msg=data.get('message') or {}; content=msg.get('content') or ''
        try: json.loads(content); valid=True
        except Exception: valid=False
        print('HTTP: OK'); print('DONE:',data.get('done')); print('DONE_REASON:',data.get('done_reason')); print('CONTENT_CHARS:',len(content)); print('THINKING_CHARS:',len(msg.get('thinking') or '')); print('EVAL_COUNT:',data.get('eval_count')); print('JSON_VALID:',valid)
    except urllib.error.HTTPError as exc:
        print('HTTP ERROR:',exc.code,exc.read().decode(errors='replace')[:500])
    except Exception as exc:
        print('FAILED:',type(exc).__name__,str(exc)[:400])
    return 0
if __name__=='__main__': raise SystemExit(main())
