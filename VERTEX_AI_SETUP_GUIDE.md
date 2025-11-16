# Google Vertex AI Invoice Extraction - Setup Guide

## Overview
This system extracts invoice data using Google Vertex AI (Gemini 2.0 Flash), performs fuzzy matching against master data, and pre-fills secondary order forms with confidence indicators.

## Prerequisites

### 1. Google Cloud Setup
1. **Google Cloud Project**: `tactile-vial-431915-k3`
2. **Vertex AI API**: Must be enabled
3. **Service Account Credentials**: 
   - File: `tactile-vial-431915-k3-d44bfe208db7.json`
   - Location: Copy from C# project to `backend/config/credentials/`
   - Permissions Required:
     - Vertex AI User
     - Service Account Token Creator

### 2. System Requirements
- **Python**: 3.9+
- **Node.js**: 16+
- **PostgreSQL**: Database with `admin` and `inventory` schemas
- **Storage**: 10GB+ for invoice PDFs

## Installation

### Backend Setup

1. **Install Python Dependencies**
```bash
cd backend
pip install -r requirements.txt
```

New dependencies added:
- `google-cloud-aiplatform==1.42.1` - Google Vertex AI SDK
- `fuzzywuzzy==0.18.0` - Fuzzy string matching
- `python-Levenshtein==0.21.1` - Faster fuzzy matching

2. **Configure Credentials**
```bash
# Create credentials directory
mkdir -p config/credentials

# Copy service account key from C# project
cp /path/to/tactile-vial-431915-k3-d44bfe208db7.json config/credentials/
```

3. **Configure Environment**
Edit `.env` file:
```env
# Existing database config
DB_USER=testuser
DB_PASSWORD=gE5RtMsbrvkqBYw
DB_HOST=136.116.93.165
DB_PORT=5432
DB_NAME=cologictest

# Google Cloud (new)
GOOGLE_CLOUD_PROJECT=tactile-vial-431915-k3
VERTEX_AI_LOCATION=us-central1
```

4. **Create Upload Directories**
```bash
mkdir -p uploads/invoices
```

5. **Start Backend**
```bash
python app.py
```

Backend will be available at: `http://localhost:5000`

New API endpoints:
- `POST /api/v1/invoice/upload` - Upload invoice PDF
- `POST /api/v1/invoice/process/<upload_id>` - Process with AI
- `GET /api/v1/invoice/processed-data/<upload_id>` - Retrieve results
- `GET /api/v1/invoice/health` - Health check

### Frontend Setup

1. **Install Node Dependencies**
```bash
cd frontend
npm install
```

New components created:
- `InvoiceUploader.tsx` - Drag-and-drop file upload
- `PDFViewer.tsx` - PDF display with zoom controls
- `MatchBadge.tsx` - Visual confidence indicators
- `InvoiceProcessor.tsx` - Split-pane layout coordinator

2. **Start Frontend**
```bash
npm start
```

Frontend will be available at: `http://localhost:3000`

## Usage Flow

### 1. Upload Invoice
1. Navigate to Secondary Orders page
2. Click **"Upload Invoice"** button (next to "New Order")
3. Drag & drop invoice PDF or click to browse
4. Click **"Upload Invoice"**

### 2. AI Processing
- System automatically sends PDF to Google Vertex AI
- Gemini 2.0 Flash extracts:
  - **Header**: Biller, Invoice#, Date, City, Billed To
  - **Line Items**: Product names, quantities, rates, MFG/EXP dates
  - **Summary**: Total amount, remarks

### 3. Fuzzy Matching
- **Brand**: Matches biller name (exact or 70%+ similarity)
- **Store**: Matches "Billed to" (filtered by brand)
- **Products**: Matches product names (70%+ similarity, token-based)

### 4. Form Pre-fill
Split-pane view appears:
- **Left (40%)**: PDF viewer with zoom controls
- **Right (60%)**: Secondary order form with:
  - Pre-filled dropdowns for matched entities
  - Match badges showing confidence:
    - 🟢 **Exact Match** (100%)
    - 🔵 **High** (90-99%)
    - 🟠 **Medium** (70-89%)
    - 🔴 **Low** (<70%)

### 5. Manual Review & Submit
1. Review match quality indicator at top
2. Verify or correct dropdown selections
3. Add/modify line items as needed
4. Click **"Submit Order"**

## Configuration

### Vertex AI Settings
Edit `backend/config/vertex_ai_config.py`:

```python
VERTEX_AI_CONFIG = {
    'project_id': 'tactile-vial-431915-k3',
    'location': 'us-central1',
    'model': 'gemini-2.0-flash-exp',
    'publisher': 'google',
    'credentials_path': 'config/credentials/tactile-vial-431915-k3-d44bfe208db7.json'
}
```

### Matching Threshold
Edit `backend/services/secondary_order_matcher.py`:

```python
MATCH_THRESHOLD = 70  # Adjust between 0-100
```

### AI Extraction Prompt
Edit `backend/config/vertex_ai_config.py`:

```python
DEFAULT_EXTRACTION_PROMPT = """
Your custom prompt here...
"""
```

## Troubleshooting

### Common Issues

**1. Google Cloud Authentication Error**
```
Error: Could not load credentials
```
**Solution**: 
- Verify credentials file exists: `backend/config/credentials/tactile-vial-431915-k3-d44bfe208db7.json`
- Check file permissions: `chmod 600 credentials/*.json`

**2. Vertex AI API Not Enabled**
```
Error: Vertex AI API has not been enabled
```
**Solution**:
```bash
gcloud services enable aiplatform.googleapis.com --project=tactile-vial-431915-k3
```

**3. Low Match Quality**
```
Match Quality: 30%
```
**Solution**:
- Add more products to master data
- Adjust `MATCH_THRESHOLD` in `secondary_order_matcher.py`
- Refine AI extraction prompt for better product name extraction

**4. PDF Not Displaying**
```
Error: Failed to load PDF
```
**Solution**:
- Check if file exists in `backend/uploads/invoices/`
- Verify file path is accessible from frontend
- For production, use cloud storage (GCS, S3)

**5. Slow Processing**
```
Processing takes >30 seconds
```
**Solution**:
- Vertex AI Gemini 2.0 Flash is already optimized
- Check network latency to `us-central1`
- Consider upgrading to dedicated endpoint for production

## Production Deployment

### 1. Cloud Storage for PDFs
Replace local file storage with Google Cloud Storage:

Edit `backend/routes/invoice_upload.py`:
```python
def get_file_uri(file_path: str) -> str:
    # Upload to GCS
    blob = bucket.blob(f"invoices/{filename}")
    blob.upload_from_filename(file_path)
    return f"gs://your-bucket/invoices/{filename}"
```

### 2. Database Storage for Processed Data
Replace in-memory dict with database:

Create table:
```sql
CREATE TABLE invoice_processing (
    upload_id UUID PRIMARY KEY,
    filename VARCHAR(255),
    status VARCHAR(50),
    invoice_data JSONB,
    matched_data JSONB,
    uploaded_at TIMESTAMP,
    processed_at TIMESTAMP
);
```

### 3. Security
- Enable JWT authentication for `/api/v1/invoice/*` endpoints
- Validate file uploads (virus scanning)
- Implement rate limiting
- Use HTTPS/TLS for all API calls

### 4. Monitoring
- Log all AI API calls with timestamps
- Track match quality metrics
- Set up alerts for low match rates
- Monitor API quotas and costs

## Cost Estimation

### Google Vertex AI Pricing
- **Gemini 2.0 Flash**: ~$0.00001 per 1K characters
- **Average Invoice**: 2-5 pages ≈ 10K-20K characters
- **Cost per Invoice**: $0.0001-$0.0002 (negligible)
- **1000 Invoices/month**: ~$0.20/month

### Storage Costs
- **GCS Standard**: $0.020 per GB/month
- **10GB invoices**: ~$0.20/month

**Total Monthly Cost (1000 invoices)**: <$1.00

## Testing

### Manual Testing
1. Use sample invoices from `Cologic.Erp/Cologic.Portal/ImportController.cs` test cases
2. Verify all fields extracted correctly
3. Check match accuracy for known brands/stores/products

### Unit Tests
```bash
# Backend tests
cd backend
pytest tests/test_vertex_client.py
pytest tests/test_invoice_parser.py
pytest tests/test_matcher.py

# Frontend tests
cd frontend
npm test
```

### Integration Test
Full flow test:
```bash
curl -X POST http://localhost:5000/api/v1/invoice/upload \
  -F "file=@sample_invoice.pdf"
# Note upload_id from response

curl -X POST http://localhost:5000/api/v1/invoice/process/<upload_id>
# Verify matched_data in response
```

## Migration from C# to Python

### Key Differences

| C# Component | Python Equivalent | Notes |
|-------------|------------------|-------|
| `VertexAIClient.cs` | `vertex_client.py` | Uses `google-cloud-aiplatform` |
| `DataParser.cs` | `invoice_parser.py` | JSON parsing with error handling |
| `ProductDetailBL.cs` | `secondary_order_matcher.py` | Uses `fuzzywuzzy` instead of `Fuzz` |
| `ImportController.cs` | `invoice_upload.py` | Flask blueprint instead of MVC |
| `UploadFileController.js` | `InvoiceUploader.tsx` | React instead of AngularJS |

### Feature Parity
✅ Google Vertex AI integration
✅ JSON extraction with custom prompt
✅ Fuzzy matching (70% threshold)
✅ Brand/Store/Product matching
✅ Batch selection with available quantity
✅ Split-pane UI (PDF + Form)
✅ Match confidence badges

## Support
For issues or questions, contact the development team or refer to:
- [Google Vertex AI Documentation](https://cloud.google.com/vertex-ai/docs)
- [FuzzyWuzzy Documentation](https://github.com/seatgeek/fuzzywuzzy)
- Migration Plan: `VERTEX_AI_INVOICE_MIGRATION_PLAN.md`
