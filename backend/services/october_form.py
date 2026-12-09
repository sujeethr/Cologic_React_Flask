"""The retired price book form's lists as the user left them, for the agreement import (services/agreement_import.py).

Source: forms/price_book_snapshot.json, written once by the form (open it at localhost:8765, then in the console
`fetch('/snapshot', {method: 'POST', body: JSON.stringify(window.priceBook.edits(undefined, {}))})`): every list's rows as "added"
against an empty base, with item references as {"$item": signature}. Read-only.

Lists used: customers, cities, bases (vehicles / measures), addons, t_items / s_items (transport / storage items),
cust_items (agreement lines per customer + city), bill_lines (tab 9: one line per customer, item and unit price), trips (tab 11:
every trip and charge from the detailed October bills, with its bill line)."""
import json
import os
from functools import lru_cache

SNAPSHOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'forms', 'price_book_snapshot.json'))


def sig_of(it, lst):
    if lst == 't_items':
        return 'T:' + '|'.join(str(it.get(k) or '') for k in ('service', 'vehicle', 'temp', 'mode', 'incl_km', 'incl_hours'))
    return 'S:' + '|'.join(str(it.get(k) or '') for k in ('base', 'temp', 'mode'))


@lru_cache(maxsize=1)
def _load(mtime):
    snap = json.load(open(SNAPSHOT, encoding='utf-8'))
    st = {k: list(v.get('added') or []) for k, v in snap['lists'].items()}
    by_sig = {sig_of(it, lst): it['key'] for lst in ('t_items', 's_items') for it in st.get(lst) or []}

    def fix(r):
        for f, v in list(r.items()):
            if isinstance(v, dict) and '$item' in v:
                r[f] = by_sig.get(v['$item'], v['$item']) if v['$item'] else ''
        return r
    for lst, rows in st.items():
        st[lst] = [fix(r) for r in rows]
    return st


def available():
    return os.path.exists(SNAPSHOT)


def state():
    """The form's lists (cached until the snapshot changes)."""
    return _load(os.path.getmtime(SNAPSHOT))
