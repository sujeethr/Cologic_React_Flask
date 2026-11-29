"""
Google Vertex AI Client for Invoice Processing
Uses Gemini 2.0 Flash model for document extraction
"""
from google.cloud import aiplatform_v1
from google.oauth2 import service_account
from typing import Optional
import asyncio
from functools import partial


class VertexAIClient:
    """Client for Google Vertex AI Gemini model"""
    
    def __init__(self, project_id: str, location: str, credentials_path: str):
        """
        Initialize Vertex AI client
        
        Args:
            project_id: Google Cloud project ID
            location: Google Cloud region (e.g., 'us-central1')
            credentials_path: Path to service account JSON file
        """
        self.project_id = project_id
        self.location = location
        
        # Load credentials
        self.credentials = service_account.Credentials.from_service_account_file(
            credentials_path,
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
        
        # Initialize the Prediction Service client
        self.client = aiplatform_v1.PredictionServiceClient(
            credentials=self.credentials,
            client_options={
                'api_endpoint': f'{location}-aiplatform.googleapis.com'
            }
        )
    
    async def process_document_async(
        self, 
        file_uri: str, 
        prompt: str,
        model: str = None
    ) -> str:
        """
        Process a document using Vertex AI Gemini model (async wrapper)
        
        Args:
            file_uri: Public URL or GCS URI of the PDF/image
            prompt: Extraction prompt
            model: Model name (default: VERTEX_AI_CONFIG['model'])
            
        Returns:
            JSON string with extracted data
        """
        # Run the synchronous method in a thread pool
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, 
            partial(self.process_document, file_uri, prompt, model)
        )
    
    def process_document(
        self, 
        file_path: str, 
        prompt: str,
        model: str = None
    ) -> str:
        """
        Process a document using Vertex AI Gemini model (synchronous)
        
        Args:
            file_path: Local file path or GCS URI (gs://)
            prompt: Extraction prompt
            model: Model name (default: VERTEX_AI_CONFIG['model'])
            
        Returns:
            JSON string with extracted data
        """
        try:
            import logging
            logger = logging.getLogger(__name__)
            
            if not model:
                from config.vertex_ai_config import VERTEX_AI_CONFIG
                model = VERTEX_AI_CONFIG['model']

            # Build the model path
            model_path = (
                f"projects/{self.project_id}/locations/{self.location}"
                f"/publishers/google/models/{model}"
            )
            
            logger.info(f"Processing document with Vertex AI. File URI: {file_path}")
            logger.info(f"Model path: {model_path}")
            
            # Use file_data with FileUri (works with public URLs and GCS URIs)
            # file_path should be a publicly accessible URL
            file_part = aiplatform_v1.Part(
                file_data=aiplatform_v1.FileData(
                    mime_type="application/pdf",
                    file_uri=file_path
                )
            )
            
            logger.info("File part created successfully")
            
            # Create generation config with higher output token limit
            generation_config = aiplatform_v1.GenerationConfig(
                max_output_tokens=8192,  # Increase from default
                temperature=0.2,
                top_p=0.8,
            )
            
            # Create the request
            request = aiplatform_v1.GenerateContentRequest(
                model=model_path,
                contents=[
                    aiplatform_v1.Content(
                        role="USER",
                        parts=[
                            aiplatform_v1.Part(text=prompt),
                            file_part
                        ]
                    )
                ],
                generation_config=generation_config
            )
            
            # Generate content
            logger.info("Sending request to Vertex AI...")
            response = self.client.generate_content(request)
            
            logger.info(f"✅ Response received. Candidates: {len(response.candidates) if response.candidates else 0}")
            
            # Extract text from response
            if response.candidates:
                response_text = response.candidates[0].content.parts[0].text
                logger.info(f"📝 Response length: {len(response_text)} characters")
                # Full response will be logged by invoice_upload.py
                return response_text
            else:
                raise Exception("No response from Vertex AI model")
            
        except Exception as e:
            raise Exception(f"Vertex AI processing error: {str(e)}")
