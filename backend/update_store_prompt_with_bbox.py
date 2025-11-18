import psycopg2

# Enhanced prompt with bounding box extraction
updated_prompt = """Extract the following fields from the uploaded document and tabulate it: header, table, table summary, and remarks as separate tables. 

IMPORTANT: For each extracted field, include the bounding box coordinates showing where the data was found in the document.

Bounding Box Format:
- Provide normalized coordinates (0.0 to 1.0 range)
- x: horizontal position from left edge (0 = left, 1 = right)
- y: vertical position from top edge (0 = top, 1 = bottom)
- width: width of the bounding box (as fraction of page width)
- height: height of the bounding box (as fraction of page height)
- page: page number where the field appears (1-indexed)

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

Follow the structure below (including bounding boxes for each field):
{
  "Header": [
    {
      "Biller": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Biller Address": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Billed to": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Billed to Address": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Invoice Number": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Invoice Date": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "GSTIN": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Telephone number": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Email": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "City": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      }
    }
  ],
  "Table Body": [
    {
      "Item": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "HSN": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Qty": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "MRP": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Rate": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "UoM": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Discount": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      }
    }
  ],
  "Table Summary": [
    {
      "Total Amount": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "Amount in Words": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "CGST": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      },
      "SGST": {
        "value": "",
        "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
      }
    }
  ],
  "Remarks": {
    "value": "",
    "bbox": {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0, "page": 1}
  }
}

CRITICAL INSTRUCTIONS:
1. ALWAYS include bounding box coordinates for EVERY extracted field
2. Use normalized coordinates (0.0 to 1.0 range) relative to page dimensions
3. If a field spans multiple lines, use a bounding box that encompasses all lines
4. For table rows, each cell should have its own bounding box
5. Multi-page documents: Specify correct page number for each field
6. If a field is not found, still include it with empty value and null bbox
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

print("✅ Prompt updated successfully with bounding box extraction!")
print("\nKey changes:")
print("1. ✅ Added bounding box coordinate extraction for ALL fields")
print("2. ✅ Normalized coordinates (0.0-1.0 range)")
print("3. ✅ Page number tracking for multi-page documents")
print("4. ✅ Maintained store name extraction logic")
print("5. ✅ Table cells have individual bounding boxes")
print("\n📦 Response Structure:")
print("   Each field now returns: {value: '...', bbox: {x, y, width, height, page}}")
print("\n🎯 Next Steps:")
print("   1. Test with a sample invoice")
print("   2. Verify Gemini returns bounding box data")
print("   3. Update invoice_parser.py to extract bbox data")
print("   4. Create PDFViewerWithOverlay component")

cur.close()
conn.close()
