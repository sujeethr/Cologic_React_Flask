import psycopg2

# Updated prompt with better store name extraction instructions
updated_prompt = """Extract the following fields from the uploaded document and tabulate it: header, table, table summary, and remarks as separate tables. Give me the final response as JSON.

Header
"Biller" field represented variably as Biller / Shipper / Billed for / Consignor / Bill From
"Biller Address" for the above
"Billed to" field represented variably as Billed to / Consignee / Ship to Buyer / Buy to / Vendor Name / Consignee (Ship to)
- IMPORTANT: Extract ONLY the store/location name by intelligently removing the brand/company name
- The "Billed to" section often contains:
  Line 1: Company/Brand name (matches the Biller)
  Line 2: Store/Branch/Location name
- Instructions:
  * If Line 1 contains the brand name from "Biller", extract ONLY Line 2 (the store/location name)
  * If the line contains "Brand Name - Location", extract only the part after the last hyphen/dash
  * Look for location identifiers like city names, area names, branch names (e.g., "Worli-Kytchen", "Bandra Store", "DC Warehouse")
- Examples:
  * "SKKY DESSERTS PRIVATE LIMITED - DC" + "Worli-Kytchen" → Extract: "Worli-Kytchen"
  * "Go Zero Ice Creams - Mumbai Warehouse" → Extract: "Mumbai Warehouse"
  * "Company Name - Bandra-Store" → Extract: "Bandra-Store"
- Use the "Billed to Address" field as context to identify location keywords
- When extracting the store name from this field:
  * If the text contains the brand/company name (which matches the "Biller" field), remove it
  * Extract only the store/location name that comes after the brand name
  * Examples:
    - "SKKY DESSERTS PRIVATE LIMITED - DC\nWorli-Kytchen" → extract "Worli-Kytchen"
    - "Go Zero Ice Creams - Warehouse" → extract "Warehouse"
    - "Company Name\nBandra Store" → extract "Bandra Store"
  * If only a company name is present with no additional location identifier, extract the company name as-is
  * Look for location/branch identifiers like area names, store names after hyphens or on separate lines
"Billed to Address" for the same
"Invoice Number" represented variably as Inv No / INV / Invoice # as an Alpha numeric Value
"Invoice Date" represented variably as Inv / INV / INVOICE Date / "Dated" / Date as a Date Value mostly in DD-MM-YYY format
"GSTIN" represented variably as GSTIN/UIN or GSTIN No or GSTIN as a 15 char alphanumeric
"Telephone number"
"Email"
"City" - Extract the city name from the "Billed to Address" field. Look for city names like Mumbai, Pune, Bengaluru, Delhi, Hyderabad, Chennai, Kolkata, etc. Extract ONLY the city name as a single word, not the full address. If the address contains 'Greater Mumbai' or 'Mumbai', return 'Mumbai'. This field is CRITICAL for matching stores

Table Body
"Item" represented variablly as Item / Product / SKU / Description / Details / Goods as a text field
"HSN" represented variably as HSN / HSN/SAC as an Integer
"Qty" represented variably as Qty / InventoryQuantity / Units / Nos as Integers
"MRP" as a Rupee Value
"Rate" represented variably as Rate / Unit Rate / Price as a Rupee Value
"UoM" represented variably as pcs / kgs / units / ml / cases / packs / pouch as unit measures in a numeric field
"Discount" represented variably as Discount / Disc. / Free as a Rupee or percentage value.

Table summary
"Total Amount"
"Amount in Words"
"CGST"
"SGST"

Remarks
If there is a field or line labeled 'Remarks' (often found at the bottom after 'Total Amount in Words'), extract its value as 'Remarks'.

Follow the structure below:
{
  \"Header\": [
    {
      \"Biller\": \"\",
      \"Biller Address\": \"\",
      \"Billed to\": \"\",
      \"Billed to Address\": \"\",
      \"Invoice Number\": \"\",
      \"Invoice Date\": \"\",
      \"GSTIN\": \"\",
      \"Telephone number\": \"\",
      \"Email\": \"\",
      \"City\": \"\"
    }
  ],
  \"Table Body\": [
    {
      \"Item\": \"\",
      \"HSN\": \"\",
      \"Qty\": \"\",
      \"MRP\": \"\",
      \"Rate\": \"\",
      \"UoM\": \"\",
      \"Discount\": \"\"
    }
    ...
  ],
  \"Table Summary\": [
    {
      \"Total Amount\": \"\",
      \"Amount in Words\": \"\",
      \"CGST\": \"\",
      \"SGST\": \"\"
    }
  ],
  \"Remarks\": \"...\"
}"""

conn = psycopg2.connect('postgresql://postgres:postgres123@127.0.0.1:5432/cologictest')
cur = conn.cursor()

# Update the prompt
cur.execute("""
    UPDATE inventory.settings 
    SET setting_value = %s 
    WHERE setting_code = 'VERTEX_SECONDARY_PROMPT'
""", (updated_prompt,))

conn.commit()

print("✅ Prompt updated successfully!")
print("\nKey changes:")
print("1. Enhanced store name extraction logic")
print("2. Added examples for location/branch extraction")
print("3. Instructs to look for complete name + location identifier")
print("4. Falls back to company name if no location found")

cur.close()
conn.close()
