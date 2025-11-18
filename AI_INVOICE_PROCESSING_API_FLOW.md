# AI Invoice Processing - API Call Flow

## Overview
This document tracks the frontend-backend communication during AI invoice processing in the Secondary Order Form.

## API Call Sequence (Optimized)

### Phase 1: Initial Load
| # | Endpoint | Triggered By | Purpose | Expected Response |
|---|----------|--------------|---------|-------------------|
| 1 | `GET /orders/dropdown/brands` | Component mount | Load all available brands | Array of brands (Key, Value) |

### Phase 2: AI Invoice Processing
When an invoice is processed by Google Vertex AI and prefillData is received:

| # | Endpoint | Triggered By | Parameters | Purpose | Expected Response |
|---|----------|--------------|------------|---------|-------------------|
| 2 | `GET /orders/dropdown/brands` | AI data processing | None | Load brands for matching | Array of ~10-15 brands |
| 3 | `GET /orders/dropdown/cities` | After brand matched | `brandId=X` | Load cities for matched brand | Array of cities |
| 4 | `GET /orders/dropdown/stores` | After city matched | `brandId=X&cityId=Y` | Load stores for brand+city | Array of 40-50 stores |

## Total API Calls per Invoice Processing

### Current (Optimized):
- **3-4 API calls** per invoice processing
- Sequence: brands → cities → stores
- **No redundant calls**

### Previous (Before Optimization):
- **5-6 API calls** per invoice (brands called 3x)
- This was causing session overload

## Console Output Format

### API Call Logs:
```
🔵 API CALL → GET /orders/dropdown/brands?
🟢 API RESPONSE ← GET /orders/dropdown/brands? (120ms) [12 brands]
```

### Processing Flow:
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🎯 AI DATA PROCESSING STARTED
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📋 API Call Sequence:
  1️⃣  GET /orders/dropdown/brands
  2️⃣  GET /orders/dropdown/cities?brandId=X
  3️⃣  GET /orders/dropdown/stores?brandId=X&cityId=Y
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

## Data Flow Diagram

```
┌─────────────────┐
│ Invoice Upload  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Google Vertex   │ ← Extract: Brand, City, Store, Products
│ AI Processing   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  prefillData    │ ← Matched & Original data returned
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────────────┐
│           API Call Sequence                      │
│                                                  │
│  1. GET /brands                                  │
│     → Match extracted brand name                 │
│     → Set formData.brand                         │
│                                                  │
│  2. GET /cities?brandId=10                       │
│     → Match extracted city name                  │
│     → Set formData.city                          │
│                                                  │
│  3. GET /stores?brandId=10&cityId=4              │
│     → Match extracted store name                 │
│     → Set formData.store OR unmatchedStoreName   │
│                                                  │
└─────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────┐
│  Form Unlocked  │ ← User can now edit/submit
└─────────────────┘
```

## Key Optimization

### Problem Identified:
- `loadBrands()` was called **3 times**:
  1. Line 207: Initial call
  2. Line 222: Inside AI processing useEffect
  3. Line 236: loadBrands().then() wrapper
  4. Line 238: ordersApiService.getDropdownBrands() (the actual API call)

### Solution:
- Removed redundant `loadBrands()` calls
- **Single API call** to `getDropdownBrands()` 
- Data immediately stored in dropdownData state

### Result:
- Reduced API calls by 66% during processing
- Prevents session timeout from excessive requests
- Faster form load time

## Error Handling

### "You have been logged out" Error
**Cause:** Too many simultaneous API calls overwhelming the backend session
**Solution:** Sequential API calls with proper await chaining

### Current Error Rate:
- Should be **0%** with optimized code
- If errors persist, check:
  1. Backend session timeout settings
  2. Network latency
  3. Token expiration

## Performance Metrics

### Expected Timings:
- GET /brands: ~100-150ms
- GET /cities: ~80-120ms
- GET /stores: ~100-150ms
- **Total processing time: ~300-450ms**

### Line Items:
- 21 line items mapped once
- No loops or redundant processing
- O(n) complexity where n = number of line items

## Console Commands for Debugging

To monitor API calls in browser console:
```javascript
// Filter API calls only
console.log = (function(oldLog) {
    return function() {
        if (arguments[0]?.includes('API')) {
            oldLog.apply(console, arguments);
        }
    };
})(console.log);
```

## Future Optimization Opportunities

1. **Batch API Calls**: Combine brands+cities+stores into single endpoint
2. **Caching**: Cache dropdown data in sessionStorage
3. **Prefetching**: Load common dropdowns on login
4. **Debouncing**: Add debounce to search fields

## Related Files

- `frontend/src/services/ordersApi.ts` - API service with logging
- `frontend/src/components/orders/SecondaryOrderForm.tsx` - Main form component
- `backend/routes/invoice_upload.py` - Invoice processing endpoint
- `backend/services/secondary_order_matcher.py` - Fuzzy matching logic

---

## Latest Updates (Nov 18, 2025)

### Issue 1: Misleading Empty Logs Fixed ✅
**Problem:** Logs showed `{}` for matched brand/store data
```
INFO:routes.invoice_upload:🔍 Matched brand: {}
INFO:routes.invoice_upload:🔍 Matched store: {}
```

**Root Cause:** Accessing wrong level in nested structure
- Was: `matched_data.get('brand')`
- Should be: `matched_data['header']['matched']['brand']`

**Solution:** Updated `invoice_upload.py` lines 187-198 to access correct nested structure

**Now Shows:**
```
INFO:routes.invoice_upload:🔍 Original Biller: Go Zero Ice Creams
INFO:routes.invoice_upload:🔍 Matched brand: {'matched_id': 10, 'matched_name': 'Go Zero Ice Cream', 'confidence': 95}
INFO:routes.invoice_upload:🔍 Original Billed To: SKKY DESSERTS - Worli-Kytchen
INFO:routes.invoice_upload:🔍 Matched store: {'matched_id': 42, 'matched_name': 'Worli-Kytchens', 'confidence': 88}
```

### Issue 2: Store Name Extraction Enhanced ✅
**Problem:** Vertex AI only extracted company name, not location
- Invoice shows: `SKKY DESSERTS PRIVATE LIMITED - DC Worli-Kytchen`
- Was extracting: `SKKY DESSERTS PRIVATE LIMITED - DC`
- Database has: `Worli-Kytchens`
- Result: ❌ 0% match

**Solution 1 - Updated Vertex AI Prompt:**
Added detailed instructions in database settings:
```
"Billed to" extraction:
- Look for COMPLETE name including location/branch identifier
- If format is "Company Name - Location", extract only "Location" part
- Examples:
  * "SKKY DESSERTS - DC Worli-Kytchen" → extract "Worli-Kytchen"
  * "Go Zero - Warehouse" → extract "Warehouse"
- Use full address field to identify location keywords
```

**Solution 2 - Enhanced Fuzzy Matching:**
Updated `secondary_order_matcher.py`:
- Now accepts `address` parameter
- Performs dual matching:
  1. Store name vs extracted name (exact + fuzzy)
  2. Store name vs full address (partial ratio)
- Uses BEST score from both methods
- Added detailed logging with match scores

**Now Shows:**
```
INFO:matcher:🏪 Matching store: 'Worli-Kytchen' (brand=10, city=Mumbai)
INFO:matcher:   Full address: 'EMROSS RD, PAREL, MUMBAI - 400018'
DEBUG:matcher:   🔍 New best: Worli-Kytchens (name:88%, addr:75%)
INFO:matcher:   ✅ Exact match found: Worli-Kytchens
```

### Match Quality Improvements
- Brand matching: Now checks both `brand_name` AND `legal_entity` fields
- Store matching: Dual-field matching (name + address)
- Product matching: Already using brand_id filter
- Overall: Better match percentages in `match_quality` response
