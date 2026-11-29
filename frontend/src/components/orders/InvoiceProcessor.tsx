import React, { useState, useEffect } from 'react';
import { X } from 'lucide-react';
import PDFViewer from '../PDFViewer';
import PDFViewerWithOverlay from '../PDFViewerWithOverlay';
import MatchBadge from '../MatchBadge';
import SecondaryOrderForm from './SecondaryOrderForm';

interface MatchedData {
  header: {
    original: any;
    matched: {
      brand?: {
        matched_id: number;
        matched_name: string;
        confidence: number;
        is_exact: boolean;
        match_type: 'exact' | 'high' | 'medium' | 'low';
      };
      store?: {
        matched_id: number;
        matched_name: string;
        confidence: number;
        is_exact: boolean;
        match_type: 'exact' | 'high' | 'medium' | 'low';
      };
    };
  };
  line_items: Array<{
    original: {
      product_name: string;
      quantity: number;
      rate: number;
      manufacturing_date?: string;
      expiry_date?: string;
    };
    matched_product?: {
      matched_id: number;
      matched_name: string;
      confidence: number;
      is_exact: boolean;
      match_type: 'exact' | 'high' | 'medium' | 'low';
    };
  }>;
  match_quality: {
    total_fields: number;
    matched_fields: number;
    match_percentage: number;
  };
}

interface InvoiceData {
  header: {
    biller?: string;
    invoice_number?: string;
    invoice_date?: string;
    billed_to?: string;
    city?: string;
  };
  summary: {
    total_amount?: number;
    remarks?: string;
  };
  line_items: Array<{
    product_name: string;
    barcode?: string;
    quantity?: number;
    rate?: number;
    manufacturing_date?: string;
    expiry_date?: string;
  }>;
}

interface InvoiceProcessorProps {
  uploadId: string;
  filename: string;
  filePath: string;
  onClose: () => void;
}

const InvoiceProcessor: React.FC<InvoiceProcessorProps> = ({
  uploadId,
  filename,
  filePath,
  onClose,
}) => {
  const [processing, setProcessing] = useState(false);
  const [processed, setProcessed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [invoiceData, setInvoiceData] = useState<InvoiceData | null>(null);
  const [matchedData, setMatchedData] = useState<MatchedData | null>(null);
  const [boundingBoxes, setBoundingBoxes] = useState<any>(null);
  const [hoveredField, setHoveredField] = useState<string | null>(null);
  const [hoveredLineItem, setHoveredLineItem] = useState<number | null>(null);
  
  // Generate PDF URL from upload ID
  const pdfUrl = `http://localhost:8000/api/v1/invoice/pdf/${uploadId}`;

  useEffect(() => {
    // Auto-process on mount
    processInvoice();
  }, [uploadId]);

  const processInvoice = async () => {
    setProcessing(true);
    setError(null);

    try {
      const response = await fetch(
        `http://localhost:8000/api/v1/invoice/process/${uploadId}`,
        { method: 'POST' }
      );

      if (!response.ok) {
        throw new Error('Processing failed');
      }

      const result = await response.json();
      
      console.log('📦 Backend response:', result);
      console.log('📊 Invoice data:', result.data);
      console.log('🎯 Matched data:', result.matched_data);
      console.log('📍 Bounding boxes:', result.bounding_boxes);

      if (result.status === 'completed') {
        setInvoiceData(result.data);
        setMatchedData(result.matched_data);
        setBoundingBoxes(result.bounding_boxes);
        setProcessed(true);
        console.log('✅ State updated - invoiceData:', result.data);
        console.log('✅ State updated - matchedData:', result.matched_data);
        console.log('✅ State updated - boundingBoxes:', result.bounding_boxes);
      } else if (result.status === 'failed') {
        throw new Error(result.error || 'Processing failed');
      }
    } catch (err: any) {
      setError(err.message || 'Failed to process invoice');
    } finally {
      setProcessing(false);
    }
  };

  const prepareFormData = () => {
    if (!matchedData || !invoiceData) {
      console.log('⚠️ prepareFormData: missing data', { matchedData, invoiceData });
      return null;
    }

    console.log('🔧 prepareFormData called');
    console.log('🔧 matchedData structure:', JSON.stringify(matchedData, null, 2));
    console.log('🔧 invoiceData structure:', JSON.stringify(invoiceData, null, 2));

    return {
      brand: matchedData.header.matched.brand
        ? {
            Key: String(matchedData.header.matched.brand.matched_id),
            Value: matchedData.header.matched.brand.matched_name,
          }
        : null,
      originalBrandName: matchedData.header.original.biller || '', // Always include original
      store: matchedData.header.matched.store
        ? {
            Key: String(matchedData.header.matched.store.matched_id),
            Value: matchedData.header.matched.store.matched_name,
          }
        : null,
      originalStoreName: matchedData.header.original.billed_to || '', // Always include original
      city: invoiceData.header.city || '', // Extract city from invoice
      invoiceNumber: invoiceData.header.invoice_number || '',
      invoiceDate: invoiceData.header.invoice_date || '',
      totalAmount: invoiceData.summary.total_amount || 0,
      remarks: invoiceData.summary.remarks || '',
      lineItems: matchedData.line_items.map((item) => ({
        product: item.matched_product
          ? {
              Key: String(item.matched_product.matched_id),
              Value: item.matched_product.matched_name,
            }
          : null,
        originalProductName: item.original.product_name || '', // Always include original
        quantity: item.original.quantity || 0,
        rate: item.original.rate || 0,
        mfgDate: item.original.manufacturing_date,
        expDate: item.original.expiry_date,
        matchConfidence: item.matched_product?.confidence,
        matchType: item.matched_product?.match_type,
      })),
      matchQuality: matchedData.match_quality,
      boundingBoxes: boundingBoxes, // Include bounding boxes
    };
  };

  return (
    <div className="invoice-processor-modal">
      <div className="modal-overlay" onClick={onClose} />
      <div className="modal-content">
        <div className="modal-header">
          <h2>Process Invoice</h2>
          <button className="close-button" onClick={onClose}>
            <X size={24} />
          </button>
        </div>

        {processing && (
          <div className="processing-overlay">
            <div className="spinner-large" />
            <p>Processing invoice with AI...</p>
          </div>
        )}

        {!processing && (
          <div className="split-pane-container">
            {/* Left pane: PDF viewer with optional bounding box overlay (40%) */}
            <div className="left-pane">
              <PDFViewerWithOverlay
                fileUrl={pdfUrl}
                filename={filename}
                boundingBoxes={boundingBoxes}
                highlightedField={hoveredField}
                highlightedLineItem={hoveredLineItem}
              />
            </div>

            {/* Right pane: Form or error (60%) */}
            <div className="right-pane">
              {error && (
                <div className="alert alert-error">
                  <p>{error}</p>
                  <button onClick={processInvoice}>Retry</button>
                </div>
              )}

              {processed && matchedData && (
                <>
                  <div className="match-summary">
                    <h3>Match Quality</h3>
                    <div className="match-stats">
                      <span>
                        {matchedData.match_quality.matched_fields} of{' '}
                        {matchedData.match_quality.total_fields} fields matched
                      </span>
                      <MatchBadge
                        confidence={matchedData.match_quality.match_percentage}
                        matchType={
                          matchedData.match_quality.match_percentage >= 90
                            ? 'high'
                            : matchedData.match_quality.match_percentage >= 70
                            ? 'medium'
                            : 'low'
                        }
                      />
                    </div>
                  </div>

                  <div className="form-container">
                    <SecondaryOrderForm
                      prefillData={prepareFormData()}
                      invoiceUploadId={uploadId}
                      showMatchBadges={true}
                      onClose={onClose}
                      onFieldHover={(field) => setHoveredField(field)}
                      onLineItemHover={(index) => setHoveredLineItem(index)}
                    />
                  </div>
                </>
              )}
            </div>
          </div>
        )}
      </div>

      <style>{`
        .invoice-processor-modal {
          position: fixed;
          top: 0;
          left: 0;
          right: 0;
          bottom: 0;
          z-index: 9999;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .modal-overlay {
          position: absolute;
          top: 0;
          left: 0;
          right: 0;
          bottom: 0;
          background-color: rgba(0, 0, 0, 0.5);
        }

        .modal-content {
          position: relative;
          width: 95vw;
          height: 95vh;
          background-color: white;
          border-radius: 8px;
          display: flex;
          flex-direction: column;
          overflow: hidden;
          box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1);
        }

        .modal-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 16px 24px;
          border-bottom: 1px solid #e2e8f0;
          background-color: white;
        }

        .modal-header h2 {
          margin: 0;
          font-size: 20px;
          font-weight: 600;
          color: #2d3748;
        }

        .close-button {
          padding: 8px;
          background: none;
          border: none;
          cursor: pointer;
          color: #718096;
          transition: color 0.2s;
        }

        .close-button:hover {
          color: #2d3748;
        }

        .processing-overlay {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          flex: 1;
          gap: 16px;
        }

        .spinner-large {
          width: 48px;
          height: 48px;
          border: 4px solid #e2e8f0;
          border-top-color: #4299e1;
          border-radius: 50%;
          animation: spin 1s linear infinite;
        }

        @keyframes spin {
          to {
            transform: rotate(360deg);
          }
        }

        .alert {
          padding: 16px 24px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 16px;
        }

        .alert-error {
          background-color: #fed7d7;
          color: #c53030;
          border-bottom: 1px solid #fc8181;
        }

        .alert button {
          padding: 8px 16px;
          background-color: #c53030;
          color: white;
          border: none;
          border-radius: 4px;
          cursor: pointer;
          font-weight: 500;
        }

        .split-pane-container {
          display: flex;
          flex: 1;
          overflow: hidden;
        }

        .left-pane {
          width: 40%;
          height: 100%;
          overflow: hidden;
        }

        .right-pane {
          width: 60%;
          height: 100%;
          overflow-y: auto;
          display: flex;
          flex-direction: column;
        }

        .match-summary {
          padding: 16px 24px;
          background-color: #f7fafc;
          border-bottom: 1px solid #e2e8f0;
        }

        .match-summary h3 {
          margin: 0 0 8px 0;
          font-size: 16px;
          font-weight: 600;
          color: #2d3748;
        }

        .match-stats {
          display: flex;
          align-items: center;
          gap: 12px;
        }

        .match-stats span {
          color: #4a5568;
          font-size: 14px;
        }

        .form-container {
          flex: 1;
          padding: 24px;
          overflow-y: auto;
        }
      `}</style>
    </div>
  );
};

export default InvoiceProcessor;
