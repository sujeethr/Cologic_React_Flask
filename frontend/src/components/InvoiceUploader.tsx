import React, { useState, useCallback } from 'react';
import { Upload, File, AlertCircle, CheckCircle, Loader } from 'lucide-react';
import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000/api/v1';

interface InvoiceUploaderProps {
  onUploadComplete: (uploadId: string, filename: string, filePath: string) => void;
  onError?: (error: string) => void;
}

const InvoiceUploader: React.FC<InvoiceUploaderProps> = ({ onUploadComplete, onError }) => {
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const handleDragEnter = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);

    const droppedFiles = Array.from(e.dataTransfer.files);
    const pdfFile = droppedFiles.find(f => f.type === 'application/pdf');

    if (pdfFile) {
      setFile(pdfFile);
      setError(null);
      setSuccess(false);
    } else {
      setError('Please drop a PDF file');
    }
  }, []);

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = e.target.files?.[0];
    if (selectedFile && selectedFile.type === 'application/pdf') {
      setFile(selectedFile);
      setError(null);
      setSuccess(false);
    } else {
      setError('Please select a PDF file');
    }
  }, []);

  const handleUpload = async () => {
    if (!file) {
      setError('No file selected');
      return;
    }

    setUploading(true);
    setError(null);
    setSuccess(false);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await axios.post(`${API_BASE_URL}/invoice/upload`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });

      const { upload_id, filename, file_path } = response.data;
      setSuccess(true);
      onUploadComplete(upload_id, filename, file_path);
    } catch (err: any) {
      const errorMsg = err.response?.data?.error || 'Upload failed';
      setError(errorMsg);
      if (onError) {
        onError(errorMsg);
      }
    } finally {
      setUploading(false);
    }
  };

  const handleClear = () => {
    setFile(null);
    setError(null);
    setSuccess(false);
  };

  return (
    <div className="invoice-uploader">
      <div
        className={`upload-dropzone ${isDragging ? 'dragging' : ''} ${file ? 'has-file' : ''}`}
        onDragEnter={handleDragEnter}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
      >
        {!file ? (
          <>
            <Upload size={48} className="upload-icon" />
            <h3>Drag & Drop Invoice PDF</h3>
            <p>or</p>
            <label className="file-select-button">
              <input
                type="file"
                accept=".pdf"
                onChange={handleFileSelect}
                style={{ display: 'none' }}
              />
              Choose File
            </label>
            <p className="help-text">PDF files only, max 10MB</p>
          </>
        ) : (
          <div className="file-preview">
            <File size={48} className="file-icon" />
            <div className="file-info">
              <h4>{file.name}</h4>
              <p>{(file.size / 1024 / 1024).toFixed(2)} MB</p>
            </div>
            {!uploading && !success && (
              <button className="clear-button" onClick={handleClear}>
                Remove
              </button>
            )}
          </div>
        )}
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertCircle size={20} />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div className="alert alert-success">
          <CheckCircle size={20} />
          <span>Upload successful! Processing invoice...</span>
        </div>
      )}

      {file && !success && (
        <button
          className="upload-button"
          onClick={handleUpload}
          disabled={uploading}
        >
          {uploading ? (
            <>
              <Loader size={20} className="spinner" />
              Uploading...
            </>
          ) : (
            <>
              <Upload size={20} />
              Upload Invoice
            </>
          )}
        </button>
      )}

      <style>{`
        .invoice-uploader {
          width: 100%;
          max-width: 500px;
          margin: 0 auto;
        }

        .upload-dropzone {
          border: 2px dashed #cbd5e0;
          border-radius: 8px;
          padding: 40px 20px;
          text-align: center;
          background-color: #f7fafc;
          transition: all 0.3s ease;
          cursor: pointer;
        }

        .upload-dropzone.dragging {
          border-color: #4299e1;
          background-color: #ebf8ff;
        }

        .upload-dropzone.has-file {
          background-color: #fff;
          border-color: #48bb78;
        }

        .upload-icon {
          color: #a0aec0;
          margin-bottom: 16px;
        }

        .upload-dropzone h3 {
          margin: 0 0 8px 0;
          font-size: 18px;
          color: #2d3748;
        }

        .upload-dropzone p {
          margin: 8px 0;
          color: #718096;
        }

        .file-select-button {
          display: inline-block;
          padding: 10px 24px;
          background-color: #4299e1;
          color: white;
          border-radius: 6px;
          cursor: pointer;
          font-weight: 500;
          transition: background-color 0.2s;
        }

        .file-select-button:hover {
          background-color: #3182ce;
        }

        .help-text {
          font-size: 14px;
          color: #a0aec0;
        }

        .file-preview {
          display: flex;
          align-items: center;
          gap: 16px;
        }

        .file-icon {
          color: #48bb78;
        }

        .file-info {
          flex: 1;
          text-align: left;
        }

        .file-info h4 {
          margin: 0 0 4px 0;
          font-size: 16px;
          color: #2d3748;
        }

        .file-info p {
          margin: 0;
          font-size: 14px;
          color: #718096;
        }

        .clear-button {
          padding: 8px 16px;
          background-color: #f56565;
          color: white;
          border: none;
          border-radius: 6px;
          cursor: pointer;
          font-weight: 500;
          transition: background-color 0.2s;
        }

        .clear-button:hover {
          background-color: #e53e3e;
        }

        .alert {
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 12px 16px;
          border-radius: 6px;
          margin-top: 16px;
        }

        .alert-error {
          background-color: #fed7d7;
          color: #c53030;
        }

        .alert-success {
          background-color: #c6f6d5;
          color: #2f855a;
        }

        .upload-button {
          width: 100%;
          padding: 12px 24px;
          background-color: #48bb78;
          color: white;
          border: none;
          border-radius: 6px;
          cursor: pointer;
          font-weight: 600;
          font-size: 16px;
          margin-top: 16px;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 8px;
          transition: background-color 0.2s;
        }

        .upload-button:hover:not(:disabled) {
          background-color: #38a169;
        }

        .upload-button:disabled {
          background-color: #a0aec0;
          cursor: not-allowed;
        }

        .spinner {
          animation: spin 1s linear infinite;
        }

        @keyframes spin {
          from {
            transform: rotate(0deg);
          }
          to {
            transform: rotate(360deg);
          }
        }
      `}</style>
    </div>
  );
};

export default InvoiceUploader;
