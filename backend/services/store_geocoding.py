"""Find store coordinates, best source first.

1. **invoice**: the ship-to / buyer address read from the store's own invoices (order
   attachments, fetched from live's content store via ``services.live_content``) by Gemini,
   then geocoded with the Google Geocoding API.
2. **address**: ``stores.address`` (+ locality, city) geocoded.
3. **places**: Google Places text search on the store name + locality; accepted only when the
   name is similar and the place is near the locality.
4. **locality**: the centre of the store's locality (approximate).

Each result has a confidence (high / medium / low) from Google's precision; results more than
``MAX_CITY_KM`` from the store's city are kept as ``out_of_city`` (e.g. billing addresses of
B2B customers in another state) and are not used as coordinates.

Results are stored in the local-only table ``inventory.store_geocodes`` and copied into
``inventory.stores.latitude/longitude/google_place_id`` (Total Sync overwrites those from live;
``apply_to_stores`` copies them back).
"""
import json
import logging
import math
import os
import re
import time
from difflib import SequenceMatcher

import requests

from services import live_content

logger = logging.getLogger(__name__)

MAX_CITY_KM = 75          # Mumbai metro reaches Panvel/Bhiwandi, Delhi reaches Gurugram/Noida
PLACES_NEAR_LOCALITY_KM = 3.0
FAR_FROM_LOCALITY_KM = 15     # a result this far from the store's own locality is not trusted
INVOICE_FILES_PER_STORE = 3
USABLE = ('high', 'medium', 'low')

INVOICE_PROMPT = """This is an invoice / delivery document for goods delivered to a store in India.
Our store is called "{store}". Read the address blocks for the receiving party:
- "ship_to": the "Ship To" / "Deliver To" / "Consignee" / "Delivery Address" block,
- "bill_to": the "Bill To" / "Buyer" / "Billed To" block.
Never use the seller / biller / supplier / "From" address.

Reply with JSON only:
{{"ship_to": {{"name": "...", "address": "street address on one line, no phone numbers or GSTIN",
              "locality": "...", "city": "...", "pincode": "6 digits or empty"}},
  "bill_to": {{same fields}}}}
Use null for a block that is not on the document."""


def _clean_block(b):
    if not isinstance(b, dict) or not (b.get('address') or '').strip():
        return None
    return {k: (str(b.get(k) or '').strip()) for k in ('name', 'address', 'locality', 'city', 'pincode')}


def _km(lat1, lng1, lat2, lng2):
    p = math.pi / 180
    h = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lng2 - lng1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def city_label(city_name):
    """'MumbaiB2B' -> 'Mumbai'; None -> ''."""
    return re.sub(r'B2B$', '', (city_name or '').strip(), flags=re.I).strip()


def clean_name(name):
    n = re.sub(r'[\[\]()]', ' ', name or '')
    n = re.sub(r'(?i)\b(billing|shipping|individual|pvt|private|ltd|limited|llp)\b\.?', ' ', n)
    return re.sub(r'[\s\-_,.]+', ' ', n).strip()


class StoreGeocoder:
    def __init__(self, use_invoices=True, use_places=True):
        self.key = os.getenv('GOOGLE_MAPS_API_KEY')
        if not self.key:
            raise RuntimeError('GOOGLE_MAPS_API_KEY is not set in backend/.env')
        self.use_invoices = use_invoices
        self.use_places = use_places
        self._centres = {}
        self._vertex = None
        self.calls = {'geocode': 0, 'places': 0, 'gemini': 0, 'live_files': 0}

    # ---------------------------------------------------------------- Google APIs
    def geocode(self, query):
        """First Geocoding API result, or None."""
        for attempt in range(3):
            self.calls['geocode'] += 1
            try:
                r = requests.get('https://maps.googleapis.com/maps/api/geocode/json',
                                 params={'address': query, 'components': 'country:IN',
                                         'region': 'in', 'key': self.key}, timeout=15).json()
            except requests.RequestException as e:
                logger.warning(f'Geocode request failed ({e}); retrying')
                time.sleep(2 ** attempt)
                continue
            if r.get('status') == 'OVER_QUERY_LIMIT':
                time.sleep(5 * (attempt + 1))
                continue
            if r.get('status') != 'OK' or not r.get('results'):
                return None
            g = r['results'][0]
            loc = g['geometry']['location']
            return {'lat': loc['lat'], 'lng': loc['lng'], 'location_type': g['geometry']['location_type'],
                    'formatted_address': g.get('formatted_address'), 'place_id': g.get('place_id'),
                    'types': g.get('types', []), 'partial_match': bool(g.get('partial_match'))}
        return None

    def places_search(self, query, centre):
        self.calls['places'] += 1
        body = {'textQuery': query, 'regionCode': 'IN', 'maxResultCount': 1}
        if centre:
            body['locationBias'] = {'circle': {'center': {'latitude': centre['lat'], 'longitude': centre['lng']},
                                               'radius': 40000.0}}
        try:
            r = requests.post('https://places.googleapis.com/v1/places:searchText', json=body, timeout=15,
                              headers={'X-Goog-Api-Key': self.key,
                                       'X-Goog-FieldMask': 'places.id,places.displayName,places.formattedAddress,places.location'})
        except requests.RequestException as e:
            logger.warning(f'Places request failed: {e}')
            return None
        if r.status_code != 200:
            logger.warning(f'Places search HTTP {r.status_code}: {r.text[:200]}')
            return None
        places = r.json().get('places') or []
        if not places:
            return None
        p = places[0]
        return {'lat': p['location']['latitude'], 'lng': p['location']['longitude'],
                'name': p.get('displayName', {}).get('text', ''),
                'formatted_address': p.get('formattedAddress'), 'place_id': p.get('id')}

    def network_centres(self, cur):
        """Centres of every Cologic city (a store billed under one city may sit in another)."""
        if not hasattr(self, '_network'):
            cur.execute('SELECT DISTINCT city_name FROM inventory.cities WHERE city_name IS NOT NULL')
            names = {city_label(r[0] if isinstance(r, tuple) else r['city_name']) for r in cur.fetchall()}
            self._network = [c for c in (self.city_centre(n) for n in sorted(names) if n) if c]
        return self._network

    def city_centre(self, city):
        if city not in self._centres:
            self._centres[city] = self.geocode(f'{city}, India') if city else None
        return self._centres[city]

    # ---------------------------------------------------------------- invoices
    def _vertex_client(self):
        if self._vertex is None:
            from google.cloud import aiplatform_v1
            from config.vertex_ai_config import VERTEX_AI_CONFIG, get_credentials
            cfg = VERTEX_AI_CONFIG
            self._vertex = (aiplatform_v1, aiplatform_v1.PredictionServiceClient(
                credentials=get_credentials(),
                client_options={'api_endpoint': f"{cfg['location']}-aiplatform.googleapis.com"}),
                f"projects/{cfg['project_id']}/locations/{cfg['location']}/publishers/google/models/{cfg['model']}")
        return self._vertex

    def read_invoice_address(self, data, mime, store_name=''):
        """Ask Gemini for the delivery address on one document: the Ship To block, or the
        Bill To block when there is no Ship To. Returns dict (with 'block') or None."""
        aip, client, model = self._vertex_client()
        self.calls['gemini'] += 1
        req = aip.GenerateContentRequest(
            model=model,
            contents=[aip.Content(role='USER', parts=[
                aip.Part(text=INVOICE_PROMPT.format(store=store_name or 'unknown')),
                aip.Part(inline_data=aip.Blob(mime_type=mime, data=data))])],
            generation_config=aip.GenerationConfig(temperature=0, max_output_tokens=1024))
        resp = client.generate_content(req)
        if not resp.candidates or not resp.candidates[0].content.parts:
            return None
        text = resp.candidates[0].content.parts[0].text.strip()
        m = re.search(r'[\[{].*[\]}]', text, re.S)
        text = m.group(0) if m else text
        try:
            out = json.loads(text)
        except json.JSONDecodeError:
            logger.warning(f'Gemini returned non-JSON: {text[:200]}')
            return None
        if isinstance(out, list):
            out = out[0] if out else {}
        if not isinstance(out, dict):
            return None
        ship, bill = _clean_block(out.get('ship_to')), _clean_block(out.get('bill_to'))
        if ship:
            return dict(ship, block='ship_to')
        if bill:
            return dict(bill, block='bill_to')
        return None

    def invoice_addresses(self, cur, store_id, store_name=''):
        """Yield (file_id, extracted dict) for the store's newest attachments."""
        cur.execute("""SELECT m.attachmentid FROM inventory.secondaryattachmentmaps m
                       JOIN inventory.secondaryorders o ON o.order_no = m.secondary_order_no
                       WHERE o.store_id = %s ORDER BY o.order_no DESC, m.attachmentid LIMIT 12""", (store_id,))
        tried = 0
        for (file_id,) in cur.fetchall():
            if tried >= INVOICE_FILES_PER_STORE:
                return
            try:
                if live_content.cached(file_id) is None:
                    self.calls['live_files'] += 1
                data, mime = live_content.normalize(live_content.fetch(file_id))
            except live_content.LiveContentError as e:
                logger.info(f'Store {store_id}: file {file_id} unavailable: {e}')
                continue
            if mime not in ('application/pdf', 'image/jpeg', 'image/png', 'image/webp'):
                continue
            tried += 1
            try:
                found = self.read_invoice_address(data, mime, store_name)
            except Exception as e:
                logger.warning(f'Store {store_id}: Gemini failed on file {file_id}: {e}')
                continue
            if found:
                yield file_id, found

    # ---------------------------------------------------------------- scoring
    @staticmethod
    def _confidence(g):
        if set(g.get('types') or []) <= {'route', 'political', 'locality', 'sublocality',
                                         'sublocality_level_1', 'sublocality_level_2', 'neighborhood'}:
            return 'low'                                     # only a road or an area, not the building
        if g['location_type'] in ('ROOFTOP', 'RANGE_INTERPOLATED'):
            return 'high'
        if g['location_type'] == 'GEOMETRIC_CENTER':
            return 'medium'
        return 'low'

    def _judge(self, g, centre, source, query, **extra):
        """Turn a geocode hit into a result row (or None if it is only a city centre).
        distance_city_km is to the nearest Cologic city."""
        centres = self._network or ([centre] if centre else [])
        dist = min((round(_km(g['lat'], g['lng'], c['lat'], c['lng']), 1) for c in centres), default=None)
        types = set(g.get('types') or [])
        if types & {'country', 'administrative_area_level_1', 'administrative_area_level_2'}:
            return None
        if dist is not None and dist < 1.0 and 'locality' in types:
            return None                                      # just the city's centre
        conf = self._confidence(g) if source != 'locality' else 'low'
        if dist is not None and dist > MAX_CITY_KM:
            conf = 'out_of_city'
        return dict(latitude=g['lat'], longitude=g['lng'], google_place_id=g.get('place_id'),
                    source=source, confidence=conf, query=query, location_type=g.get('location_type'),
                    formatted_address=g.get('formatted_address'), distance_city_km=dist, **extra)

    # ---------------------------------------------------------------- one store
    def resolve(self, cur, store):
        """Best result for one store (a dict for inventory.store_geocodes)."""
        city = city_label(store.get('city_name'))
        self.network_centres(cur)
        centre = self.city_centre(city)
        locality = (store.get('store_locality') or store.get('locality_1') or '').strip(' ,')
        if locality.lower() == city.lower():
            locality = ''
        fallback = None                                       # best out_of_city / low result so far

        # the store's own locality, used to sanity-check every other result
        loc_hit = self.geocode(f'{locality}, {city}') if locality and city else None
        loc_res = self._judge(loc_hit, centre, 'locality', f'{locality}, {city}') if loc_hit else None
        if not loc_res or loc_res['confidence'] == 'out_of_city':
            loc_hit = None

        def checked(res):
            """Demote a result that is far from the store's locality."""
            if res and loc_hit and res['confidence'] in ('high', 'medium', 'low'):
                d = _km(res['latitude'], res['longitude'], loc_hit['lat'], loc_hit['lng'])
                if d > FAR_FROM_LOCALITY_KM:
                    return dict(res, confidence='far', error=f'{d:.0f} km from {locality}')
            return res

        def better(res):
            nonlocal fallback
            rank = {'low': 0, 'far': 1, 'out_of_city': 2}
            if res and res['confidence'] in rank and (
                    fallback is None or rank[res['confidence']] < rank[fallback['confidence']]):
                fallback = res

        # 1. stores.address when Google places it precisely
        address = re.sub(r'\s+', ' ', store.get('address') or '').strip(' ,')
        addr_res = None
        if address:
            q = ', '.join(p for p in (address, locality, city) if p)
            g = self.geocode(q)
            addr_res = checked(self._judge(g, centre, 'address', q)) if g else None
            if addr_res and addr_res['confidence'] == 'high':
                return addr_res

        # 2. invoices: the delivery address on the store's newest invoices; points two invoices agree on win
        if self.use_invoices:
            hits = []
            for file_id, inv in self.invoice_addresses(cur, store['store_id'], store.get('store_name')):
                parts = [inv.get('address'), inv.get('locality'), inv.get('city') or city, inv.get('pincode')]
                q = ', '.join(p for p in parts if p)
                g = self.geocode(q)
                res = checked(self._judge(g, centre, 'invoice', q, invoice_file_id=file_id,
                                          invoice_address=json.dumps(inv, ensure_ascii=False))) if g else None
                if res:
                    hits.append(res)
                    agree = [h for h in hits[:-1] if _km(h['latitude'], h['longitude'], res['latitude'], res['longitude']) <= 1.0]
                    if agree and res['confidence'] in ('high', 'medium'):
                        return res
            good = [h for h in hits if h['confidence'] in ('high', 'medium')]
            if len(good) == 1 and len(hits) == 1:
                return good[0]                                   # only one readable invoice
            if good:
                # invoices disagree: prefer the one nearest the store's own address / locality
                ref = addr_res if addr_res and addr_res['confidence'] in USABLE else None
                if not ref and loc_hit:
                    ref = {'latitude': loc_hit['lat'], 'longitude': loc_hit['lng']}
                if ref:
                    best = min(good, key=lambda h: _km(h['latitude'], h['longitude'], ref['latitude'], ref['longitude']))
                    if _km(best['latitude'], best['longitude'], ref['latitude'], ref['longitude']) <= 5:
                        return dict(best, confidence='medium')
                better(dict(good[0], confidence='low'))
            for h in hits:
                better(h)

        if addr_res:
            if addr_res['confidence'] == 'medium':
                return addr_res
            better(addr_res)

        # 3. places by name
        name = clean_name(store.get('store_name'))
        if self.use_places and name and centre:
            q = ' '.join(p for p in (name, locality, city) if p)
            p = self.places_search(q, centre)
            if p:
                sim = round(SequenceMatcher(None, name.lower(), p['name'].lower()).ratio(), 2)
                near_loc = (round(_km(p['lat'], p['lng'], loc_hit['lat'], loc_hit['lng']), 1)
                            if loc_hit else None)
                ok = ((near_loc is not None and near_loc <= PLACES_NEAR_LOCALITY_KM and sim >= 0.5)
                      or (near_loc is None and sim >= 0.8))
                if ok:
                    dist = min(round(_km(p['lat'], p['lng'], c['lat'], c['lng']), 1) for c in self._network or [centre])
                    if dist <= MAX_CITY_KM:
                        return dict(latitude=p['lat'], longitude=p['lng'], google_place_id=p['place_id'],
                                    source='places', confidence='medium' if near_loc is not None else 'low',
                                    query=q, location_type='PLACE', formatted_address=f"{p['name']}, {p['formatted_address']}",
                                    distance_city_km=dist)

        # 4. whatever was best
        if fallback and fallback['confidence'] == 'low':
            return fallback
        if loc_res and loc_res['confidence'] != 'out_of_city':
            return loc_res
        if fallback:
            return fallback
        return dict(latitude=None, longitude=None, source=None, confidence='failed',
                    query=None, error='No usable address, invoice, place or locality')


# -------------------------------------------------------------------- database
COLUMNS = ('latitude', 'longitude', 'google_place_id', 'source', 'confidence', 'query', 'location_type',
           'formatted_address', 'distance_city_km', 'invoice_file_id', 'invoice_address', 'error')


def save(cur, store_id, res):
    vals = [res.get(c) for c in COLUMNS]
    cur.execute(f"""INSERT INTO inventory.store_geocodes (store_id, {', '.join(COLUMNS)}, updated_at)
                    VALUES (%s, {', '.join(['%s'] * len(COLUMNS))}, now())
                    ON CONFLICT (store_id) DO UPDATE SET
                    {', '.join(f'{c} = EXCLUDED.{c}' for c in COLUMNS)}, updated_at = now()""",
                [store_id] + vals)


def apply_to_stores(cur):
    """Copy usable results into inventory.stores. Only fills stores that have no coordinates or
    still hold the ones we applied last time, so coordinates that come from live are never replaced.
    Returns the number of stores updated."""
    cur.execute("""WITH upd AS (
                     UPDATE inventory.stores s
                     SET latitude = g.latitude, longitude = g.longitude,
                         google_place_id = CASE WHEN length(g.google_place_id) <= 255 THEN g.google_place_id
                                                ELSE s.google_place_id END
                     FROM inventory.store_geocodes g
                     WHERE g.store_id = s.store_id AND g.confidence IN ('high', 'medium', 'low')
                       AND (COALESCE(s.latitude, 0) = 0 OR COALESCE(s.longitude, 0) = 0
                            OR (s.latitude = g.applied_latitude AND s.longitude = g.applied_longitude))
                       AND (s.latitude IS DISTINCT FROM g.latitude OR s.longitude IS DISTINCT FROM g.longitude)
                     RETURNING s.store_id, s.latitude, s.longitude)
                   UPDATE inventory.store_geocodes g
                   SET applied_latitude = upd.latitude, applied_longitude = upd.longitude, applied_at = now()
                   FROM upd WHERE upd.store_id = g.store_id""")
    return cur.rowcount
