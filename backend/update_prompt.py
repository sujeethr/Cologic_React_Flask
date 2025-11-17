import psycopg2

conn = psycopg2.connect('postgresql://postgres:postgres123@127.0.0.1:5432/cologictest')
cur = conn.cursor()

# Update City field instruction in the prompt
old_text = '"City" represents the City which is one of Mumbai, Pune, Bengaluru, Delhi or Hyderabad which will be in the Billed to address'
new_text = '"City" - Extract the city name from the "Billed to Address" field. Look for city names like Mumbai, Pune, Bengaluru, Delhi, Hyderabad, Chennai, Kolkata, etc. Extract ONLY the city name as a single word, not the full address. If the address contains \'Greater Mumbai\' or \'Mumbai\', return \'Mumbai\'. This field is CRITICAL for matching stores'

cur.execute("""
    UPDATE inventory.settings 
    SET setting_value = REPLACE(setting_value, %s, %s)
    WHERE setting_code = 'VERTEX_SECONDARY_PROMPT'
""", (old_text, new_text))

conn.commit()
print(f'✅ Prompt updated successfully. Rows affected: {cur.rowcount}')

cur.close()
conn.close()
