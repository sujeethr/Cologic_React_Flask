# Bounding Box Implementation Plan
## Goal: Replicate Google Document AI Visual Validation Feature

### Overview
Enable visual validation of extracted invoice data by:
1. Extracting bounding box coordinates from Vertex AI
2. Overlaying highlights on the PDF when hovering over extracted fields
3. Providing visual confirmation of extraction accuracy

---

## Phase 1: Modify Vertex AI Prompt

### Current Issue
The current prompt doesn't request bounding box/layout information from Gemini.

### Solution
Vertex AI's Gemini models automatically provide layout information in the response when processing documents. We need to:

1. **Update the prompt** to explicitly request layout information
2. **Request structured output** with bounding boxes

### Updated Prompt Structure
```
For each extracted field, include the bounding box coordinates in normalized form (0-1 range):
{
  "value": "extracted_text",
  "bounding_box": {
    "x": 0.123,  // normalized x coordinate (0-1)
    "y": 0.456,  // normalized y coordinate (0-1)
    "width": 0.234,  // normalized width (0-1)
    "height": 0.067   // normalized height (0-1)
  }
}
```

**Note**: Gemini 2.0 Flash provides layout information through its native document understanding capabilities. We may need to use the **Document AI API** instead if Gemini doesn't provide bounding boxes in the JSON response.

---

## Phase 2: Backend Changes

### Files to Modify

#### 1. `update_store_prompt.py`
Add bounding box request to the prompt:
```python
updated_prompt = """Extract the following fields from the uploaded document...

For EACH extracted field, provide the bounding box coordinates in normalized form (0-1 range):
- x: left position (0 = left edge, 1 = right edge)
- y: top position (0 = top edge, 1 = bottom edge)  
- width: box width (as fraction of page width)
- height: box height (as fraction of page height)

Structure each field as:
{
  "value": "extracted_text",
  "bbox": {
    "x": 0.0,
    "y": 0.0,
    "width": 0.0,
    "height": 0.0,
    "page": 1
  }
}
"""
```

#### 2. `backend/services/vertex_ai/invoice_parser.py`
Update to preserve bounding box data:
```python
class InvoiceDataModel:
    def __init__(self, parser: InvoiceParser):
        # ... existing code ...
        
        # Preserve bounding boxes
        self.bounding_boxes = {
            'header': {},
            'line_items': [],
            'summary': {}
        }
        
        # Extract header with bboxes
        for field in ['Biller', 'Billed to', 'Invoice Number', 'Invoice Date']:
            field_data = parser.get_header_with_bbox(field)
            if field_data:
                self.bounding_boxes['header'][field] = field_data.get('bbox')
```

#### 3. `backend/routes/invoice_upload.py`
Include bounding boxes in the response:
```python
return jsonify({
    'success': True,
    'data': {
        'header': matched_data['header'],
        'line_items': matched_data['line_items'],
        'summary': matched_data['summary'],
        'bounding_boxes': invoice_data.bounding_boxes,  # NEW
        'file_url': public_url
    }
})
```

---

## Phase 3: Frontend - Enhanced PDF Viewer

### New Component: `PDFViewerWithOverlay.tsx`

#### Features
1. **PDF Canvas Rendering**: Use `react-pdf` or `pdf.js` to render PDF as canvas
2. **SVG Overlay Layer**: Draw bounding boxes as SVG rectangles
3. **Hover Interaction**: Highlight boxes when hovering over corresponding data fields
4. **Click to Focus**: Click on a field to zoom/scroll to its location in PDF

#### Component Structure
```typescript
interface BoundingBox {
  x: number;        // 0-1 normalized
  y: number;        // 0-1 normalized
  width: number;    // 0-1 normalized
  height: number;   // 0-1 normalized
  page: number;     // Page number (1-indexed)
}

interface FieldWithBBox {
  fieldName: string;
  value: string;
  bbox?: BoundingBox;
}

interface PDFViewerWithOverlayProps {
  fileUrl: string;
  boundingBoxes: {
    header: Record<string, BoundingBox>;
    line_items: BoundingBox[][];
    summary: Record<string, BoundingBox>;
  };
  highlightedField?: string;
  onFieldClick?: (fieldName: string) => void;
}
```

#### Implementation Approach

**Option A: Canvas-based (Recommended)**
```typescript
import { Document, Page, pdfjs } from 'react-pdf';

const PDFViewerWithOverlay: React.FC<PDFViewerWithOverlayProps> = ({
  fileUrl,
  boundingBoxes,
  highlightedField
}) => {
  const [pageWidth, setPageWidth] = useState(0);
  const [pageHeight, setPageHeight] = useState(0);
  
  const convertBBoxToPixels = (bbox: BoundingBox) => ({
    x: bbox.x * pageWidth,
    y: bbox.y * pageHeight,
    width: bbox.width * pageWidth,
    height: bbox.height * pageHeight
  });
  
  return (
    <div className="pdf-viewer-container">
      <Document file={fileUrl}>
        <Page pageNumber={1} onLoadSuccess={({ width, height }) => {
          setPageWidth(width);
          setPageHeight(height);
        }} />
      </Document>
      
      {/* SVG Overlay */}
      <svg className="bbox-overlay" style={{
        position: 'absolute',
        top: 0,
        left: 0,
        width: pageWidth,
        height: pageHeight,
        pointerEvents: 'none'
      }}>
        {Object.entries(boundingBoxes.header).map(([field, bbox]) => {
          const pixels = convertBBoxToPixels(bbox);
          const isHighlighted = highlightedField === field;
          
          return (
            <rect
              key={field}
              x={pixels.x}
              y={pixels.y}
              width={pixels.width}
              height={pixels.height}
              fill={isHighlighted ? 'rgba(66, 153, 225, 0.3)' : 'transparent'}
              stroke={isHighlighted ? '#4299e1' : 'transparent'}
              strokeWidth={2}
              className="bbox-highlight"
            />
          );
        })}
      </svg>
    </div>
  );
};
```

**Option B: Image-based (Simpler)**
Convert PDF to images server-side and overlay bounding boxes on `<img>` tags.

---

## Phase 4: Integration with SecondaryOrderForm

### Update `SecondaryOrderForm.tsx`

1. **Track hover state**:
```typescript
const [hoveredField, setHoveredField] = useState<string | null>(null);
const [boundingBoxes, setBoundingBoxes] = useState<any>(null);
```

2. **Store bounding boxes from API response**:
```typescript
useEffect(() => {
  if (prefillData && prefillData.boundingBoxes) {
    setBoundingBoxes(prefillData.boundingBoxes);
  }
}, [prefillData]);
```

3. **Add hover handlers to form fields**:
```typescript
<TextField
  label="Brand *"
  value={formData.brand?.Value || ''}
  onMouseEnter={() => setHoveredField('Biller')}
  onMouseLeave={() => setHoveredField(null)}
  // ... other props
/>
```

4. **Replace PDFViewer with PDFViewerWithOverlay**:
```typescript
<PDFViewerWithOverlay
  fileUrl={invoiceFileUrl}
  boundingBoxes={boundingBoxes}
  highlightedField={hoveredField}
/>
```

---

## Phase 5: Styling & UX Enhancements

### Visual Design
```css
.bbox-highlight {
  transition: all 0.2s ease-in-out;
  cursor: pointer;
}

.bbox-highlight.active {
  fill: rgba(66, 153, 225, 0.3);
  stroke: #4299e1;
  stroke-width: 2px;
}

.bbox-highlight.inactive {
  fill: transparent;
  stroke: transparent;
}

/* Pulse animation on hover */
@keyframes pulse-bbox {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 0.5; }
}

.bbox-highlight.active {
  animation: pulse-bbox 1s ease-in-out infinite;
}
```

---

## Alternative: Use Document AI API Directly

If Gemini doesn't provide bounding boxes, consider using **Google Document AI** which has native bounding box support:

### Document AI Setup
```python
from google.cloud import documentai_v1 as documentai

def process_with_documentai(file_path: str, processor_id: str):
    client = documentai.DocumentProcessorServiceClient()
    
    with open(file_path, 'rb') as f:
        raw_document = documentai.RawDocument(
            content=f.read(),
            mime_type='application/pdf'
        )
    
    request = documentai.ProcessRequest(
        name=processor_id,
        raw_document=raw_document
    )
    
    result = client.process_document(request=request)
    document = result.document
    
    # Extract entities with bounding boxes
    for entity in document.entities:
        print(f"{entity.type_}: {entity.mention_text}")
        print(f"Bounding box: {entity.page_anchor.page_refs[0].bounding_poly}")
```

### Comparison: Gemini vs Document AI

| Feature | Gemini 2.0 Flash | Document AI |
|---------|------------------|-------------|
| Bounding Boxes | May require manual prompt engineering | Native support |
| Custom Prompts | Excellent | Limited |
| Cost | Lower | Higher |
| Setup | Already configured | Requires processor setup |

---

## Implementation Priority

### Phase 1 (MVP - 2-3 hours)
1. ✅ Test if Gemini provides bounding boxes in response
2. ✅ Update prompt to request bbox data
3. ✅ Modify backend to preserve bbox in response
4. ✅ Create basic PDFViewerWithOverlay component

### Phase 2 (Enhanced - 3-4 hours)
5. ✅ Add hover interactions in SecondaryOrderForm
6. ✅ Implement SVG overlay with smooth animations
7. ✅ Add click-to-zoom functionality

### Phase 3 (Polish - 2-3 hours)
8. ✅ Add multi-page support
9. ✅ Implement line item table row highlighting
10. ✅ Add confidence visualization (color-coded boxes)

---

## Testing Plan

1. **Upload test invoice** with bounding box data
2. **Verify JSON response** contains bbox coordinates
3. **Hover over form fields** - PDF should highlight
4. **Test multi-page documents** - ensure correct page targeting
5. **Test mobile responsiveness** - ensure overlay scales properly

---

## Next Steps

**IMMEDIATE ACTION REQUIRED:**

1. Run this test command to see if Gemini provides bbox data:
```bash
cd backend
python -c "
from services.vertex_ai.vertex_client import VertexAIClient
from config.vertex_ai_config import VERTEX_AI_CONFIG

client = VertexAIClient(**VERTEX_AI_CONFIG)
prompt = 'Extract text with bounding boxes: {\"field\": \"value\", \"bbox\": {\"x\": 0, \"y\": 0, \"w\": 0, \"h\": 0}}'
# Test with a sample invoice
"
```

2. If Gemini **doesn't provide bboxes**, we need to switch to **Document AI API**

3. If Gemini **does provide bboxes**, proceed with updating the prompt in `update_store_prompt.py`

**Let me know if you want me to:**
- A) Implement the Gemini-based solution (if bboxes are available)
- B) Implement Document AI integration (guaranteed bbox support)
- C) Create a test script to check Gemini's bbox capabilities first
