"""
Test script to check if Gemini 2.0 Flash provides bounding box information
"""
import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.vertex_ai.vertex_client import VertexAIClient
from config.vertex_ai_config import VERTEX_AI_CONFIG

def test_bbox_extraction():
    """Test if Gemini provides bounding box data in response"""
    
    print("=" * 80)
    print("TESTING GEMINI 2.0 FLASH BOUNDING BOX CAPABILITIES")
    print("=" * 80)
    
    # Initialize client
    client = VertexAIClient(**VERTEX_AI_CONFIG)
    
    # Test prompt requesting bounding boxes
    test_prompt = """Extract the following fields from this invoice and provide bounding box coordinates for each field.

For each field, return the data in this format:
{
  "field_name": {
    "value": "extracted_text",
    "bounding_box": {
      "x": 0.0,
      "y": 0.0,
      "width": 0.0,
      "height": 0.0
    }
  }
}

Fields to extract:
- Invoice Number
- Invoice Date
- Biller Name
- Total Amount

Return as JSON with bounding box coordinates in normalized form (0-1 range).
"""
    
    # You need to provide a test invoice URL here
    # For now, this is a placeholder
    test_invoice_url = "gs://your-bucket/test-invoice.pdf"
    
    print("\n📋 Test Prompt:")
    print(test_prompt)
    print("\n🔄 Processing document...")
    print(f"📄 Document: {test_invoice_url}")
    
    try:
        response = client.process_document(test_invoice_url, test_prompt)
        
        print("\n" + "=" * 80)
        print("✅ RESPONSE RECEIVED")
        print("=" * 80)
        print(response)
        print("\n" + "=" * 80)
        
        # Check if bounding boxes are present
        if "bounding_box" in response.lower() or "bbox" in response.lower():
            print("\n✅ SUCCESS: Bounding box data found in response!")
            print("   → Gemini 2.0 Flash supports bounding box extraction")
            print("   → Can proceed with Gemini-based implementation")
        else:
            print("\n❌ WARNING: No bounding box data in response")
            print("   → Gemini may not natively provide bounding boxes")
            print("   → Consider using Document AI API instead")
            
            # Check if response has page/layout info
            if "page" in response.lower() or "layout" in response.lower():
                print("\n⚠️  Response contains page/layout info")
                print("   → May need different prompt structure")
        
    except Exception as e:
        print(f"\n❌ ERROR: {str(e)}")
        print("\n💡 RECOMMENDATION:")
        print("   1. Ensure you have a valid test invoice in GCS")
        print("   2. Update 'test_invoice_url' variable in this script")
        print("   3. Re-run the test")
        return False
    
    return True


def test_with_real_invoice():
    """
    Instructions for testing with a real invoice:
    
    1. Upload a test invoice to Google Cloud Storage:
       gsutil cp test_invoice.pdf gs://your-bucket/invoices/test_invoice.pdf
    
    2. Make the file publicly accessible or ensure service account has access
    
    3. Update the test_invoice_url in this script
    
    4. Run: python test_bbox_capabilities.py
    """
    print("\n" + "=" * 80)
    print("HOW TO TEST WITH REAL INVOICE")
    print("=" * 80)
    print("""
1. Upload test invoice to GCS:
   gsutil cp backend/uploads/invoices/your_invoice.pdf gs://your-bucket/test/
   
2. Make publicly readable (or ensure service account access):
   gsutil acl ch -u AllUsers:R gs://your-bucket/test/your_invoice.pdf
   
3. Update 'test_invoice_url' in test_bbox_extraction() function
   
4. Run: python backend/test_bbox_capabilities.py
   
5. Check output for bounding box data
""")


if __name__ == "__main__":
    print("\n🔍 Checking Gemini 2.0 Flash bounding box capabilities...\n")
    
    # Display instructions
    test_with_real_invoice()
    
    print("\n" + "=" * 80)
    print("ALTERNATIVE: Use Document AI API")
    print("=" * 80)
    print("""
If Gemini doesn't provide bounding boxes, use Document AI:

Advantages:
✅ Native bounding box support
✅ Proven OCR accuracy
✅ Entity extraction with coordinates
✅ Table detection with cell bounding boxes

Disadvantages:
❌ Requires processor setup
❌ Higher cost than Gemini
❌ Less flexible than custom prompts

To enable Document AI:
1. Enable Document AI API in Google Cloud Console
2. Create a Document AI processor (Invoice Parser)
3. Update backend to use documentai library
4. Modify invoice_upload.py to call Document AI instead of Gemini
""")
    
    print("\n💡 RECOMMENDATION:")
    print("   1. First test Gemini with the script above")
    print("   2. If no bounding boxes, switch to Document AI")
    print("   3. Document AI guarantees bounding box support\n")
