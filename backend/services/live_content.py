"""Order attachment files from the live system.

Live keeps attachment file bytes in a separate database, ``UATCologicContent``
(same server and read-only login as live ``UATCologic``), table
``contents."ContentBlobs"``: ``ContentFileIID`` (= ``inventory.secondaryattachmentmaps.attachmentid``),
``ContentData``, ``ContentHash`` (sha256 hex of ContentData), ``ContentSize``.
It has no file names or types, so the type is worked out from the bytes.

Files are fetched one at a time when the order view asks for one that isn't in
the local ``contents."ContentFiles"``, and kept in a disk cache
(``backend/cache/live_content/``, gitignored) so each file is read from live once.
Live allows very few connections: each fetch opens one short read-only connection,
and at most two run at the same time.

Some files are stored as base64 text (photos from the mobile app) or as a
``data:image/...;base64,`` URL; ``normalize`` turns those back into the real file.
"""
import base64
import binascii
import hashlib
import logging
import os
import threading

import psycopg2

logger = logging.getLogger(__name__)

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cache', 'live_content')
_live_slots = threading.BoundedSemaphore(2)

_EXT_BY_MIME = {
    'application/pdf': '.pdf', 'image/jpeg': '.jpg', 'image/png': '.png',
    'image/gif': '.gif', 'image/webp': '.webp',
}


class LiveContentError(Exception):
    """The file couldn't be read from live (not configured, unreachable, or not there)."""


def configured():
    return all(os.getenv(k) for k in ('LIVE_DB_HOST', 'LIVE_DB_USER', 'LIVE_DB_PASSWORD'))


def _database_name():
    return os.getenv('LIVE_CONTENT_DB_NAME', 'UATCologicContent')


def sniff_mime(data):
    """File type from the first bytes, or None if unknown."""
    if data.startswith(b'%PDF'):
        return 'application/pdf'
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    return None


def normalize(data):
    """Return (file bytes, mime type or None), decoding base64 text and data: URLs."""
    data = bytes(data)
    if sniff_mime(data):
        return data, sniff_mime(data)
    body = data
    if body[:5].lower() == b'data:':
        comma = body.find(b',')
        if comma > 0:
            body = body[comma + 1:]
    try:
        decoded = base64.b64decode(b''.join(body.split()), validate=True)
    except (binascii.Error, ValueError):
        return data, None
    mime = sniff_mime(decoded)
    return (decoded, mime) if mime else (data, None)


def extension_for(mime):
    return _EXT_BY_MIME.get(mime or '', '')


def _cache_path(file_id):
    return os.path.join(CACHE_DIR, f'{int(file_id)}.bin')


def cached(file_id):
    """Raw bytes from the disk cache, or None (never contacts live)."""
    path = _cache_path(file_id)
    if os.path.exists(path):
        with open(path, 'rb') as fh:
            return fh.read()
    return None


def live_pod_ids(order_no, file_ids):
    """Which of an order's files the delivery team attached on live.

    The driver app attaches its scans through a comment (``mutual."Comments"``, EntityTypeID 301 =
    secondary order, ContentID = file id, text "Document scan attached"); files attached when the
    order was booked have no comment. Returns a set of file ids, or None if live can't be asked.
    """
    if not file_ids or not configured():
        return None
    try:
        with _live_slots:
            conn = psycopg2.connect(
                host=os.getenv('LIVE_DB_HOST'), port=os.getenv('LIVE_DB_PORT', '5432'),
                dbname=os.getenv('LIVE_DB_NAME'), user=os.getenv('LIVE_DB_USER'),
                password=os.getenv('LIVE_DB_PASSWORD'), connect_timeout=10,
                options='-c default_transaction_read_only=on -c statement_timeout=15000')
            try:
                conn.set_session(readonly=True, autocommit=True)
                with conn.cursor() as cur:
                    cur.execute('SELECT DISTINCT "ContentID" FROM mutual."Comments" '
                                'WHERE "EntityTypeID" = 301 AND "ReferenceID" = %s AND "ContentID" = ANY(%s)',
                                (int(order_no), [int(i) for i in file_ids]))
                    return {r[0] for r in cur.fetchall()}
            finally:
                conn.close()
    except Exception as e:
        logger.warning(f'Live content: could not read delivery comments for order {order_no}: {e}')
        return None


def fetch(file_id):
    """Raw bytes of one live content file (cached on disk). Raises LiveContentError."""
    path = _cache_path(file_id)
    if os.path.exists(path):
        with open(path, 'rb') as fh:
            return fh.read()
    if not configured():
        raise LiveContentError('The live database is not configured (LIVE_DB_* in backend/.env)')

    with _live_slots:
        try:
            conn = psycopg2.connect(
                host=os.getenv('LIVE_DB_HOST'), port=os.getenv('LIVE_DB_PORT', '5432'),
                dbname=_database_name(), user=os.getenv('LIVE_DB_USER'),
                password=os.getenv('LIVE_DB_PASSWORD'), connect_timeout=15,
                options='-c default_transaction_read_only=on -c statement_timeout=60000')
        except psycopg2.OperationalError as e:
            msg = str(e).strip().splitlines()[0] if str(e).strip() else 'connection failed'
            if 'too many connections' in msg:
                msg = 'The live database has no free connections right now (is pgAdmin open?). Try again shortly.'
            logger.warning(f'Live content: could not connect for file {file_id}: {msg}')
            raise LiveContentError(f'Could not reach the live file store: {msg}')
        try:
            conn.set_session(readonly=True, autocommit=True)
            with conn.cursor() as cur:
                cur.execute('SELECT "ContentData", "ContentHash" FROM contents."ContentBlobs" '
                            'WHERE "ContentFileIID" = %s', (int(file_id),))
                row = cur.fetchone()
        finally:
            conn.close()

    if not row or row[0] is None:
        raise LiveContentError('This file is not in the live file store either')
    data = bytes(row[0])
    expected = (row[1] or '').strip().lower()
    if expected and hashlib.sha256(data).hexdigest() != expected:
        logger.warning(f'Live content: checksum mismatch for file {file_id}; not cached')
        return data

    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = f'{path}.{threading.get_ident()}.part'
    with open(tmp, 'wb') as fh:
        fh.write(data)
    os.replace(tmp, path)
    logger.info(f'Live content: fetched file {file_id} ({len(data):,} bytes) from {_database_name()}')
    return data
