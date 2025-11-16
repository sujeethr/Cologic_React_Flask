"""
Google Cloud Storage Helper
Uploads invoice PDFs to GCS for Vertex AI processing
"""
import os
import logging
from google.cloud import storage
from google.oauth2 import service_account
from config.vertex_ai_config import VERTEX_AI_CONFIG

logger = logging.getLogger(__name__)


class GCSUploader:
    """Helper class for uploading files to Google Cloud Storage"""
    
    def __init__(self):
        """Initialize GCS client with service account credentials"""
        credentials = service_account.Credentials.from_service_account_file(
            VERTEX_AI_CONFIG['credentials_path'],
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
        
        self.client = storage.Client(
            credentials=credentials,
            project=VERTEX_AI_CONFIG['project_id']
        )
        
        self.bucket_name = VERTEX_AI_CONFIG['gcs_bucket']
        self.folder = VERTEX_AI_CONFIG['gcs_folder']
    
    def upload_file(self, local_file_path: str, destination_filename: str) -> str:
        """
        Upload a file to Google Cloud Storage
        
        Args:
            local_file_path: Path to local file
            destination_filename: Filename to use in GCS
            
        Returns:
            Public GCS URI (gs://bucket/path)
            
        Raises:
            Exception if upload fails
        """
        try:
            # Ensure bucket exists
            self.ensure_bucket_exists()
            
            # Get bucket
            bucket = self.client.bucket(self.bucket_name)
            
            # Create blob path
            blob_path = f"{self.folder}/{destination_filename}"
            blob = bucket.blob(blob_path)
            
            # Upload file
            logger.info(f"Uploading {local_file_path} to gs://{self.bucket_name}/{blob_path}")
            blob.upload_from_filename(local_file_path)
            logger.info(f"✅ File uploaded successfully")
            
            # Return GCS URI (Vertex AI can access via service account)
            gcs_uri = f"gs://{self.bucket_name}/{blob_path}"
            logger.info(f"📍 GCS URI: {gcs_uri}")
            
            return gcs_uri
            
        except Exception as e:
            logger.error(f"❌ GCS upload error: {str(e)}")
            raise Exception(f"Failed to upload to GCS: {str(e)}")
    
    def delete_file(self, gcs_uri: str) -> bool:
        """
        Delete a file from Google Cloud Storage
        
        Args:
            gcs_uri: Full GCS URI (gs://bucket/path)
            
        Returns:
            True if successful
        """
        try:
            # Parse URI
            if not gcs_uri.startswith('gs://'):
                raise ValueError("Invalid GCS URI format")
            
            path = gcs_uri.replace('gs://', '')
            bucket_name, blob_path = path.split('/', 1)
            
            # Delete blob
            bucket = self.client.bucket(bucket_name)
            blob = bucket.blob(blob_path)
            blob.delete()
            
            logger.info(f"Deleted: {gcs_uri}")
            return True
            
        except Exception as e:
            logger.error(f"GCS delete error: {str(e)}")
            return False
    
    def ensure_bucket_exists(self) -> bool:
        """
        Check if bucket exists, create if not
        
        Returns:
            True if bucket exists or was created
        """
        try:
            bucket = self.client.bucket(self.bucket_name)
            
            if not bucket.exists():
                logger.warning(f"Bucket {self.bucket_name} does not exist. Creating...")
                bucket = self.client.create_bucket(
                    self.bucket_name,
                    location=VERTEX_AI_CONFIG['location']
                )
                logger.info(f"Created bucket: {self.bucket_name}")
            else:
                logger.info(f"Bucket {self.bucket_name} exists")
            
            return True
            
        except Exception as e:
            logger.error(f"Bucket check/create error: {str(e)}")
            return False
