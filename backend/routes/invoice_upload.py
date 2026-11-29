"""
Invoice Upload Routes
Handles PDF upload, AI processing, and data retrieval
"""
from flask import Blueprint, request, jsonify
from werkzeug.utils import secure_filename
import os
import uuid
from datetime import datetime
import logging
from typing import Dict, Any

from services.vertex_ai.vertex_client import VertexAIClient
from services.vertex_ai.invoice_parser import InvoiceParser, InvoiceDataModel
from services.secondary_order_matcher import SecondaryOrderMatcher
from services.gcs_uploader import GCSUploader
from config.vertex_ai_config import get_credentials, get_extraction_prompt

# Configure logging
logger = logging.getLogger(__name__)

# Blueprint
invoice_upload_bp = Blueprint('invoice_upload', __name__)

# Configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '..', 'uploads', 'invoices')
ALLOWED_EXTENSIONS = {'pdf'}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

# In-memory storage (replace with database in production)
processed_invoices: Dict[str, Dict[str, Any]] = {}

# Ensure upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename: str) -> bool:
    """Check if file extension is allowed"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_file_uri(file_path: str) -> str:
    """Convert local file path to GCS URI or file URI"""
    # For GCS: return f"gs://your-bucket/{filename}"
    # For local testing: return file path as-is
    return f"file://{file_path}"


@invoice_upload_bp.route('/upload', methods=['POST'])
def upload_invoice():
    """
    Upload invoice PDF
    
    Request:
        - file: PDF file (multipart/form-data)
    
    Response:
        - upload_id: Unique identifier
        - filename: Original filename
        - file_path: Saved file path
        - status: upload_complete
    """
    try:
        # Check if file is present
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        if not allowed_file(file.filename):
            return jsonify({'error': 'Invalid file type. Only PDF allowed'}), 400
        
        # Generate unique upload ID
        upload_id = str(uuid.uuid4())
        
        # Secure filename
        original_filename = secure_filename(file.filename)
        filename = f"{upload_id}_{original_filename}"
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        
        # Save file
        file.save(file_path)
        
        # Store metadata
        processed_invoices[upload_id] = {
            'upload_id': upload_id,
            'filename': original_filename,
            'file_path': file_path,
            'status': 'upload_complete',
            'uploaded_at': datetime.now().isoformat()
        }
        
        logger.info(f"Invoice uploaded: {upload_id} - {original_filename}")
        
        return jsonify({
            'upload_id': upload_id,
            'filename': original_filename,
            'file_path': file_path,
            'status': 'upload_complete'
        }), 200
        
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        return jsonify({'error': f'Upload failed: {str(e)}'}), 500


@invoice_upload_bp.route('/process/<upload_id>', methods=['POST'])
def process_invoice(upload_id: str):
    """
    Process uploaded invoice with Vertex AI
    
    Path Parameters:
        - upload_id: Upload identifier from /upload
    
    Response:
        - upload_id: Same identifier
        - status: processing | completed | failed
        - data: Parsed invoice data (if completed)
        - error: Error message (if failed)
    """
    try:
        # Check if upload exists
        if upload_id not in processed_invoices:
            return jsonify({'error': 'Upload not found'}), 404
        
        invoice_data = processed_invoices[upload_id]
        
        # Update status
        invoice_data['status'] = 'processing'
        
        # Get file path
        file_path = invoice_data['file_path']
        
        if not os.path.exists(file_path):
            invoice_data['status'] = 'failed'
            invoice_data['error'] = 'File not found'
            return jsonify({'error': 'File not found'}), 404
        
        # Initialize Vertex AI client
        from config.vertex_ai_config import VERTEX_AI_CONFIG
        client = VertexAIClient(
            project_id=VERTEX_AI_CONFIG['project_id'],
            location=VERTEX_AI_CONFIG['location'],
            credentials_path=VERTEX_AI_CONFIG['credentials_path']
        )
        
        # Upload to Google Cloud Storage
        logger.info(f"Uploading invoice {upload_id} to Google Cloud Storage")
        gcs_uploader = GCSUploader()
        
        # Use original filename for GCS
        gcs_filename = f"{upload_id}_{invoice_data['filename']}"
        logger.info(f"Local file path: {file_path}")
        logger.info(f"GCS destination filename: {gcs_filename}")
        
        gcs_uri = gcs_uploader.upload_file(file_path, gcs_filename)
        logger.info(f"✅ GCS upload successful. URI: {gcs_uri}")
        
        # Store GCS URI in metadata
        invoice_data['gcs_uri'] = gcs_uri
        
        # Get extraction prompt
        prompt = get_extraction_prompt()
        
        # Process with AI using GCS URI (matches C# approach)
        logger.info(f"🤖 Sending to Vertex AI with URI: {gcs_uri}")
        json_response = client.process_document(gcs_uri, prompt, VERTEX_AI_CONFIG['model'])
        
        # Log complete Vertex AI response
        logger.info("=" * 80)
        logger.info("📄 COMPLETE GOOGLE VERTEX AI RESPONSE:")
        logger.info("=" * 80)
        logger.info(json_response)
        logger.info("=" * 80)
        
        # Parse response
        parser = InvoiceParser(json_response)
        model = InvoiceDataModel(parser)
        parsed_data = model.to_dict()
        
        # Match with master data
        logger.info(f"Matching invoice {upload_id} with master data")
        matched_data = SecondaryOrderMatcher.match_invoice_data(parsed_data)
        
        # Update storage
        invoice_data['status'] = 'completed'
        invoice_data['data'] = parsed_data
        invoice_data['matched_data'] = matched_data
        invoice_data['processed_at'] = datetime.now().isoformat()
        
        # Log concise summary
        logger.info("=" * 80)
        logger.info(f"✅ Invoice {upload_id} PROCESSING COMPLETE")
        logger.info("=" * 80)
        
        # Access nested matched data
        header_matched = matched_data.get('header', {}).get('matched', {})
        header_original = matched_data.get('header', {}).get('original', {})
        match_quality = matched_data.get('match_quality', {})
        
        logger.info(f"📋 PARSED DATA:")
        logger.info(f"   Invoice #: {header_original.get('invoice_number')}")
        logger.info(f"   Date: {header_original.get('invoice_date')}")
        logger.info(f"   Total: {parsed_data.get('summary', {}).get('total_amount')}")
        logger.info(f"   Line Items: {len(matched_data.get('line_items', []))}")
        logger.info("")
        logger.info(f"🎯 MATCHING RESULTS:")
        logger.info(f"   Biller: '{header_original.get('biller')}' → {header_matched.get('brand')}")
        logger.info(f"   Store: '{header_original.get('billed_to')}' → {header_matched.get('store')}")
        logger.info(f"   Match Quality: {match_quality.get('matched_fields')}/{match_quality.get('total_fields')} ({match_quality.get('match_percentage')}%)")
        
        # Log bounding box info if available
        if 'bounding_boxes' in parsed_data:
            bbox = parsed_data['bounding_boxes']
            logger.info(f"📍 Bounding Boxes: {len(bbox.get('header', {}))} header, {len(bbox.get('line_items', []))} line items, {len(bbox.get('summary', {}))} summary")
        
        logger.info("=" * 80)
        
        return jsonify({
            'upload_id': upload_id,
            'status': 'completed',
            'data': parsed_data,
            'matched_data': matched_data,
            'bounding_boxes': parsed_data.get('bounding_boxes', None)
        }), 200
        
    except Exception as e:
        logger.error(f"Processing error for {upload_id}: {str(e)}")
        
        if upload_id in processed_invoices:
            processed_invoices[upload_id]['status'] = 'failed'
            processed_invoices[upload_id]['error'] = str(e)
        
        return jsonify({
            'upload_id': upload_id,
            'status': 'failed',
            'error': str(e)
        }), 500


@invoice_upload_bp.route('/processed-data/<upload_id>', methods=['GET'])
def get_processed_data(upload_id: str):
    """
    Retrieve processed invoice data
    
    Path Parameters:
        - upload_id: Upload identifier
    
    Response:
        - upload_id: Same identifier
        - status: current status
        - data: Parsed invoice data (if available)
        - error: Error message (if failed)
    """
    try:
        if upload_id not in processed_invoices:
            return jsonify({'error': 'Upload not found'}), 404
        
        invoice_data = processed_invoices[upload_id]
        
        return jsonify({
            'upload_id': invoice_data['upload_id'],
            'status': invoice_data['status'],
            'filename': invoice_data.get('filename'),
            'data': invoice_data.get('data'),
            'matched_data': invoice_data.get('matched_data'),
            'error': invoice_data.get('error'),
            'uploaded_at': invoice_data.get('uploaded_at'),
            'processed_at': invoice_data.get('processed_at')
        }), 200
        
    except Exception as e:
        logger.error(f"Retrieval error for {upload_id}: {str(e)}")
        return jsonify({'error': f'Retrieval failed: {str(e)}'}), 500


@invoice_upload_bp.route('/pdf/<upload_id>', methods=['GET'])
def serve_pdf(upload_id: str):
    """
    Serve PDF file for viewing
    
    Path Parameters:
        - upload_id: Upload identifier
    
    Response:
        - PDF file stream
    """
    try:
        if upload_id not in processed_invoices:
            return jsonify({'error': 'Upload not found'}), 404
        
        invoice_data = processed_invoices[upload_id]
        file_path = invoice_data['file_path']
        
        if not os.path.exists(file_path):
            return jsonify({'error': 'File not found'}), 404
        
        from flask import send_file
        return send_file(
            file_path,
            mimetype='application/pdf',
            as_attachment=False,
            download_name=invoice_data['filename']
        )
        
    except Exception as e:
        logger.error(f"PDF serve error for {upload_id}: {str(e)}")
        return jsonify({'error': f'Failed to serve PDF: {str(e)}'}), 500


@invoice_upload_bp.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'invoice_upload',
        'timestamp': datetime.now().isoformat()
    }), 200
