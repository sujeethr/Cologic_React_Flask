import os
import re
import sys
import pandas as pd
import pdfplumber

def extract_text_from_pdf(pdf_path):
    """Extracts all text from a given PDF file."""
    with pdfplumber.open(pdf_path) as pdf:
        return "".join(page.extract_text() for page in pdf.pages)


def parse_invoice_data(text, pdf_path, folder_path):
    """Parses the text of an invoice to extract header and line item data."""
    
    # --- Header Extraction ---
    # Try multiple patterns for invoice number (most specific first)
    invoice_num_match = re.search(r"Invoice No\.\s*Dated\s*\n.*?(\d{4}/\d{2}-\d{2})", text, re.DOTALL) or \
                       re.search(r"Invoice No\.\s*Dated\s*\n.*?(BRAN/\d{2}-\d{2}/\d{4})", text, re.DOTALL) or \
                       re.search(r"Invoice #\s*:\s*(\S+)", text) or \
                       re.search(r"Invoice No\.\s*(\S+)", text)
    
    invoice_date_match = re.search(r"Invoice Date\s*:\s*(\S+)", text) or \
                        re.search(r"Delivery Date\s*(\S+)", text) or \
                        re.search(r"Invoice No\.\s*Dated\s*\n\S+\s+(\d{2}-\d{2}-\d{4})", text)
    
    due_date_match = re.search(r"Due Date\s*:\s*(\S+)", text)
    
    # Try multiple patterns for bill to / consignee
    bill_to_match = re.search(r"Bill To:\s*\n(.*?)\nGSTIN", text, re.DOTALL) or \
                   re.search(r"Consignee \(Ship to\).*?\n.*?\n(.*?)\n", text, re.DOTALL)
    
    bill_to_gstin_match = re.search(r"GSTIN - (\S+)", text) or \
                         re.search(r"GSTIN/UIN:\s*(\S+)", text)

    total_match = re.search(r"Total\s+([\d,]+\.\d{2})", text)
    cgst_match = re.search(r"CGST\s*\(.*?%\)\s*\(\+\)\s*([\d,]+\.\d{2})", text)
    sgst_match = re.search(r"SGST\s*\(.*?%\)\s*\(\+\)\s*([\d,]+\.\d{2})", text)
    net_amount_match = re.search(r"Net Amount\s*INR\s*([\d,]+\.\d{2})", text)

    invoice_num = invoice_num_match.group(1) if invoice_num_match else None
    invoice_date = invoice_date_match.group(1) if invoice_date_match else None
    
    header_data = {
        "Invoice #": invoice_num,
        "Invoice Date": invoice_date,
        "Due Date": due_date_match.group(1) if due_date_match else None,
        "Billed To": bill_to_match.group(1).strip() if bill_to_match else None,
        "Billed To GSTIN": bill_to_gstin_match.group(1) if bill_to_gstin_match else None,
        "Total": float(total_match.group(1).replace(",", "")) if total_match else 0.0,
        "CGST": float(cgst_match.group(1).replace(",", "")) if cgst_match else 0.0,
        "SGST": float(sgst_match.group(1).replace(",", "")) if sgst_match else 0.0,
        "Net Amount": float(net_amount_match.group(1).replace(",", "")) if net_amount_match else 0.0,
        "Source File": os.path.basename(pdf_path),
        "Folder Path": folder_path
    }
    
    # --- Line Item Extraction ---
    line_items_data = []
    # Try multiple patterns for line items section
    items_section_match = re.search(r"#\s*Description\s*Qty\s*Rate\s*Amount", text) or \
                         re.search(r"Sr\. No\.\s*SKU Code\s*Description of Goods\s*HSN/SAC\s*Quantity\s*Rate\s*Per\s*Amount", text) or \
                         re.search(r"Sr\. No\.\s*SKU Code\s*Description of Goods\s*HSN/SAC\s*Quantity\s*Outer\s*Qty\s*Rate\s*Per\s*Amount", text) or \
                         re.search(r"Sl\s*Description of Goods\s*HSN/SAC\s*Quantity\s*Rate per\s*Amount\s*No\.", text)
    
    if items_section_match:
        items_text = text[items_section_match.end():]
        # Look for end of items section
        total_match_pos = re.search(r"\n\s*Total", items_text) or \
                         re.search(r"\nCGST", items_text)
        if total_match_pos:
            items_text = items_text[:total_match_pos.start()]

        # Pattern for delivery challan format - multiple variations:
        # 1. Sr.No SKU Description HSN Qty Rate Unit Amount [Optional Outer]
        # 2. Sr.No SKU Description HSN Qty OuterQty Rate Unit Amount
        delivery_pattern_1 = re.compile(
            r"^(\d+)\s+(\d+)\s+(.+?)\s+(\d+)\s+(\d+(?:\.\d+)?)\s+([\d.]+)\s+nos\s+([\d.]+)(?:\s+\d+)?$",
            re.MULTILINE
        )
        
        delivery_pattern_2 = re.compile(
            r"^(\d+)\s+(\d+)\s+(.+?)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+nos\s+([\d.]+)$",
            re.MULTILINE
        )
        
        # Pattern for Tax Invoice format: LineNo Description HSN Qty unit Rate unit Amount
        tax_invoice_pattern = re.compile(
            r"^(\d+)\s+(.+?)\s+(\d+)\s+([\d.]+)\s+nos\s+([\d.]+)\s+nos\s+([\d.]+)$",
            re.MULTILINE
        )
        
        # Original patterns for regular invoices
        line_item_pattern = re.compile(
            r"^(\d+)\s+(.+?)\s+((?:\d{1,3},)*\d+\.\d{2})\s+((?:\d{1,3},)*\d+\.\d{2})$", 
            re.DOTALL | re.MULTILINE
        )
        
        line_item_pattern_alt = re.compile(
            r"^(\d+)\s+(.+?)\s+(\d+)\s+((?:\d{1,3},)*\d+\.\d{2})\s+((?:\d{1,3},)*\d+\.\d{2})$",
            re.DOTALL | re.MULTILINE
        )

        # Try delivery challan patterns first
        delivery_matches = list(delivery_pattern_1.finditer(items_text))
        if not delivery_matches:
            delivery_matches = list(delivery_pattern_2.finditer(items_text))
        
        # Try tax invoice pattern if delivery patterns fail
        tax_matches = []
        if not delivery_matches:
            tax_matches = list(tax_invoice_pattern.finditer(items_text))
            
        if delivery_matches:
            for match in delivery_matches:
                # Check which pattern matched based on number of groups
                if len(match.groups()) == 7:  # delivery_pattern_1
                    item_data = {
                        "Invoice #": invoice_num,
                        "Line #": int(match.group(1)),
                        "SKU": match.group(2),
                        "Description": match.group(3).strip(),
                        "HSN": match.group(4),
                        "Qty": float(match.group(5)),
                        "Rate": float(match.group(6)),
                        "Amount": float(match.group(7))
                    }
                else:  # delivery_pattern_2 (8 groups)
                    item_data = {
                        "Invoice #": invoice_num,
                        "Line #": int(match.group(1)),
                        "SKU": match.group(2),
                        "Description": match.group(3).strip(),
                        "HSN": match.group(4),
                        "Qty": float(match.group(5)),  # Main quantity
                        "Rate": float(match.group(7)),  # Rate (skipping outer qty)
                        "Amount": float(match.group(8))  # Amount
                    }
                line_items_data.append(item_data)
        elif tax_matches:
            for match in tax_matches:
                item_data = {
                    "Invoice #": invoice_num,
                    "Line #": int(match.group(1)),
                    "SKU": None,  # Tax invoices don't have separate SKU field
                    "Description": match.group(2).strip(),
                    "HSN": match.group(3),
                    "Qty": float(match.group(4)),
                    "Rate": float(match.group(5)),
                    "Amount": float(match.group(6))
                }
                line_items_data.append(item_data)
        else:
            # Fall back to original patterns
            cleaned_text = re.sub(r'\s*\n\s*', '\n', items_text).strip()
            
            all_matches = list(line_item_pattern_alt.finditer(cleaned_text)) + list(line_item_pattern.finditer(cleaned_text))
            all_matches.sort(key=lambda m: m.start())
            
            processed_matches = []
            for match in all_matches:
                if any(m.start() <= match.start() and m.end() >= match.end() for m in processed_matches if m != match):
                    continue
                processed_matches.append(match)

                raw_desc = " ".join(match.group(2).split())

                item_data = {
                    "Invoice #": invoice_num,
                    "Line #": int(match.group(1)),
                    "Description": raw_desc,
                }

                if len(match.groups()) == 5: # Matched alt pattern with Qty
                    item_data["Qty"] = int(match.group(3))
                    item_data["Rate"] = float(match.group(4).replace(",", ""))
                    item_data["Amount"] = float(match.group(5).replace(",", ""))
                else: # Matched standard pattern
                    item_data["Qty"] = 1 # Default Qty
                    item_data["Rate"] = float(match.group(3).replace(",", ""))
                    item_data["Amount"] = float(match.group(4).replace(",", ""))
                
                line_items_data.append(item_data)
            
    return header_data, line_items_data


def process_pdfs_in_folder(root_folder_path):
    """
    Processes all PDF files recursively in a folder structure, extracts invoice data,
    and saves it to two CSV files: headers.csv and line_items.csv.
    """
    all_headers = []
    all_line_items = []

    # Use os.walk to recursively process all subfolders
    for root, dirs, files in os.walk(root_folder_path):
        for filename in files:
            if filename.lower().endswith(".pdf"):
                pdf_path = os.path.join(root, filename)
                # Calculate relative folder path from the root folder
                relative_path = os.path.relpath(root, root_folder_path)
                if relative_path == ".":
                    folder_path = ""
                else:
                    folder_path = relative_path.replace("\\", "/")
                
                print(f"Processing {filename} in {folder_path}...")
                try:
                    text = extract_text_from_pdf(pdf_path)
                    header, line_items = parse_invoice_data(text, pdf_path, folder_path)
                    
                    if header.get("Invoice #"):
                        all_headers.append(header)
                        all_line_items.extend(line_items)
                    else:
                        print(f"  - Could not find Invoice # in {filename}. Skipping.")

                except Exception as e:
                    print(f"  - Error processing {filename}: {e}")

    if not all_headers:
        print("No data was extracted. Exiting.")
        return

    # Create DataFrames
    headers_df = pd.DataFrame(all_headers)
    line_items_df = pd.DataFrame(all_line_items)

    # Define output file paths with folder name
    output_folder = os.path.dirname(root_folder_path)
    folder_name = os.path.basename(root_folder_path)
    headers_csv_path = os.path.join(output_folder, f"{folder_name}_headers.csv")
    line_items_csv_path = os.path.join(output_folder, f"{folder_name}_line_items.csv")

    # Save to CSV
    headers_df.to_csv(headers_csv_path, index=False)
    print(f"\nHeader data saved to {headers_csv_path}")

    if not line_items_df.empty:
        line_items_df.to_csv(line_items_csv_path, index=False)
        print(f"Line item data saved to {line_items_csv_path}")
    else:
        print("No line items were found to save.")


if __name__ == "__main__":
    """
    This script extracts structured data from PDF invoices located in a specified folder structure.
    
    **Prerequisites:**
    You must have the following Python libraries installed:
    - pandas
    - pdfplumber
    
    You can install them using pip:
    pip install pandas pdfplumber
    
    **How to Run:**
    1. Save this script as `pdf_processor.py`.
    2. Organize your PDF invoices in a folder structure.
    3. Run the script from your terminal, passing the root folder path as an argument:
       python pdf_processor.py "C:\\path\\to\\your\\pdf\\folder"
    
    The script will:
    - Process all PDF files recursively through all subfolders
    - Generate two CSV files in the parent directory of your PDF folder:
      * `headers.csv`: Contains one row for each invoice with summary data and folder path
      * `line_items.csv`: Contains one row for each line item from all invoices
    """
    print("PDF Invoice Extractor")
    print("---------------------\n")
    
    if len(sys.argv) != 2:
        print("Usage: python pdf_processor.py \"<path_to_pdf_folder>\"")
        sys.exit(1)
        
    pdf_folder_path = sys.argv[1]
    
    if os.path.isdir(pdf_folder_path):
        process_pdfs_in_folder(pdf_folder_path)
    else:
        print(f"\nError: The path '{pdf_folder_path}' is not a valid directory.")
        print("Please run the script again and provide a correct folder path.")
