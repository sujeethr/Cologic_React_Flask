"""Run a migration file against the local database in one transaction.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\apply_migration.py migrations\\037_v2_masters.sql [more.sql ...] [--apply]

Without --apply (the default) every file runs and is then rolled back: a dry run that proves the SQL works on today's data.
Files run in the order given, so `up.sql check.sql down.sql` tests an undo too. A file whose statements return rows prints them.
With --apply the transaction is committed (take a backup first: db_backups, pg_dump -Fc).
"""
import os
import sys

import psycopg2
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, '..', '.env'))


def split_sql(text):
    """Statements of a script: splits on ; outside quotes, -- comments and $$ / $tag$ bodies. Empty statements dropped."""
    out, buf, i, n = [], [], 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith('--', i):
            j = text.find('\n', i); j = n if j < 0 else j
            i = j
            continue
        if ch == "'":
            j = i + 1
            while j < n:
                if text[j] == "'" and text[j:j + 2] != "''":
                    break
                j += 2 if text[j:j + 2] == "''" else 1
            buf.append(text[i:j + 1]); i = j + 1
            continue
        if ch == '$':
            k = text.find('$', i + 1)
            tag = text[i:k + 1] if k > 0 else ''
            if tag and all(c.isalnum() or c == '_' for c in tag[1:-1]):
                j = text.find(tag, k + 1); j = n if j < 0 else j + len(tag)
                buf.append(text[i:j]); i = j
                continue
        if ch == ';':
            s = ''.join(buf).strip()
            if s:
                out.append(s)
            buf, i = [], i + 1
            continue
        buf.append(ch); i += 1
    s = ''.join(buf).strip()
    if s:
        out.append(s)
    return out


def main(argv):
    apply = '--apply' in argv
    files = [a for a in argv if not a.startswith('--')]
    if not files:
        print(__doc__)
        return 2
    conn = psycopg2.connect(host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT', 5432), dbname=os.environ['DB_NAME'],
                            user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'])
    cur = conn.cursor()
    try:
        for f in files:
            print(f'== {f}')
            for stmt in split_sql(open(f, encoding="utf-8").read()):
                cur.execute(stmt)
                if cur.description:
                    head = [d[0] for d in cur.description]
                    print('   ' + ' | '.join(head))
                    for r in cur.fetchall():
                        print('   ' + ' | '.join('' if v is None else str(v) for v in r))
        if apply:
            conn.commit()
            print('COMMITTED')
        else:
            conn.rollback()
            print('dry run: rolled back (add --apply to commit)')
    except Exception as e:
        conn.rollback()
        print(f'FAILED, rolled back: {e}')
        return 1
    finally:
        conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
