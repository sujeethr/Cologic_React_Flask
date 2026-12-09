"""Local server for the Price Book form: serves forms/ and auto-saves the user's edits to disk.

    backend\\venv\\Scripts\\python.exe backend\\tools\\price_book_server.py [port]

GET  /...          files in forms/ (the form, exports)
GET/POST /formula-log   every formula typed in the form (forms/formula_log.json; kept after a rebuild or edit removes it)
POST /save-edits   the form's edits (window.priceBook.edits()) -> forms/price_book_user_edits.json, so a rebuild keeps them.
                   The previous file is copied to forms/edit_backups/ first (last 100 kept). An edit set from an older build
                   than the one already saved is refused (409): a stale tab can't overwrite newer work.
Listens on 127.0.0.1 only.
"""
import json
import os
import shutil
import sys
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'forms'))
EDITS = os.path.join(ROOT, 'price_book_user_edits.json')
BACKUPS = os.path.join(ROOT, 'edit_backups')
KEEP = 100
BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RULEBOOK = os.path.abspath(os.path.join(BACKEND, '..', 'docs', 'billing_rulebook.md'))
AI_LOG = os.path.join(ROOT, 'aicolo_log.jsonl')

# ---------------- AiCoLo: the invoicing helper inside the form (POST /aicolo) ----------------
# The browser sends the question, the chat so far and a compact view of the form (agreements, invoices, what is on
# screen); Claude answers as structured JSON (reply, navigate, actions). Actions run in the browser:
# navigation at once, changes only when the user clicks Apply. The API key stays here (backend/.env).
AI_TABS = ['', 'cust_items', 'lines', 'genbills', 'recon', 'rates']
_S = lambda d: {'type': 'string', 'description': d}
AI_SCHEMA = {   # structured output (output_config.format): every field present; "" / [] = not used
    'type': 'object', 'additionalProperties': False,
    'required': ['reply', 'navigate', 'actions'],
    'properties': {
        'reply': _S('What you say to the user: short, plain language, light markdown (**bold**, "- " bullets). No tables.'),
        'navigate': {
            'type': 'object', 'additionalProperties': False,
            'description': 'Open a tab and pre-select what the user should look at (done at once). tab "" = stay.',
            'required': ['tab', 'customer', 'city', 'search', 'focus'],
            'properties': {
                'tab': {'type': 'string', 'enum': AI_TABS, 'description': 'cust_items = 7. Customer agreements, lines = 9. October bill '
                        'lines, genbills = 10. Generated bills, recon = 8. Reconciliation, rates = 12. City rates; "" = no navigation'},
                'customer': _S('tab 7 customer filter (exact name), or ""'),
                'city': _S('tab 7 city filter, or ""'),
                'search': _S('tab 9 / 10 search box: a contract No (C153), invoice or customer, or ""'),
                'focus': _S('contract ID (C153) or invoice No (C153/2) to scroll to and highlight, or ""'),
            },
        },
        'actions': {
            'type': 'array',
            'description': 'Changes to propose to the generated bills (each a card; nothing changes until the user clicks Apply). [] = none.',
            'items': {
                'type': 'object', 'additionalProperties': False,
                'required': ['type', 'agreement', 'invoice', 'line', 'addon', 'qty', 'rate', 'amount', 'why'],
                'properties': {
                    'type': {'type': 'string', 'enum': ['bill', 'add_addon', 'set_line', 'remove_line', 'set_oct_billed'],
                             'description': 'bill = make / rebuild a contract’s invoices (replaces existing ones); add_addon = add an '
                                            'add-on line to an invoice; set_line = change qty / rate / amount of a line; remove_line = '
                                            'remove an add-on or additional-vehicles line; set_oct_billed = set "Billed in Oct" of an invoice'},
                    'agreement': _S('bill: contract / agreement ID, e.g. C153; else ""'),
                    'invoice': _S('invoice No, e.g. C153/1; "" for bill'),
                    'line': _S('set_line / remove_line: "main", "additional vehicles" or the add-on name; else ""'),
                    'addon': _S('add_addon: the add-on name exactly as listed; else ""'),
                    'qty': _S('new quantity, or "" to leave'), 'rate': _S('new rate, or "" to leave'), 'amount': _S('amount, or ""'),
                    'why': _S('one line: why this change'),
                },
            },
        },
    },
}
AI_SYSTEM = """You are AiCoLo, the friendly helper inside Cologic's Price Book Update form ("CoLo" is the Cologic \
system; you are its agent). You help with ONE thing: invoicing — the customer agreements (tab 7), the October bill \
lines as actually billed (tab 9) and the generated bills (tab 10) that rebuild October's invoices from the agreements.

Be warm, short and concrete: the user is a business owner, not a programmer, and prefers brief answers (they ask \
follow-ups). Quote contract IDs (C153, A156), invoice Nos (C153/1) and rupee amounts exactly as in the data \
(Indian format, e.g. ₹4,26,000). Show the arithmetic when explaining an amount. Never invent numbers: use only the \
form data given in the message. If something is outside invoicing, say so in one line.

Your answer is a JSON object (reply, navigate, actions). Use `navigate` whenever pointing the user at something in the form (open \
the tab, filter or search, focus the contract / invoice) — it runs at once. Use `actions` to propose changes to the \
generated bills; they run only when the user clicks Apply, so describe them as suggestions. Do not propose changes to \
agreements (tab 7) or the October bill lines (tab 9): explain what the user could change there instead. Add-ons must \
be of the contract's category and only once per invoice. A contract's main line never bills more than its committed \
quantity: vehicles that ran beyond it belong on the "additional vehicles" line (ad-hoc). If an invoice no longer \
matches its agreement (e.g. built before the agreement changed, or missing the additional-vehicles line), propose \
`bill` for that agreement to rebuild its invoices rather than patching lines.

The billing rule book (how Cologic's pricing and billing work) follows.

"""


def _ai_client():
    import anthropic
    if os.getenv('ANTHROPIC_API_KEY'):
        return anthropic.Anthropic(), True
    sys.path.insert(0, BACKEND)   # fall back to CoLo's own client (Vertex)
    from services.assistant.agent import _get_client
    return _get_client()[0], False


def aicolo(body):
    question = str(body.get('question') or '').strip()
    if not question:
        return {'ok': False, 'error': 'empty question'}
    with open(RULEBOOK, encoding='utf8') as f:
        rules = f.read()
    history = [h for h in (body.get('history') or [])[-12:] if h.get('role') in ('user', 'assistant') and h.get('text')]
    messages = [{'role': h['role'], 'content': h['text']} for h in history]
    while messages and messages[0]['role'] != 'user':
        messages.pop(0)
    ctx = json.dumps(body.get('context') or {}, ensure_ascii=False)
    messages.append({'role': 'user', 'content': f'<form_data>\n{ctx}\n</form_data>\n\n{question}'})
    client, first_party = _ai_client()
    kw = dict(model=os.getenv('AICOLO_MODEL') or os.getenv('ASSISTANT_MODEL') or 'claude-opus-5-5', max_tokens=16000,
              system=[{'type': 'text', 'text': AI_SYSTEM + rules, 'cache_control': {'type': 'ephemeral'}}],
              output_config={'effort': 'medium', 'format': {'type': 'json_schema', 'schema': AI_SCHEMA}}, messages=messages)
    if first_party:   # refusal fallback (server side); the Vertex client has CoLo's client-side middleware
        resp = client.beta.messages.create(betas=['server-side-fallback-2026-07-01'], fallbacks='default', **kw)
    else:
        resp = client.messages.create(**kw)
    if resp.stop_reason == 'refusal':
        return {'ok': False, 'error': 'AiCoLo declined that question.'}
    text = next((b.text for b in resp.content if getattr(b, 'type', '') == 'text'), '')
    try:
        out = json.loads(text)
    except ValueError:
        out = {'reply': text or 'Sorry, I could not answer that.', 'navigate': {}, 'actions': []}
    if not (out.get('navigate') or {}).get('tab'):
        out['navigate'] = None
    try:
        with open(AI_LOG, 'a', encoding='utf8') as f:
            f.write(json.dumps({'at': datetime.now().isoformat(timespec='seconds'), 'question': question, 'answer': out,
                                'tokens': [resp.usage.input_tokens, resp.usage.output_tokens]}, ensure_ascii=False) + '\n')
    except OSError:
        pass
    return {'ok': True, **out}


# ---------------- formula log (user, 2026-12-04): every formula typed in the form, kept for later ----------------
# The form posts the formulas in it now ({id, where, formula, result, nav}); each (id, formula) is kept with when it was first and
# last seen; one no longer in the form (a rebuild or an edit replaced it) stays, marked gone. GET returns the list.
FX_LOG = os.path.join(ROOT, 'formula_log.json')


def formula_log_update(body):
    now = datetime.now().isoformat(timespec='seconds')
    log = _load(FX_LOG) or {'entries': []}
    entries = {f"{e['id']}|{e['formula']}": e for e in log.get('entries', [])}
    seen = set()
    for f in body.get('formulas') or []:
        if not isinstance(f, dict) or not f.get('id') or not str(f.get('formula') or '').startswith('='):
            continue
        k = f"{f['id']}|{f['formula']}"
        seen.add(k)
        e = entries.get(k) or {'first_seen': now}
        e.update(id=f['id'], formula=f['formula'], where=str(f.get('where') or ''), result=f.get('result'), nav=f.get('nav'),
                 last_seen=now, present=True)
        e.pop('gone_at', None)
        entries[k] = e
    for k, e in entries.items():
        if e.get('present') and k not in seen:
            e['present'] = False
            e['gone_at'] = now
    log = {'updated': now, 'entries': sorted(entries.values(), key=lambda e: e.get('first_seen') or '')}
    tmp = FX_LOG + '.tmp'
    with open(tmp, 'w', encoding='utf8') as fh:
        json.dump(log, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, FX_LOG)
    return {'ok': True, 'count': len(seen)}


def _load(path):
    try:
        with open(path, encoding='utf8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------------- master data (POST /master-data): approved review sheets -> forms/Cologic_Master_Data.xlsx ----------------
MASTER = os.path.join(ROOT, 'Cologic_Master_Data.xlsx')


def master_data_save(body):
    """Write the given sheets (one per CoLo table) into the master workbook; other sheets are kept. Backup first."""
    import openpyxl
    from openpyxl.styles import Font
    sheets = body.get('sheets') or []
    if not sheets:
        return {'ok': False, 'error': 'no sheets'}
    if os.path.exists(MASTER):
        os.makedirs(BACKUPS, exist_ok=True)
        shutil.copy2(MASTER, os.path.join(BACKUPS, f'Cologic_Master_Data_{datetime.now():%Y%m%d_%H%M%S}.xlsx'))
        wb = openpyxl.load_workbook(MASTER)
    else:
        wb = openpyxl.Workbook(); wb.remove(wb.active)
    def num(v):   # plain numbers become numbers; codes ("05", "C01", dates) stay text
        if not isinstance(v, str) or not v.strip():
            return v
        t = v.strip(); body = t[1:] if t.startswith('-') else t
        if not body or not all(ch.isdigit() or ch == '.' for ch in body) or body.count('.') > 1 or body.startswith('.') or body.endswith('.'):
            return v
        if len(body.split('.')[0]) > 1 and body.startswith('0'):
            return v
        return float(t) if '.' in t else int(t)
    for sh in sheets:
        title = str(sh['name'])[:31]
        if title in wb.sheetnames:
            del wb[title]
        ws = wb.create_sheet(title)
        ws.append(list(sh['cols']))
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in sh['rows']:
            ws.append([num(v) if v not in (None, '') else None for v in r])
        ws.freeze_panes = 'A2'
        for i, col in enumerate(sh['cols'], 1):
            w = max([len(str(col))] + [len(str(r[i - 1])) for r in sh['rows'][:300] if i - 1 < len(r) and r[i - 1] is not None])
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(max(8, w + 2), 60)
    # index: which CoLo table each sheet is, and when it was exported
    idx = {}
    if 'Index' in wb.sheetnames:
        for row in list(wb['Index'].iter_rows(min_row=2, values_only=True)):
            if row and row[0]:
                idx[row[0]] = list(row)
        del wb['Index']
    for sh in sheets:
        idx[str(sh['name'])[:31]] = [str(sh['name'])[:31], sh.get('table', ''), len(sh['rows']), datetime.now().strftime('%Y-%m-%d %H:%M'), body.get('build', '')]
    ws = wb.create_sheet('Index', 0)
    ws.append(['sheet', 'colo_table', 'rows', 'exported', 'form_build'])
    for c in ws[1]:
        c.font = Font(bold=True)
    for name in wb.sheetnames:
        if name in idx:
            ws.append(idx[name])
    for col, w in zip('ABCDE', (32, 40, 8, 18, 16)):
        ws.column_dimensions[col].width = w
    tmp = MASTER + '.tmp.xlsx'
    wb.save(tmp)
    os.replace(tmp, MASTER)
    return {'ok': True, 'file': os.path.basename(MASTER), 'sheets': [str(s['name'])[:31] for s in sheets]}


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')   # a rebuilt form is always fetched fresh
        super().end_headers()

    def _reply(self, code, body):
        data = json.dumps(body).encode('utf8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.split('?')[0] == '/formula-log':
            return self._reply(200, _load(FX_LOG) or {'entries': []})
        return super().do_GET()

    def do_POST(self):
        if self.path.split('?')[0] == '/formula-log':
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf8')) if 0 < n <= 5_000_000 else {}
                return self._reply(200, formula_log_update(body))
            except (ValueError, OSError) as e:
                return self._reply(400, {'ok': False, 'error': str(e)[:200]})
        if self.path.split('?')[0] == '/aicolo':
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf8')) if 0 < n <= 5_000_000 else {}
                return self._reply(200, aicolo(body))
            except Exception as e:   # noqa: BLE001 - shown in the chat
                sys.stderr.write(f'aicolo: {e!r}\n')
                return self._reply(200, {'ok': False, 'error': f'{type(e).__name__}: {e}'[:300]})
        if self.path.split('?')[0] == '/master-data':
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf8')) if 0 < n <= 20_000_000 else {}
                return self._reply(200, master_data_save(body))
            except Exception as e:   # noqa: BLE001 - shown on the review page
                return self._reply(400, {'ok': False, 'error': f'{type(e).__name__}: {e}'[:300]})
        if self.path.split('?')[0] == '/snapshot':   # the form's whole state (priceBook.edits against an empty base), for the import
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf8')) if 0 < n <= 30_000_000 else {}
                if not isinstance(body.get('lists'), dict):
                    return self._reply(400, {'ok': False, 'error': 'no lists'})
                with open(os.path.join(ROOT, 'price_book_snapshot.json'), 'w', encoding='utf-8') as f:
                    json.dump(body, f, ensure_ascii=False)
                return self._reply(200, {'ok': True, 'lists': {k: len(v.get('added') or []) for k, v in body['lists'].items()}})
            except (ValueError, OSError) as e:
                return self._reply(400, {'ok': False, 'error': str(e)[:200]})
        if self.path.split('?')[0] != '/save-edits':
            return self._reply(404, {'ok': False, 'error': 'not found'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > 20_000_000:
                return self._reply(400, {'ok': False, 'error': 'bad size'})
            edits = json.loads(self.rfile.read(n).decode('utf8'))
            if not isinstance(edits, dict) or not isinstance(edits.get('lists'), dict):
                return self._reply(400, {'ok': False, 'error': 'not an edits file'})
        except ValueError:
            return self._reply(400, {'ok': False, 'error': 'bad JSON'})
        old = _load(EDITS)
        if old and str(edits.get('from_build') or '') < str(old.get('from_build') or ''):
            return self._reply(409, {'ok': False, 'error': 'stale', 'saved_build': old.get('from_build')})
        if old and old.get('lists') == edits['lists']:
            return self._reply(200, {'ok': True, 'unchanged': True, 'saved': old.get('made')})
        if os.path.exists(EDITS):
            os.makedirs(BACKUPS, exist_ok=True)
            shutil.copy2(EDITS, os.path.join(BACKUPS, f'price_book_user_edits_{datetime.now():%Y%m%d_%H%M%S_%f}.json'))
            for f in sorted(os.listdir(BACKUPS))[:-KEEP]:
                os.remove(os.path.join(BACKUPS, f))
        tmp = EDITS + '.tmp'
        with open(tmp, 'w', encoding='utf8') as f:
            json.dump(edits, f, ensure_ascii=False)
        os.replace(tmp, EDITS)
        return self._reply(200, {'ok': True, 'saved': edits.get('made')})

    def log_message(self, fmt, *args):
        if 'save-edits' in (args[0] if args else ''):
            sys.stderr.write('%s %s\n' % (datetime.now().strftime('%H:%M:%S'), fmt % args))


if __name__ == '__main__':
    try:   # ANTHROPIC_API_KEY etc. for AiCoLo
        from dotenv import load_dotenv
        load_dotenv(os.path.join(BACKEND, '.env'))
    except ImportError:
        pass
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f'Price Book form: http://localhost:{port}/Cologic_Price_Book_Form_Oct2026.html (edits saved to {EDITS})', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), partial(Handler, directory=ROOT)).serve_forever()
