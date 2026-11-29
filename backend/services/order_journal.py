"""
Order journal (traceability) entries, written the way the live .NET system writes them
(WarehouseRepository.SaveOrderJournal): next journal_no = highest + 1, time = UTC now,
ordertype 'Secondary' or 'Primary', and the same description wording.

Call inside the action's own transaction (before its commit), so an entry exists only if
the action succeeded.
"""
from datetime import datetime, timezone

from sqlalchemy import text

from models import db

# Serialises journal-number allocation between concurrent requests (held until commit/rollback)
_JOURNAL_LOCK_KEY = 74160501


def write_order_journal(order_no, order_type, description):
    if order_type not in ('Secondary', 'Primary'):
        raise ValueError(f'order_type must be Secondary or Primary, not {order_type!r}')
    db.session.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': _JOURNAL_LOCK_KEY})
    next_no = db.session.execute(
        text('SELECT COALESCE(MAX(journal_no), 0) + 1 FROM inventory.orderjournal')).scalar()
    db.session.execute(text('''
        INSERT INTO inventory.orderjournal (journal_no, order_no, date_time, description_text, ordertype)
        VALUES (:j, :o, :t, :d, :ty)'''), {
        'j': next_no, 'o': int(order_no),
        't': datetime.now(timezone.utc).replace(tzinfo=None),
        'd': description, 'ty': order_type})
    return next_no


# --- live wording -----------------------------------------------------------------

def secondary_booked(order_no, brand, store):
    return write_order_journal(order_no, 'Secondary', f'Secondary Order no {order_no} booked from {brand} to {store}')


def trip_assigned(order_no, trip_id, trip_date, order_type='Secondary'):
    date_str = trip_date.strftime('%d/%m/%Y') if trip_date else ''
    return write_order_journal(
        order_no, order_type,
        f'{order_type} Order no {order_no} has been assigned a trip. Trip no {trip_id} scheduled for {date_str}.')


def trip_removed(order_no, trip_id, order_type='Secondary'):
    # Not in the live system (it has no unassign step); same style
    return write_order_journal(order_no, order_type, f'{order_type} Order no {order_no} has been removed from trip {trip_id}')


def dispatched(order_no, vehicle_code):
    return write_order_journal(order_no, 'Secondary',
                               f'Secondary Order no {order_no} has been dispatched through vehicle {vehicle_code}')


def delivered(order_no, store):
    return write_order_journal(order_no, 'Secondary', f'Secondary Order no {order_no} has been delivered to store {store}')


def primary_booked(primary_order_id, origin_wh, dest_wh):
    return write_order_journal(primary_order_id, 'Primary',
                               f'Primary Order no {primary_order_id} booked from {origin_wh} to {dest_wh}')


def primary_reached(primary_order_id, dest_wh):
    return write_order_journal(primary_order_id, 'Primary',
                               f'Primary Order no {primary_order_id} has reached destination {dest_wh}')
