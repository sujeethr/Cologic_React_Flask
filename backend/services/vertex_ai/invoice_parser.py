"""
Invoice Data Parser
Parses AI response JSON into structured invoice data
"""
import json
import re
from typing import Dict, List, Any, Optional
from datetime import datetime


class InvoiceParser:
    """Parses AI response JSON into structured data"""
    
    def __init__(self, json_string: str):
        """
        Initialize parser with AI response JSON
        
        Args:
            json_string: JSON string from Vertex AI
        """
        import logging
        logger = logging.getLogger(__name__)
        
        # Clean the JSON string
        cleaned = json_string.replace("```json", "").replace("```", "").strip()
        
        try:
            self.data = json.loads(cleaned)
            logger.info(f"✅ Parsed JSON successfully. Keys: {list(self.data.keys())}")
        except json.JSONDecodeError as e:
            logger.error(f"❌ JSON parse error: {str(e)}")
            logger.error(f"FULL RESPONSE (length: {len(cleaned)} chars):")
            logger.error(cleaned)
            raise ValueError(f"Invalid JSON from AI: {str(e)}")
    
    def get_header(self, key: str) -> Optional[str]:
        """Extract header field value (supports old, verbose bbox, and compact bbox formats)"""
        try:
            if 'Header' in self.data and self.data['Header']:
                header = self.data['Header'][0] if isinstance(
                    self.data['Header'], list
                ) else self.data['Header']
                
                field = header.get(key)
                # Compact format: {"v": "...", "b": [...]}
                if isinstance(field, dict) and 'v' in field:
                    return field['v']
                # Verbose format: {"value": "...", "bbox": {...}}
                if isinstance(field, dict) and 'value' in field:
                    return field['value']
                # Old format: direct string value
                return field
        except (KeyError, IndexError, AttributeError):
            return None
        return None
    
    def get_header_with_bbox(self, key: str) -> Optional[Dict[str, Any]]:
        """Extract header field with bounding box data (supports compact and verbose formats)"""
        try:
            if 'Header' in self.data and self.data['Header']:
                header = self.data['Header'][0] if isinstance(
                    self.data['Header'], list
                ) else self.data['Header']
                
                field = header.get(key)
                # Compact format: {"v": "...", "b": [x, y, w, h, p]}
                if isinstance(field, dict) and 'v' in field and 'b' in field:
                    bbox_array = field['b']
                    return {
                        'value': field['v'],
                        'bbox': {
                            'x': bbox_array[0],
                            'y': bbox_array[1],
                            'width': bbox_array[2],
                            'height': bbox_array[3],
                            'page': bbox_array[4]
                        } if bbox_array and len(bbox_array) >= 5 else None
                    }
                # Verbose format: {"value": "...", "bbox": {...}}
                if isinstance(field, dict) and 'value' in field:
                    return field
                # Old format: convert to new format without bbox
                if field:
                    return {'value': field, 'bbox': None}
        except (KeyError, IndexError, AttributeError):
            return None
        return None
    
    def get_summary(self, key: str) -> Optional[str]:
        """Extract summary field value (supports old, verbose bbox, and compact bbox formats)"""
        try:
            # Try both "Table Summary" (new format) and "TableSummary" (old format)
            summary_key = None
            if 'Table Summary' in self.data:
                summary_key = 'Table Summary'
            elif 'TableSummary' in self.data:
                summary_key = 'TableSummary'
            
            if summary_key and self.data[summary_key]:
                summary = self.data[summary_key][0] if isinstance(
                    self.data[summary_key], list
                ) else self.data[summary_key]
                
                field = summary.get(key)
                # Compact format: {"v": "...", "b": [...]}
                if isinstance(field, dict) and 'v' in field:
                    return field['v']
                # Verbose format: {"value": "...", "bbox": {...}}
                if isinstance(field, dict) and 'value' in field:
                    return field['value']
                # Old format: direct string value
                return field
        except (KeyError, IndexError, AttributeError):
            return None
        return None
    
    def get_summary_with_bbox(self, key: str) -> Optional[Dict[str, Any]]:
        """Extract summary field with bounding box data (supports compact and verbose formats)"""
        try:
            summary_key = None
            if 'Table Summary' in self.data:
                summary_key = 'Table Summary'
            elif 'TableSummary' in self.data:
                summary_key = 'TableSummary'
            
            if summary_key and self.data[summary_key]:
                summary = self.data[summary_key][0] if isinstance(
                    self.data[summary_key], list
                ) else self.data[summary_key]
                
                field = summary.get(key)
                # Compact format: {"v": "...", "b": [x, y, w, h, p]}
                if isinstance(field, dict) and 'v' in field and 'b' in field:
                    bbox_array = field['b']
                    return {
                        'value': field['v'],
                        'bbox': {
                            'x': bbox_array[0],
                            'y': bbox_array[1],
                            'width': bbox_array[2],
                            'height': bbox_array[3],
                            'page': bbox_array[4]
                        } if bbox_array and len(bbox_array) >= 5 else None
                    }
                # Verbose format: {"value": "...", "bbox": {...}}
                if isinstance(field, dict) and 'value' in field:
                    return field
                # Old format: convert to new format without bbox
                if field:
                    return {'value': field, 'bbox': None}
        except (KeyError, IndexError, AttributeError):
            return None
        return None
    
    def get_table_body_rows(self) -> List[Dict[str, str]]:
        """Extract all table body rows"""
        try:
            # Try both "Table Body" (new format) and "TableBody" (old format)
            if 'Table Body' in self.data and self.data['Table Body']:
                return self.data['Table Body']
            elif 'TableBody' in self.data and self.data['TableBody']:
                return self.data['TableBody']
            return []
        except (KeyError, AttributeError):
            return []
    
    def get_remarks(self) -> Optional[str]:
        """Extract remarks field (top-level in new format)"""
        try:
            if 'Remarks' in self.data:
                return self.data['Remarks']
        except (KeyError, AttributeError):
            pass
        return None
    
    def get_table_values(self, key: str) -> List[str]:
        """Extract specific column values from table"""
        values = []
        for row in self.get_table_body_rows():
            if key in row:
                values.append(row[key])
        return values


class InvoiceDataModel:
    """Structured invoice data model"""
    
    def __init__(self, parser: InvoiceParser):
        """
        Initialize model from parser
        
        Args:
            parser: InvoiceParser instance
        """
        self.parser = parser
        
        # Header fields
        self.biller = parser.get_header("Biller")
        self.invoice_number = parser.get_header("Invoice Number")
        self.invoice_date = self._parse_date(parser.get_header("Invoice Date"))
        self.billed_to = parser.get_header("Billed to")
        self.billed_to_address = parser.get_header("Billed to Address")
        self.city = parser.get_header("City")
        
        # Summary fields
        self.total_amount = self._parse_amount(parser.get_summary("Total Amount"))
        # Try remarks from summary first, then top-level
        self.remarks = parser.get_summary("Remarks") or parser.get_remarks()
        
        # Line items
        self.line_items = self._parse_line_items()
        
        # Bounding boxes - extract with bbox data
        self.bounding_boxes = self._extract_bounding_boxes()
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[str]:
        """Parse date string to dd/MM/yyyy format"""
        if not date_str:
            return None
        
        try:
            # Try parsing various date formats
            for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%Y/%m/%d']:
                try:
                    dt = datetime.strptime(date_str.strip(), fmt)
                    return dt.strftime('%d/%m/%Y')
                except ValueError:
                    continue
            
            # If no format matches, return as-is
            return date_str
        except Exception:
            return date_str
    
    def _parse_amount(self, amount_str: Optional[str]) -> Optional[float]:
        """Parse amount string to float"""
        if not amount_str:
            return None
        
        try:
            # Remove currency symbols, commas, etc.
            cleaned = re.sub(r'[^\d.]', '', str(amount_str))
            if cleaned:
                return float(cleaned)
            return None
        except (ValueError, TypeError):
            return None
    
    def _parse_quantity(self, qty_str: Optional[str]) -> Optional[float]:
        """Parse quantity string to float"""
        if not qty_str:
            return None
        
        try:
            cleaned = re.sub(r'[^\d.]', '', str(qty_str))
            if cleaned:
                return float(cleaned)
            return None
        except (ValueError, TypeError):
            return None
    
    def _parse_line_items(self) -> List[Dict[str, Any]]:
        """Parse table body rows into line items"""
        import logging
        logger = logging.getLogger(__name__)
        
        items = []
        rows = self.parser.get_table_body_rows()
        logger.info(f"📦 Parsing {len(rows)} line items from Table Body")
        
        for row in rows:
            # Handle old format (direct values), verbose bbox, and compact bbox
            def get_value(field):
                val = row.get(field, '')
                # Compact format: {"v": "...", "b": [...]}
                if isinstance(val, dict) and 'v' in val:
                    return val['v']
                # Verbose format: {"value": "...", "bbox": {...}}
                if isinstance(val, dict) and 'value' in val:
                    return val['value']
                # Old format: direct value
                return val
            
            item = {
                'product_name': get_value('Item'),
                'barcode': get_value('barcode'),
                'quantity': self._parse_quantity(get_value('Qty')),
                'rate': self._parse_amount(get_value('Rate')),
                'manufacturing_date': self._parse_date(get_value('ManufacturingDate')),
                'expiry_date': self._parse_date(get_value('ExpiryDate'))
            }
            items.append(item)
        
        return items
    
    def _extract_bounding_boxes(self) -> Dict[str, Any]:
        """Extract bounding box data from parsed response (handles compact and verbose formats)"""
        import logging
        logger = logging.getLogger(__name__)
        
        bbox_data = {
            'header': {},
            'line_items': [],
            'summary': {}
        }
        
        # Extract header bounding boxes
        header_fields = ['Biller', 'Biller Address', 'Billed to', 'Billed to Address', 
                        'Invoice Number', 'Invoice Date', 'GSTIN', 'City']
        for field in header_fields:
            field_data = self.parser.get_header_with_bbox(field)
            if field_data and field_data.get('bbox'):
                bbox_data['header'][field] = field_data['bbox']
        
        # Extract line item bounding boxes (handles both compact and verbose formats)
        rows = self.parser.get_table_body_rows()
        for row in rows:
            row_bboxes = {}
            for field in ['Item', 'HSN', 'Qty', 'Rate']:  # Reduced fields for compact format
                field_val = row.get(field)
                
                # Compact format: {"v": "...", "b": [x, y, w, h, p]}
                if isinstance(field_val, dict) and 'b' in field_val:
                    bbox_array = field_val['b']
                    if bbox_array and len(bbox_array) >= 5:
                        row_bboxes[field] = {
                            'x': bbox_array[0],
                            'y': bbox_array[1],
                            'width': bbox_array[2],
                            'height': bbox_array[3],
                            'page': bbox_array[4]
                        }
                # Verbose format: {"value": "...", "bbox": {...}}
                elif isinstance(field_val, dict) and field_val.get('bbox'):
                    row_bboxes[field] = field_val['bbox']
            
            if row_bboxes:
                bbox_data['line_items'].append(row_bboxes)
        
        # Extract summary bounding boxes
        summary_fields = ['Total Amount', 'CGST', 'SGST']  # Reduced fields
        for field in summary_fields:
            field_data = self.parser.get_summary_with_bbox(field)
            if field_data and field_data.get('bbox'):
                bbox_data['summary'][field] = field_data['bbox']
        
        logger.info(f"📍 Extracted bounding boxes: {len(bbox_data['header'])} header, {len(bbox_data['line_items'])} line items, {len(bbox_data['summary'])} summary")
        
        return bbox_data
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'header': {
                'biller': self.biller,
                'invoice_number': self.invoice_number,
                'invoice_date': self.invoice_date,
                'billed_to': self.billed_to,
                'billed_to_address': self.billed_to_address,
                'city': self.city
            },
            'summary': {
                'total_amount': self.total_amount,
                'remarks': self.remarks
            },
            'line_items': self.line_items,
            'bounding_boxes': self.bounding_boxes
        }
