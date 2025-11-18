"""
Secondary Order Matcher
Fuzzy matching service for invoice data against master data
"""
from typing import Dict, List, Any, Optional, Tuple
from fuzzywuzzy import fuzz
import logging

from models import db, Brand, Store, Product

logger = logging.getLogger(__name__)

# Matching threshold (70% from C# implementation)
MATCH_THRESHOLD = 70


class MatchResult:
    """Represents a matching result with confidence"""
    
    def __init__(
        self,
        matched_id: Optional[int],
        matched_name: str,
        confidence: int,
        is_exact: bool = False
    ):
        self.matched_id = matched_id
        self.matched_name = matched_name
        self.confidence = confidence
        self.is_exact = is_exact
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'matched_id': self.matched_id,
            'matched_name': self.matched_name,
            'confidence': self.confidence,
            'is_exact': self.is_exact,
            'match_type': 'exact' if self.is_exact else (
                'high' if self.confidence >= 90 else
                'medium' if self.confidence >= MATCH_THRESHOLD else
                'low'
            )
        }


class SecondaryOrderMatcher:
    """Matches invoice data with master data using fuzzy matching"""
    
    @staticmethod
    def match_brand(brand_name: str) -> Optional[MatchResult]:
        """
        Match brand name with Brand master
        
        Args:
            brand_name: Brand name from invoice
        
        Returns:
            MatchResult or None
        """
        if not brand_name or not brand_name.strip():
            return None
        
        try:
            brands = Brand.query.all()
            
            best_match = None
            best_score = 0
            
            for brand in brands:
                if not brand.brand_name:
                    continue
                
                # Exact match against brand_name (case-insensitive)
                if brand.brand_name.strip().lower() == brand_name.strip().lower():
                    return MatchResult(
                        matched_id=brand.brand_id,
                        matched_name=brand.brand_name,
                        confidence=100,
                        is_exact=True
                    )
                
                # Exact match against legal_entity (case-insensitive)
                if brand.legal_entity and brand.legal_entity.strip().lower() == brand_name.strip().lower():
                    return MatchResult(
                        matched_id=brand.brand_id,
                        matched_name=brand.brand_name,
                        confidence=100,
                        is_exact=True
                    )
                
                # Fuzzy match against brand_name
                score_name = fuzz.ratio(brand_name.lower(), brand.brand_name.lower())
                
                # Fuzzy match against legal_entity
                score_legal = 0
                if brand.legal_entity:
                    score_legal = fuzz.ratio(brand_name.lower(), brand.legal_entity.lower())
                
                # Use the best score from either field
                score = max(score_name, score_legal)
                
                if score > best_score:
                    best_score = score
                    best_match = brand
            
            if best_match and best_score >= MATCH_THRESHOLD:
                return MatchResult(
                    matched_id=best_match.brand_id,
                    matched_name=best_match.brand_name,
                    confidence=best_score,
                    is_exact=False
                )
            
            logger.warning(f"No brand match found for '{brand_name}' (best: {best_score}%)")
            return None
            
        except Exception as e:
            logger.error(f"Brand matching error: {str(e)}")
            return None
    
    @staticmethod
    def match_store(
        store_name: str,
        brand_id: Optional[int] = None,
        city_name: Optional[str] = None,
        address: Optional[str] = None
    ) -> Optional[MatchResult]:
        """
        Match store name with Store master - enhanced with address parsing
        
        Args:
            store_name: Store name from invoice
            brand_id: Optional brand filter
            city_name: Optional city filter
            address: Optional full address for improved matching
        
        Returns:
            MatchResult or None
        """
        if not store_name or not store_name.strip():
            return None
        
        logger.info(f"🏪 Matching store: '{store_name}' (brand={brand_id}, city={city_name})")
        if address:
            logger.info(f"   Full address: '{address}'")
        
        try:
            # Build query with filters
            query = Store.query
            
            # Filter by brand if provided
            if brand_id:
                query = query.filter(Store.brand_master.ilike(f'%{brand_id}%'))
            
            # Filter by city if provided (note: city_id is int, we'd need city mapping)
            # For now, skip city filtering unless we have city_id
            
            stores = query.all()
            
            best_match = None
            best_score = 0
            
            for store in stores:
                if not store.store_name:
                    continue
                
                # Exact match (case-insensitive)
                if store.store_name.strip().lower() == store_name.strip().lower():
                    logger.info(f"   ✅ Exact match found: {store.store_name}")
                    return MatchResult(
                        matched_id=store.store_id,
                        matched_name=store.store_name,
                        confidence=100,
                        is_exact=True
                    )
                
                # Fuzzy match on store name - use BOTH ratio and partial_ratio
                # ratio: full string comparison
                score_full = fuzz.ratio(store_name.lower(), store.store_name.lower())
                # partial_ratio: checks if DB store name is contained in extracted name
                score_partial = fuzz.partial_ratio(store.store_name.lower(), store_name.lower())
                score_name = max(score_full, score_partial)
                
                # If address provided, also match against it
                score_address = 0
                if address and store.store_name:
                    # Check if store name appears in address
                    score_address = fuzz.partial_ratio(store.store_name.lower(), address.lower())
                
                # Use the best score from all methods
                score = max(score_name, score_address)
                
                if score > best_score:
                    best_score = score
                    best_match = store
                    logger.debug(f"   🔍 New best: {store.store_name} (name:{score_name}%, addr:{score_address}%)")
            
            if best_match and best_score >= MATCH_THRESHOLD:
                return MatchResult(
                    matched_id=best_match.store_id,
                    matched_name=best_match.store_name,
                    confidence=best_score,
                    is_exact=False
                )
            
            logger.warning(f"No store match found for '{store_name}' (best: {best_score}%)")
            return None
            
        except Exception as e:
            logger.error(f"Store matching error: {str(e)}")
            return None
    
    @staticmethod
    def match_product(
        product_name: str,
        brand_id: Optional[int] = None
    ) -> Optional[MatchResult]:
        """
        Match product name with Product master
        
        Args:
            product_name: Product name from invoice
            brand_id: Optional brand filter
        
        Returns:
            MatchResult or None
        """
        if not product_name or not product_name.strip():
            return None
        
        try:
            # Build query with filters
            query = Product.query
            
            # Filter by brand if provided
            if brand_id:
                query = query.filter(Product.brand_id == brand_id)
            
            products = query.all()
            
            best_match = None
            best_score = 0
            
            # Collect all candidates with their scores
            candidates = []
            
            for product in products:
                if not product.product_name:
                    continue
                
                # Exact match (case-insensitive)
                if product.product_name.strip().lower() == product_name.strip().lower():
                    return MatchResult(
                        matched_id=product.product_id,
                        matched_name=product.product_name,
                        confidence=100,
                        is_exact=True
                    )
                
                # Calculate multiple fuzzy match scores
                token_sort_score = fuzz.token_sort_ratio(product_name.lower(), product.product_name.lower())
                ratio_score = fuzz.ratio(product_name.lower(), product.product_name.lower())
                token_set_score = fuzz.token_set_ratio(product_name.lower(), product.product_name.lower())
                
                # Use the maximum score (most lenient match)
                score = max(token_sort_score, ratio_score, token_set_score)
                
                if score >= MATCH_THRESHOLD:
                    candidates.append({
                        'product': product,
                        'score': score
                    })
                    logger.info(f"🔍 Product candidate: '{product.product_name}' -> score: {score}% (token_sort:{token_sort_score}, ratio:{ratio_score}, token_set:{token_set_score}) for input: '{product_name}'")
            
            # Sort candidates by score (highest first)
            candidates.sort(key=lambda x: x['score'], reverse=True)
            
            # Log all candidates for debugging
            if candidates:
                logger.info(f"📊 Found {len(candidates)} candidates for '{product_name}':")
                for i, candidate in enumerate(candidates[:5]):  # Show top 5
                    logger.info(f"  {i+1}. {candidate['product'].product_name} ({candidate['score']}%)")
            
            # Return the best match
            if candidates:
                best_candidate = candidates[0]
                logger.info(f"✅ Selected best match: '{best_candidate['product'].product_name}' ({best_candidate['score']}%)")
                return MatchResult(
                    matched_id=best_candidate['product'].product_id,
                    matched_name=best_candidate['product'].product_name,
                    confidence=best_candidate['score'],
                    is_exact=False
                )
            
            logger.warning(f"No product match found for '{product_name}' (threshold: {MATCH_THRESHOLD}%)")
            return None
            
        except Exception as e:
            logger.error(f"Product matching error: {str(e)}")
            return None
    
    @staticmethod
    def match_invoice_data(invoice_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Match all invoice data with master data
        
        Args:
            invoice_data: Parsed invoice data from InvoiceDataModel
        
        Returns:
            Dict with matched data and confidence scores
        """
        result = {
            'header': {
                'original': invoice_data.get('header', {}),
                'matched': {}
            },
            'line_items': []
        }
        
        # Match brand (Biller)
        biller = invoice_data.get('header', {}).get('biller')
        brand_match = SecondaryOrderMatcher.match_brand(biller) if biller else None
        
        if brand_match:
            result['header']['matched']['brand'] = brand_match.to_dict()
            brand_id = brand_match.matched_id
        else:
            result['header']['matched']['brand'] = None
            brand_id = None
        
        # Match store (Billed to) - pass address for better matching
        billed_to = invoice_data.get('header', {}).get('billed_to')
        billed_to_address = invoice_data.get('header', {}).get('billed_to_address')
        city = invoice_data.get('header', {}).get('city')
        store_match = SecondaryOrderMatcher.match_store(
            billed_to, brand_id=brand_id, city_name=city, address=billed_to_address
        ) if billed_to else None
        
        if store_match:
            result['header']['matched']['store'] = store_match.to_dict()
        else:
            result['header']['matched']['store'] = None
        
        # Match products in line items
        for item in invoice_data.get('line_items', []):
            product_name = item.get('product_name')
            product_match = SecondaryOrderMatcher.match_product(
                product_name, brand_id=brand_id
            ) if product_name else None
            
            matched_item = {
                'original': item,
                'matched_product': product_match.to_dict() if product_match else None
            }
            
            result['line_items'].append(matched_item)
        
        # Calculate overall match quality
        total_fields = 2 + len(invoice_data.get('line_items', []))  # brand + store + products
        matched_fields = (
            (1 if brand_match else 0) +
            (1 if store_match else 0) +
            sum(1 for item in result['line_items'] if item['matched_product'])
        )
        
        result['match_quality'] = {
            'total_fields': total_fields,
            'matched_fields': matched_fields,
            'match_percentage': int((matched_fields / total_fields) * 100) if total_fields > 0 else 0
        }
        
        return result
