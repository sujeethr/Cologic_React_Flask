import React, { useState, useEffect, useRef } from 'react';
import { FileText, ZoomIn, ZoomOut } from 'lucide-react';

interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
  page: number;
}

interface BoundingBoxData {
  header?: Record<string, BoundingBox>;
  line_items?: Array<Record<string, BoundingBox>>;
  summary?: Record<string, BoundingBox>;
}

interface PDFViewerWithOverlayProps {
  fileUrl: string;
  filename?: string;
  boundingBoxes?: BoundingBoxData | null;
  highlightedField?: string | null;
  highlightedLineItem?: number | null;
  onFieldClick?: (fieldName: string) => void;
}

const PDFViewerWithOverlay: React.FC<PDFViewerWithOverlayProps> = ({
  fileUrl,
  filename,
  boundingBoxes,
  highlightedField,
  highlightedLineItem,
  onFieldClick,
}) => {
  const [scale, setScale] = useState(1.0);
  const [error, setError] = useState<string | null>(null);
  const [dimensions, setDimensions] = useState({ width: 0, height: 0 });
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const overlayRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    // Reset zoom when file changes
    setScale(1.0);
    setError(null);
  }, [fileUrl]);

  useEffect(() => {
    // Update dimensions when iframe loads
    const updateDimensions = () => {
      if (iframeRef.current) {
        const rect = iframeRef.current.getBoundingClientRect();
        setDimensions({ width: rect.width, height: rect.height });
      }
    };

    // Initial update
    updateDimensions();

    // Update on resize
    window.addEventListener('resize', updateDimensions);
    return () => window.removeEventListener('resize', updateDimensions);
  }, [fileUrl, scale]);

  const handleZoomIn = () => {
    setScale(prev => Math.min(prev + 0.25, 3.0));
  };

  const handleZoomOut = () => {
    setScale(prev => Math.max(prev - 0.25, 0.5));
  };

  const handleError = () => {
    setError('Failed to load PDF. Please check if the file exists.');
  };

  const convertBBoxToPixels = (bbox: BoundingBox) => {
    // PDF coordinates are normalized (0-1)
    // Since SVG viewBox matches the normalized space, we can use values directly as percentages
    // The SVG stretches to fit the container, so normalized coords work perfectly
    return {
      x: bbox.x * 100, // Convert to percentage
      y: bbox.y * 100,
      width: bbox.width * 100,
      height: bbox.height * 100,
    };
  };

  const renderHighlight = (bbox: BoundingBox, isActive: boolean, key: string) => {
    const pixels = convertBBoxToPixels(bbox);
    
    return (
      <rect
        key={key}
        x={pixels.x}
        y={pixels.y}
        width={pixels.width}
        height={pixels.height}
        fill={isActive ? 'rgba(66, 153, 225, 0.25)' : 'transparent'}
        stroke={isActive ? '#4299e1' : 'transparent'}
        strokeWidth={2}
        className={`bbox-highlight ${isActive ? 'active' : ''}`}
        style={{
          transition: 'all 0.2s ease-in-out',
          pointerEvents: 'none',
        }}
      />
    );
  };

  const hasBoundingBoxes = boundingBoxes && (
    (boundingBoxes.header && Object.keys(boundingBoxes.header).length > 0) ||
    (boundingBoxes.line_items && boundingBoxes.line_items.length > 0) ||
    (boundingBoxes.summary && Object.keys(boundingBoxes.summary).length > 0)
  );

  return (
    <div className="pdf-viewer-with-overlay">
      <div className="pdf-header">
        <div className="pdf-title">
          <FileText size={20} />
          <span>{filename || 'Invoice.pdf'}</span>
          {hasBoundingBoxes && (
            <span className="bbox-indicator" title="Bounding boxes available">
              📍
            </span>
          )}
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
          <div className="pdf-container">
            <iframe
              ref={iframeRef}
              src={`${fileUrl}#view=FitH`}
              title="Invoice PDF"
              style={{ transform: `scale(${scale})`, transformOrigin: 'top center' }}
              onError={handleError}
              onLoad={() => {
                if (iframeRef.current) {
                  const rect = iframeRef.current.getBoundingClientRect();
                  setDimensions({ width: rect.width, height: rect.height });
                }
              }}
            />

            {/* SVG Overlay for bounding boxes - only if available */}
            {hasBoundingBoxes && dimensions.width > 0 && (
              <svg
                ref={overlayRef}
                className="bbox-overlay"
                viewBox="0 0 100 100"
                preserveAspectRatio="none"
                style={{
                  position: 'absolute',
                  top: 0,
                  left: 0,
                  width: '100%',
                  height: '100%',
                  pointerEvents: 'none',
                  transform: `scale(${scale})`,
                  transformOrigin: 'top center',
                }}
              >
                {/* Header field highlights */}
                {boundingBoxes?.header && Object.entries(boundingBoxes.header).map(([field, bbox]) => {
                  const isHighlighted = highlightedField === field;
                  return renderHighlight(bbox, isHighlighted, `header-${field}`);
                })}

                {/* Line item highlights */}
                {boundingBoxes?.line_items && boundingBoxes.line_items.map((item, idx) => {
                  const isHighlighted = highlightedLineItem === idx;
                  return Object.entries(item).map(([field, bbox]) => 
                    renderHighlight(bbox, isHighlighted, `item-${idx}-${field}`)
                  );
                })}

                {/* Summary field highlights */}
                {boundingBoxes?.summary && Object.entries(boundingBoxes.summary).map(([field, bbox]) => {
                  const isHighlighted = highlightedField === field;
                  return renderHighlight(bbox, isHighlighted, `summary-${field}`);
                })}
              </svg>
            )}
          </div>
        )}
      </div>

      <style>{`
        .pdf-viewer-with-overlay {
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

        .bbox-indicator {
          font-size: 14px;
          opacity: 0.7;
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

        .pdf-container {
          position: relative;
          width: 100%;
          height: 100%;
          display: flex;
          justify-content: center;
        }

        .pdf-container iframe {
          width: 100%;
          height: 100%;
          min-height: 600px;
          border: none;
          background-color: white;
          box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
          border-radius: 4px;
        }

        .bbox-overlay {
          z-index: 10;
        }

        .bbox-highlight.active {
          animation: pulse-bbox 1.5s ease-in-out infinite;
        }

        @keyframes pulse-bbox {
          0%, 100% { 
            opacity: 0.25;
            stroke-width: 2px;
          }
          50% { 
            opacity: 0.4;
            stroke-width: 3px;
          }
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

export default PDFViewerWithOverlay;
