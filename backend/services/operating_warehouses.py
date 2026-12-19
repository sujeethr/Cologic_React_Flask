"""Cologic warehouses that trips are planned and run from (migration 026; sync rule ETL09).

Trips, vehicles (home warehouse) and planning rules belong to a warehouse; the city is derived from it
(warehouses.warehouse_parent_city_id). Screens pick a warehouse, e.g. WH_Mum 01 (Mumbai + Pune) or
Bhiwandi Warehouse (the old "MumbaiB2B").
"""
from sqlalchemy import text

from models import db

_SQL = '''
    SELECT w.warehouse_id, w.warehouse_name, w.warehouse_parent_city_id AS city_id, c.city_name,
           (SELECT count(*) FROM inventory.vehicles v WHERE v.home_warehouse_id = w.warehouse_id) AS vehicles
      FROM inventory.warehouses w
      LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
     WHERE w.wh_type = 'own' AND COALESCE(w.active, true)
       AND (EXISTS (SELECT 1 FROM inventory.secondaryorders s WHERE s.origin_warehouse_id = w.warehouse_id)
            OR EXISTS (SELECT 1 FROM inventory.vehicles v WHERE v.home_warehouse_id = w.warehouse_id)
            OR EXISTS (SELECT 1 FROM inventory.colo_trips t WHERE t.kind = 'distribution' AND t.warehouse_id = w.warehouse_id))
     ORDER BY c.city_name, w.warehouse_id'''


def label(name, city):
    """'Bhiwandi Warehouse · Mumbai'; the city is left out when the name already says it."""
    return f'{name} · {city}' if city and city.lower() not in (name or '').lower() else (name or '')


def list_all():
    out = []
    for r in db.session.execute(text(_SQL)).mappings():
        d = dict(r)
        d['label'] = label(d['warehouse_name'], d['city_name'])
        out.append(d)
    return out


def get(warehouse_id):
    """{warehouse_id, warehouse_name, city_id, city_name} or None."""
    if not warehouse_id:
        return None
    r = db.session.execute(text('''
        SELECT w.warehouse_id, w.warehouse_name, w.warehouse_parent_city_id AS city_id, c.city_name
          FROM inventory.warehouses w LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
         WHERE w.warehouse_id = :w'''), {'w': int(warehouse_id)}).mappings().first()
    return dict(r) if r else None


def arg(source):
    """warehouse_id (int) from request args / JSON, or None."""
    v = source.get('warehouse_id') if source else None
    try:
        return int(v) if v not in (None, '', 'All') else None
    except (TypeError, ValueError):
        return None
