import psycopg2

# Optimized prompt with compact bounding box format to avoid truncation
updated_prompt = """Extract the following fields from the uploaded document and tabulate it: header, table, table summary, and remarks as separate tables. 

IMPORTANT: For each extracted field, include COMPACT bounding box coordinates in this format:
"field": {"v": "value", "b": [x, y, w, h, p]}

Where:
- v = value (extracted text)
- b = [x, y, width, height, page] in normalized 0.0-1.0 range
- x: horizontal position (0=left, 1=right)
- y: vertical position (0=top, 1=bottom)
- w: width of box (fraction of page width)
- h: height of box (fraction of page height)
- p: page number (1-indexed)

If a field is not found, use: {"v": null, "b": [0, 0, 0, 0, 1]}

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
"Billed to Address" for the same
"Invoice Number" represented variably as Inv No / INV / Invoice # as an Alpha numeric Value
"Invoice Date" represented variably as Inv / INV / INVOICE Date / "Dated" / Date as a Date Value mostly in DD-MM-YYY format
"GSTIN" represented variably as GSTIN/UIN or GSTIN No or GSTIN as a 15 char alphanumeric
"City" - Extract the city name from the "Billed to Address" field. Look for city names like Mumbai, Pune, Bengaluru, Delhi, Hyderabad, Chennai, Kolkata, etc. Extract ONLY the city name as a single word, not the full address. If the address contains 'Greater Mumbai' or 'Mumbai', return 'Mumbai'. This field is CRITICAL for matching stores

Table Body (extract only these key fields to reduce size)
"Item" represented variablly as Item / Product / SKU / Description / Details / Goods as a text field
"HSN" represented variably as HSN / HSN/SAC as an Integer
"Qty" represented variably as Qty / InventoryQuantity / Units / Nos as Integers
"Rate" represented variably as Rate / Unit Rate / Price as a Rupee Value

Table summary
"Total Amount"
"CGST"
"SGST"

Remarks
If there is a field or line labeled 'Remarks' (often found at the bottom after 'Total Amount in Words'), extract its value as 'Remarks'.

Follow the COMPACT structure below:
{
  "Header": {
    "Biller": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Biller Address": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Billed to": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Billed to Address": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Invoice Number": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Invoice Date": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "GSTIN": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "City": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
  },
  "Table Body": [
    {
      "Item": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
      "HSN": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
      "Qty": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
      "Rate": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
    }
  ],
  "Table Summary": {
    "Total Amount": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "CGST": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "SGST": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
  },
  "Remarks": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
}

CRITICAL:
1. Use COMPACT format: "b": [x, y, w, h, p] NOT {"x": x, "y": y, ...}
2. Use "v" for value NOT "value"
3. Extract ONLY Item, HSN, Qty, Rate from table (skip MRP, UoM, Discount to reduce size)
4. Ensure valid JSON - close all brackets properly
5. Omit optional fields like Telephone, Email to save space
"""

conn = psycopg2.connect('postgresql://postgres:postgres123@127.0.0.1:5432/cologictest')
cur = conn.cursor()

# Update the prompt
cur.execute("""
    UPDATE inventory.settings 
    SET setting_value = %s 
    WHERE setting_code = 'VERTEX_SECONDARY_PROMPT'
""", (updated_prompt,))

conn.commit()

print("✅ Optimized prompt updated successfully!")
print("\nKey changes:")
print("1. ✅ COMPACT bbox format: [x, y, w, h, p] instead of verbose objects")
print("2. ✅ Reduced table fields: Only Item, HSN, Qty, Rate (not MRP, UoM, Discount)")
print("3. ✅ Omitted optional fields: Telephone, Email")
print("4. ✅ Increased max_output_tokens to 8192 in vertex_client.py")
print("5. ✅ Shorter keys: 'v' for value, 'b' for bbox")
print("\n📦 Compact Response Format:")
print('   "Biller": {"v": "Company Name", "b": [0.1, 0.05, 0.3, 0.02, 1]}')
print("\n💡 This reduces response size by ~60% to prevent truncation")

cur.close()
conn.close()
