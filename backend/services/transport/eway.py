"""E-way bill: record, generate and verify (docs/transport_decisions.md D12).

Generating or verifying needs a GST Suvidha Provider (GSP) account with API access to the NIC e-way bill system, the
company's GSTIN and an e-way bill API user. None exists yet, so:
  * settings EWAY_PROVIDER ('' = not set up) and EWAY_GSTIN say which provider and GSTIN to use;
  * credentials go in backend/.env (EWAY_API_USER, EWAY_API_PASSWORD, EWAY_CLIENT_ID, EWAY_CLIENT_SECRET), never in the DB;
  * until then generate / verify refuse with a plain message, and the number can be recorded by hand (format checked,
    validity estimated with the rule below).
A provider is added by writing a class with generate(trip, details) and verify(ewb_no) and listing it in PROVIDERS.
"""
import math
import os
import re
from datetime import datetime, timedelta

from services.transport.rules import IST

EWB_RX = re.compile(r'^[0-9]{12}$')


class EwayError(Exception):
    pass


def check_number(n):
    s = re.sub(r'\s', '', str(n or ''))
    if not EWB_RX.match(s):
        raise EwayError(f'"{n}" is not an e-way bill number (12 digits).')
    return s


def validity(generated_at, km, over_dimensional=False):
    """Validity per CGST rule 138(10): 1 day for the first 200 km (20 km over-dimensional cargo) and 1 more day for each
    200 (20) km or part; a day ends at midnight following the 24 hours from generation. Returned as an aware IST datetime."""
    per = 20 if over_dimensional else 200
    days = max(1, math.ceil(float(km or 0) / per))
    start = generated_at.astimezone(IST)
    end_day = (start + timedelta(days=days)).date()
    return datetime(end_day.year, end_day.month, end_day.day, 23, 59, 59, tzinfo=IST)


class NotConfigured:
    name = ''

    def _refuse(self):
        raise EwayError('The e-way bill API is not set up yet (Transport Settings › E-way bill needs a GST provider, our '
                        'GSTIN and API credentials). Record the number from the e-way bill portal meanwhile.')

    def generate(self, trip, details):
        self._refuse()

    def verify(self, ewb_no):
        self._refuse()


PROVIDERS = {'': NotConfigured}


def provider(settings):
    name = (settings.get('EWAY_PROVIDER') or '').strip()
    cls = PROVIDERS.get(name)
    if cls is None:
        raise EwayError(f'E-way bill provider "{name}" is not supported yet.')
    p = cls()
    p.gstin = settings.get('EWAY_GSTIN') or ''
    p.creds = {k: os.environ.get(k) for k in ('EWAY_API_USER', 'EWAY_API_PASSWORD', 'EWAY_CLIENT_ID', 'EWAY_CLIENT_SECRET')}
    return p
