import React, { useState, useEffect } from 'react';
import { FileText, ZoomIn, ZoomOut } from 'lucide-react';

interface PDFViewerProps {
  fileUrl: string;
  filename?: string;
}

const PDFViewer: React.FC<PDFViewerProps> = ({ fileUrl, filename }) => {
  const [scale, setScale] = useState(1.0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Reset zoom when file changes
    setScale(1.0);
    setError(null);
  }, [fileUrl]);

  const handleZoomIn = () => {
    setScale(prev => Math.min(prev + 0.25, 3.0));
  };

  const handleZoomOut = () => {
    setScale(prev => Math.max(prev - 0.25, 0.5));
  };

  const handleError = () => {
    setError('Failed to load PDF. Please check if the file exists.');
  };

  return (
    <div className="pdf-viewer">
      <div className="pdf-header">
        <div className="pdf-title">
          <FileText size={20} />
          <span>{filename || 'Invoice.pdf'}</span>
        </div>
        <div className="pdf-controls">
          <button onClick={handleZoomOut} title="Zoom Out" disabled={scale <= 0.5}>
            <ZoomOut size={20} />
          </button>
          <span className="zoom-level">{Math.round(scale * 100)}%</span>
          <button onClick={handleZoomIn} title="Zoom In" disabled={scale >= 3.0}>
            <ZoomIn size={20} />
          </button>
        </div>
      </div>

      <div className="pdf-content">
        {error ? (
          <div className="pdf-error">
            <FileText size={48} />
            <p>{error}</p>
          </div>
        ) : (
          <iframe
            src={`${fileUrl}#view=FitH`}
            title="Invoice PDF"
            style={{ transform: `scale(${scale})`, transformOrigin: 'top center' }}
            onError={handleError}
          />
        )}
      </div>

      <style>{`
        .pdf-viewer {
          display: flex;
          flex-direction: column;
          height: 100%;
          background-color: #f7fafc;
          border-right: 1px solid #e2e8f0;
        }

        .pdf-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          padding: 16px;
          background-color: white;
          border-bottom: 1px solid #e2e8f0;
        }

        .pdf-title {
          display: flex;
          align-items: center;
          gap: 8px;
          font-weight: 600;
          color: #2d3748;
        }

        .pdf-controls {
          display: flex;
          align-items: center;
          gap: 8px;
        }

        .pdf-controls button {
          padding: 8px;
          background-color: #edf2f7;
          border: 1px solid #cbd5e0;
          border-radius: 4px;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: background-color 0.2s;
        }

        .pdf-controls button:hover:not(:disabled) {
          background-color: #e2e8f0;
        }

        .pdf-controls button:disabled {
          opacity: 0.5;
          cursor: not-allowed;
        }

        .zoom-level {
          min-width: 50px;
          text-align: center;
          font-weight: 500;
          color: #4a5568;
        }

        .pdf-content {
          flex: 1;
          overflow: auto;
          display: flex;
          align-items: flex-start;
          justify-content: center;
          padding: 16px;
        }

        .pdf-content iframe {
          width: 100%;
          height: 100%;
          min-height: 600px;
          border: none;
          background-color: white;
          box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
          border-radius: 4px;
        }

        .pdf-error {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 16px;
          color: #718096;
          padding: 40px;
        }

        .pdf-error p {
          margin: 0;
          font-size: 16px;
        }
      `}</style>
    </div>
  );
};

export default PDFViewer;
