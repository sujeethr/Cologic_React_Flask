import psycopg2

conn = psycopg2.connect('postgresql://postgres:postgres123@127.0.0.1:5432/cologictest')
cur = conn.cursor()
cur.execute("SELECT setting_value FROM inventory.settings WHERE setting_code = 'VERTEX_SECONDARY_PROMPT'")
row = cur.fetchone()
if row:
    print("=" * 80)
    print("VERTEX_SECONDARY_PROMPT from database:")
    print("=" * 80)
    print(row[0])
    print("=" * 80)
else:
    print("VERTEX_SECONDARY_PROMPT not found in database")
cur.close()
conn.close()
