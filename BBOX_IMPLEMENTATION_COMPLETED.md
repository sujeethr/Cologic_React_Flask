# Bounding Box Implementation - Completed Changes

## 🎯 Overview
Implemented bounding box extraction from Vertex AI Gemini 2.0 Flash to enable visual validation of extracted invoice data by highlighting regions in the PDF.

---

## ✅ Completed Backend Changes

### 1. Updated Vertex AI Prompt (`update_store_prompt_with_bbox.py`)
**Purpose**: Request bounding box coordinates for all extracted fields

**Key Changes**:
- ✅ Added bounding box structure to prompt
- ✅ Specified normalized coordinates (0.0-1.0 range)
- ✅ Requested page numbers for multi-page support
- ✅ Maintained store name extraction logic

**New Response Structure**:
```json
{
  "Header": [{
    "Biller": {
      "value": "Company Name",
      "bbox": {"x": 0.1, "y": 0.05, "width": 0.3, "height": 0.02, "page": 1}
    },
    ...
  }],
  "Table Body": [{
    "Item": {
      "value": "Product Name",
      "bbox": {"x": 0.1, "y": 0.3, "width": 0.4, "height": 0.02, "page": 1}
    },
    ...
  }],
  ...
}
```

**To Apply**:
```bash
cd backend
python update_store_prompt_with_bbox.py
```

---

### 2. Enhanced Invoice Parser (`services/vertex_ai/invoice_parser.py`)
**Purpose**: Parse and preserve bounding box data from AI response

**Key Changes**:
- ✅ Added `get_header_with_bbox()` method
- ✅ Added `get_summary_with_bbox()` method
- ✅ Updated `get_header()` and `get_summary()` to handle both formats
- ✅ Added `_extract_bounding_boxes()` method
- ✅ Updated `_parse_line_items()` to handle bbox format
- ✅ Added `bounding_boxes` property to `InvoiceDataModel`
- ✅ Included bounding boxes in `to_dict()` output

**Backward Compatibility**:
- ✅ Supports old format (direct string values)
- ✅ Supports new format (with bbox objects)
- ✅ Gracefully handles missing bbox data

---

### 3. Updated Invoice Upload Route (`routes/invoice_upload.py`)
**Purpose**: Include bounding box data in API response

**Key Changes**:
- ✅ Added bounding box logging
- ✅ Included `bounding_boxes` in JSON response
- ✅ Logs number of bboxes extracted

**Response Format**:
```json
{
  "upload_id": "...",
  "status": "completed",
  "data": {...},
  "matched_data": {...},
  "bounding_boxes": {
    "header": {
      "Biller": {"x": 0.1, "y": 0.05, ...},
      "Invoice Number": {...}
    },
    "line_items": [
      {
        "Item": {...},
        "Qty": {...}
      }
    ],
    "summary": {
      "Total Amount": {...}
    }
  }
}
```

---

## 🧪 Testing Instructions

### Step 1: Update the Prompt
```bash
cd backend
python update_store_prompt_with_bbox.py
```

**Expected Output**:
```
✅ Prompt updated successfully with bounding box extraction!

Key changes:
1. ✅ Added bounding box coordinate extraction for ALL fields
2. ✅ Normalized coordinates (0.0-1.0 range)
3. ✅ Page number tracking for multi-page documents
4. ✅ Maintained store name extraction logic
5. ✅ Table cells have individual bounding boxes
```

### Step 2: Test with Sample Invoice
1. Upload a test invoice through the UI
2. Check backend console for logs

**Expected Logs**:
```
✅ Parsed JSON successfully. Keys: ['Header', 'Table Body', 'Table Summary', 'Remarks']
📍 Extracted bounding boxes: 10 header, 5 line items, 4 summary
📍 Bounding Boxes: 10 header, 5 line items, 4 summary
```

### Step 3: Inspect API Response
Check the `/process-invoice/<upload_id>` response:
```bash
curl http://localhost:5000/api/invoice/process-invoice/<upload_id>
```

**Look for**:
```json
{
  "bounding_boxes": {
    "header": {
      "Biller": {
        "x": 0.123,
        "y": 0.045,
        "width": 0.234,
        "height": 0.023,
        "page": 1
      }
    }
  }
}
```

---

## 🎨 Next Steps: Frontend Implementation

### Phase 1: Enhanced PDF Viewer Component

Create `frontend/src/components/PDFViewerWithOverlay.tsx`:

```typescript
import React, { useState } from 'react';
import { Document, Page, pdfjs } from 'react-pdf';
import 'react-pdf/dist/esm/Page/AnnotationLayer.css';
import 'react-pdf/dist/esm/Page/TextLayer.css';

// Configure PDF.js worker
pdfjs.GlobalWorkerOptions.workerSrc = `//cdnjs.cloudflare.com/ajax/libs/pdf.js/${pdfjs.version}/pdf.worker.min.js`;

interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
  page: number;
}

interface PDFViewerWithOverlayProps {
  fileUrl: string;
  boundingBoxes?: {
    header: Record<string, BoundingBox>;
    line_items: Record<string, BoundingBox>[];
    summary: Record<string, BoundingBox>;
  };
  highlightedField?: string;
  highlightedLineItem?: number;
}

export const PDFViewerWithOverlay: React.FC<PDFViewerWithOverlayProps> = ({
  fileUrl,
  boundingBoxes,
  highlightedField,
  highlightedLineItem
}) => {
  const [pageWidth, setPageWidth] = useState(0);
  const [pageHeight, setPageHeight] = useState(0);
  const [numPages, setNumPages] = useState<number>(0);
  
  const convertBBoxToPixels = (bbox: BoundingBox) => ({
    x: bbox.x * pageWidth,
    y: bbox.y * pageHeight,
    width: bbox.width * pageWidth,
    height: bbox.height * pageHeight
  });
  
  const renderHighlight = (bbox: BoundingBox, isActive: boolean) => {
    const pixels = convertBBoxToPixels(bbox);
    
    return (
      <rect
        x={pixels.x}
        y={pixels.y}
        width={pixels.width}
        height={pixels.height}
        fill={isActive ? 'rgba(66, 153, 225, 0.3)' : 'transparent'}
        stroke={isActive ? '#4299e1' : 'transparent'}
        strokeWidth={2}
        className={`bbox-highlight ${isActive ? 'active' : ''}`}
      />
    );
  };
  
  return (
    <div className="pdf-viewer-with-overlay">
      <Document
        file={fileUrl}
        onLoadSuccess={({ numPages }) => setNumPages(numPages)}
      >
        <Page 
          pageNumber={1}
          onLoadSuccess={({ width, height }) => {
            setPageWidth(width);
            setPageHeight(height);
          }}
        />
      </Document>
      
      {/* SVG Overlay for bounding boxes */}
      {boundingBoxes && (
        <svg
          className="bbox-overlay"
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            width: pageWidth,
            height: pageHeight,
            pointerEvents: 'none'
          }}
        >
          {/* Header field highlights */}
          {Object.entries(boundingBoxes.header).map(([field, bbox]) => (
            <g key={field}>
              {renderHighlight(bbox, highlightedField === field)}
            </g>
          ))}
          
          {/* Line item highlights */}
          {boundingBoxes.line_items.map((item, idx) => {
            const isHighlighted = highlightedLineItem === idx;
            return Object.entries(item).map(([field, bbox]) => (
              <g key={`item-${idx}-${field}`}>
                {renderHighlight(bbox, isHighlighted)}
              </g>
            ));
          })}
          
          {/* Summary field highlights */}
          {Object.entries(boundingBoxes.summary).map(([field, bbox]) => (
            <g key={field}>
              {renderHighlight(bbox, highlightedField === field)}
            </g>
          ))}
        </svg>
      )}
      
      <style jsx>{`
        .pdf-viewer-with-overlay {
          position: relative;
          overflow: auto;
        }
        
        .bbox-highlight {
          transition: all 0.2s ease-in-out;
        }
        
        .bbox-highlight.active {
          animation: pulse-bbox 1s ease-in-out infinite;
        }
        
        @keyframes pulse-bbox {
          0%, 100% { opacity: 0.3; }
          50% { opacity: 0.6; }
        }
      `}</style>
    </div>
  );
};
```

### Phase 2: Update SecondaryOrderForm

Add hover handlers to form fields:

```typescript
// Add state
const [hoveredField, setHoveredField] = useState<string | null>(null);
const [hoveredLineItem, setHoveredLineItem] = useState<number | null>(null);
const [boundingBoxes, setBoundingBoxes] = useState<any>(null);

// Store bounding boxes from API
useEffect(() => {
  if (prefillData && prefillData.boundingBoxes) {
    setBoundingBoxes(prefillData.boundingBoxes);
  }
}, [prefillData]);

// Add hover handlers
<TextField
  label="Brand *"
  onMouseEnter={() => setHoveredField('Biller')}
  onMouseLeave={() => setHoveredField(null)}
  // ... other props
/>

// Replace PDFViewer with overlay version
<PDFViewerWithOverlay
  fileUrl={invoiceUrl}
  boundingBoxes={boundingBoxes}
  highlightedField={hoveredField}
  highlightedLineItem={hoveredLineItem}
/>
```

### Phase 3: Install Dependencies

```bash
cd frontend
npm install react-pdf
npm install --save-dev @types/react-pdf
```

---

## 📊 Expected Behavior

### When User Hovers Over Form Fields:
1. **Brand Field** → Highlights "Biller" region in PDF
2. **Store Field** → Highlights "Billed to" region
3. **Invoice Number** → Highlights invoice number location
4. **Product Row** → Highlights entire row in table
5. **Total Amount** → Highlights total in summary section

### Visual Feedback:
- Blue highlight box appears on PDF
- Smooth fade-in/fade-out animation
- Pulsing effect to draw attention
- Maintains highlight while hovering

---

## ⚠️ Important Notes

### 1. Gemini May Not Provide Bounding Boxes
If after testing you find that Gemini doesn't return bounding box data:

**Fallback Option: Use Document AI API**
```python
from google.cloud import documentai_v1 as documentai

# Document AI provides guaranteed bounding box support
# See BOUNDING_BOX_IMPLEMENTATION_PLAN.md for details
```

### 2. Coordinate System
- **X-axis**: 0.0 (left edge) to 1.0 (right edge)
- **Y-axis**: 0.0 (top edge) to 1.0 (bottom edge)
- **Coordinates are normalized** - independent of PDF resolution

### 3. Multi-Page Support
- Each bounding box has a `page` property (1-indexed)
- Frontend should render highlights on correct page
- Consider adding page navigation

---

## 🔍 Debugging

### If Bounding Boxes Not Appearing:

1. **Check Backend Logs**:
```bash
# Look for this log line
📍 Extracted bounding boxes: X header, Y line items, Z summary
```

2. **Inspect API Response**:
```bash
curl http://localhost:5000/api/invoice/process-invoice/<upload_id> | jq '.bounding_boxes'
```

3. **Check Gemini Response**:
```bash
# Look for bbox data in Vertex AI response logs
{"value": "...", "bbox": {...}}
```

4. **If No Bounding Boxes in Response**:
- Gemini may not support bbox extraction
- Consider switching to Document AI
- See `test_bbox_capabilities.py` for testing

---

## 📝 Summary

✅ **Backend Ready**: Prompt updated, parser enhanced, API response includes bboxes
⏳ **Frontend Pending**: Need to create overlay component and add hover handlers
🧪 **Testing Required**: Upload invoice to verify Gemini returns bbox data

**Next Action**: Run `python update_store_prompt_with_bbox.py` and test with a sample invoice!
