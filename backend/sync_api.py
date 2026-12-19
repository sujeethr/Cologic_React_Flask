from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import create_engine
from models import db, user_label
from datetime import datetime, UTC
import json
import os
from urllib.parse import quote_plus
from dotenv import load_dotenv
import psycopg2
from services import total_sync, replay_sync, catchup_sync, colo_trips

load_dotenv()

sync_bp = Blueprint('sync', __name__)

# Live database configuration (set LIVE_DB_* in backend/.env)
LIVE_DB_CONFIG = {
    'host': os.getenv('LIVE_DB_HOST'),
    'database': os.getenv('LIVE_DB_NAME'),
    'user': os.getenv('LIVE_DB_USER'),
    'password': os.getenv('LIVE_DB_PASSWORD'),
    'port': os.getenv('LIVE_DB_PORT', '5432')
}

def get_live_db_engine():
    """Create and return SQLAlchemy engine for live database"""
    missing = [k for k in ('host', 'database', 'user', 'password') if not LIVE_DB_CONFIG[k]]
    if missing:
        raise RuntimeError(
            "Live DB not configured: set "
            + ", ".join(f"LIVE_DB_{'NAME' if k == 'database' else k.upper()}" for k in missing)
            + " in backend/.env"
        )
    connection_string = (
        f"postgresql://{quote_plus(LIVE_DB_CONFIG['user'])}:"
        f"{quote_plus(LIVE_DB_CONFIG['password'])}@"
        f"{LIVE_DB_CONFIG['host']}:"
        f"{LIVE_DB_CONFIG['port']}/"
        f"{LIVE_DB_CONFIG['database']}"
    )
    
    engine = create_engine(
        connection_string,
        pool_timeout=30,
        pool_recycle=300,
        connect_args={
            'connect_timeout': 30,
            'application_name': 'Cologic_Sync_Client'
        }
    )
    return engine


def _live_psycopg_conn():
    """Read-only psycopg2 connection to the live database"""
    get_live_db_engine()  # validates LIVE_DB_* settings
    conn = psycopg2.connect(
        host=LIVE_DB_CONFIG['host'], port=LIVE_DB_CONFIG['port'],
        dbname=LIVE_DB_CONFIG['database'], user=LIVE_DB_CONFIG['user'],
        password=LIVE_DB_CONFIG['password'], connect_timeout=30,
        application_name='Cologic_Sync_Client')
    conn.set_session(readonly=True)
    return conn


def _local_psycopg_conn():
    """Dedicated psycopg2 connection to the local database (same settings as the app)"""
    url = db.engine.url
    return psycopg2.connect(
        host=url.host, port=url.port or 5432, dbname=url.database,
        user=url.username, password=url.password,
        application_name='Cologic_Sync')


@sync_bp.route('/total-sync/preview', methods=['POST'])
@jwt_required()
def preview_total_sync():
    """Preview total sync: per table rows to insert / update / remove, and protected tables"""
    live_conn = local_conn = None
    try:
        live_conn = _live_psycopg_conn()
        local_conn = _local_psycopg_conn()
        data = total_sync.preview(local_conn, live_conn)
        data['estimated_duration'] = '2-10 minutes'
        data['warnings'] = [
            'Synced tables are mirrored from live: local rows not on live are removed',
            'Local-only tables and local-only columns are not touched',
            'Runs as one transaction: it either fully applies or changes nothing',
        ]
        return jsonify({'isSuccess': True, 'message': 'Total sync preview completed', 'data': data}), 200
    except Exception as e:
        print(f"❌ Total sync preview failed: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Total sync preview failed: {str(e)}',
            'errors': {'preview': [str(e)]}
        }), 500
    finally:
        for c in (live_conn, local_conn):
            if c is not None:
                try:
                    c.rollback()
                    c.close()
                except Exception:
                    pass


@sync_bp.route('/total-sync/execute', methods=['POST'])
@jwt_required()
def execute_total_sync():
    """Mirror the synced tables from live into local in a single transaction"""
    live_conn = local_conn = None
    try:
        print(f"🔄 Total sync started by {get_jwt_identity()}")
        live_conn = _live_psycopg_conn()
        local_conn = _local_psycopg_conn()
        start_time = datetime.now(UTC).isoformat()
        result = total_sync.execute(local_conn, live_conn)
        result['start_time'] = start_time
        result['end_time'] = datetime.now(UTC).isoformat()
        msg = (f"Total sync completed: {len(result['completed_tables'])} tables, "
               f"{result['total_records_synced']} rows from live, "
               f"{result['total_records_removed']} local rows removed")
        if result['orphan_references']:
            msg += f". {len(result['orphan_references'])} local-only references point at rows no longer present"
        print(f"✅ {msg}")
        _record_run('total_sync', summary={'rows_from_live': result['total_records_synced'],
                                           'local_rows_removed': result['total_records_removed']})
        return jsonify({'isSuccess': True, 'message': msg, 'data': result}), 200
    except Exception as e:
        print(f"❌ Total sync failed, nothing was changed: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Total sync failed, nothing was changed: {str(e)}',
            'errors': {'sync': [str(e)]}
        }), 500
    finally:
        for c in (live_conn, local_conn):
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass


@sync_bp.route('/replay', methods=['POST'])
@jwt_required()
def replay_from_date():
    """Rewind local to from_date and replay live orders from from_date up to today as practice orders.
    Body: {from_date: YYYY-MM-DD, dry_run?: bool (default true)}. The To date is always today."""
    live_conn = local_conn = None
    try:
        data = request.get_json() or {}
        try:
            d_from = datetime.strptime(data.get('from_date', ''), '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'isSuccess': False, 'message': 'From date must be YYYY-MM-DD',
                            'errors': {'date': ['Invalid date format']}}), 400
        # Always replay up to today, so nothing between the replayed days and now is left out
        d_to = datetime.now().date()
        if d_from > d_to:
            return jsonify({'isSuccess': False, 'message': 'From date cannot be in the future',
                            'errors': {'date': ['from_date after today']}}), 400
        if d_from < colo_trips.SYNC_START:
            return jsonify({'isSuccess': False, 'message': f'Syncs start on {colo_trips.SYNC_START:%d %b %Y}: choose that date or later',
                            'errors': {'date': ['before the sync start']}}), 400
        dry_run = data.get('dry_run', True) is not False
        print(f"🔁 Replay {'preview' if dry_run else 'run'} {d_from}..{d_to} by {get_jwt_identity()}")
        live_conn = _live_psycopg_conn()
        local_conn = _local_psycopg_conn()
        result = replay_sync.run(local_conn, live_conn, d_from, d_to, dry_run=dry_run)
        so = result['replayed']['secondaryorders']['inserted']
        po = result['replayed']['primaryorders']['inserted']
        msg = (f"{'Preview' if dry_run else 'Replay'} {d_from}..{d_to}: "
               f"{so} secondary and {po} primary orders {'would be' if dry_run else ''} replayed".replace('  ', ' '))
        if not dry_run:
            _record_run('replay', d_from, d_to, {'secondary_orders': so, 'primary_orders': po})
        return jsonify({'isSuccess': True, 'message': msg, 'data': result}), 200
    except Exception as e:
        print(f"❌ Replay failed, nothing was changed: {str(e)}")
        return jsonify({'isSuccess': False, 'message': f'Replay failed, nothing was changed: {str(e)}',
                        'errors': {'replay': [str(e)]}}), 500
    finally:
        for c in (live_conn, local_conn):
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass


@sync_bp.route('/catch-up', methods=['POST'])
@jwt_required()
def catch_up_from_date():
    """Make everything from from_date onward identical to live's current state (local practice discarded).
    Body: {from_date: YYYY-MM-DD, dry_run?: bool (default true)}"""
    live_conn = local_conn = None
    try:
        data = request.get_json() or {}
        try:
            d_from = datetime.strptime(data.get('from_date', ''), '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'isSuccess': False, 'message': 'From date must be YYYY-MM-DD',
                            'errors': {'date': ['Invalid date format']}}), 400
        if d_from < colo_trips.SYNC_START:
            return jsonify({'isSuccess': False, 'message': f'Syncs start on {colo_trips.SYNC_START:%d %b %Y}: choose that date or later',
                            'errors': {'date': ['before the sync start']}}), 400
        dry_run = data.get('dry_run', True) is not False
        print(f"⏩ Catch-up {'preview' if dry_run else 'run'} from {d_from} by {get_jwt_identity()}")
        live_conn = _live_psycopg_conn()
        local_conn = _local_psycopg_conn()
        result = catchup_sync.run(local_conn, live_conn, d_from, dry_run=dry_run)
        s = result['scope']
        msg = (f"{'Preview' if dry_run else 'Caught up'} from {d_from}: {s['secondary_orders']} secondary and "
               f"{s['primary_orders']} primary orders {'would be ' if dry_run else ''}set to live's current state")
        if not dry_run:
            _record_run('catch_up', d_from, None, {'secondary_orders': s['secondary_orders'],
                                                   'primary_orders': s['primary_orders']})
        return jsonify({'isSuccess': True, 'message': msg, 'data': result}), 200
    except Exception as e:
        print(f"❌ Catch-up failed, nothing was changed: {str(e)}")
        return jsonify({'isSuccess': False, 'message': f'Catch-up failed, nothing was changed: {str(e)}',
                        'errors': {'catch_up': [str(e)]}}), 500
    finally:
        for c in (live_conn, local_conn):
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Sync history: every real (non-preview) Total Sync, Replay and Catch-up is recorded in the
# local-only table inventory.sync_history, so the Sync page can show that a practice replay is
# in progress and from which date to catch up. Syncs never touch this table.
# ---------------------------------------------------------------------------

def _ensure_history(cur):
    cur.execute('''
        CREATE TABLE IF NOT EXISTS inventory.sync_history (
            id         BIGSERIAL PRIMARY KEY,
            run_at     TIMESTAMP NOT NULL DEFAULT now(),
            kind       TEXT NOT NULL,          -- replay | catch_up | total_sync
            from_date  DATE,
            to_date    DATE,
            run_by     TEXT,
            summary    JSONB
        )''')


def _record_run(kind, from_date=None, to_date=None, summary=None):
    conn = None
    try:
        conn = _local_psycopg_conn()
        cur = conn.cursor()
        _ensure_history(cur)
        cur.execute('INSERT INTO inventory.sync_history (kind, from_date, to_date, run_by, summary) '
                    'VALUES (%s, %s, %s, %s, %s)',
                    (kind, from_date, to_date, user_label(get_jwt_identity()), json.dumps(summary or {}, default=str)))
        conn.commit()
    except Exception as e:  # history must never fail a sync that already succeeded
        print(f'⚠️ could not record sync history: {e}')
    finally:
        if conn is not None:
            conn.close()


@sync_bp.route('/status', methods=['GET'])
@jwt_required()
def sync_status():
    """The practice replay in progress (if any) and the latest Catch-up / Total Sync.
    A replay stays active until a later Catch-up from a date on or before its From date, or a later Total Sync."""
    conn = None
    try:
        conn = _local_psycopg_conn()
        cur = conn.cursor()
        _ensure_history(cur)
        conn.commit()

        def latest(kind):
            cur.execute('SELECT id, run_at, from_date, to_date, run_by FROM inventory.sync_history '
                        'WHERE kind = %s ORDER BY id DESC LIMIT 1', (kind,))
            r = cur.fetchone()
            return None if not r else {'id': r[0], 'run_at': r[1].isoformat(), 'from_date': r[2].isoformat() if r[2] else None,
                                       'to_date': r[3].isoformat() if r[3] else None, 'run_by': r[4]}

        replay, catch_up, total = latest('replay'), latest('catch_up'), latest('total_sync')
        active = None
        if replay:
            cleared = (total and total['id'] > replay['id']) or (
                catch_up and catch_up['id'] > replay['id'] and catch_up['from_date'] <= replay['from_date'])
            if not cleared:
                active = replay
        return jsonify({'isSuccess': True, 'data': {
            'active_replay': active, 'last_replay': replay, 'last_catch_up': catch_up, 'last_total_sync': total}})
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': f'Could not read sync status: {e}'}), 500
    finally:
        if conn is not None:
            conn.close()
