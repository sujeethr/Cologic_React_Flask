import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  TextField,
  Button,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Paper,
  Divider,
  Autocomplete,
  CircularProgress,
  Alert,
  Stack,
  Chip,
  Dialog,
  DialogTitle,
  DialogContent,
  List,
  ListItem,
  ListItemButton,
  ListItemText,
} from '@mui/material';
import {
  Save as SaveIcon,
  Clear as ClearIcon,
  Add as AddIcon,
  Search as SearchIcon,
} from '@mui/icons-material';
import { ordersApiService } from '../../services/ordersApi';
import { SecondaryOrderDetail } from '../../types/orders';
import MatchBadge from '../MatchBadge';
import apiService from '../../services/api';
import { ChargePanel } from './ChargeInfo';
import { OrderCharge } from '../../types/contracts';

// Interface definitions for dropdown data
interface DropdownOption {
  Key: string;      // Unique identifier (string format for dropdown compatibility)
  Value: string;    // Display text for the dropdown option
}

interface ProductOption extends DropdownOption {
  ProductSKUMapIID: number;   // Required: Actual product ID (numeric) used for API calls
  ProductSKU?: string;        // Optional: Product name (same as Value, kept for compatibility)
  SKUCode?: string;           // Optional: Product SKU code for display
  SKUName?: string;           // Optional: Alternative display name
}

interface BatchOption extends DropdownOption {
  BatchCode: string;          // Batch code identifier
  MfgDate?: string;           // Manufacturing date (YYYY-MM-DD format)
  ExpDate?: string;           // Expiry date (YYYY-MM-DD format) 
  QuantityAvailable?: number; // Available quantity in inventory
  WarehouseId?: number;       // Warehouse identifier
}

interface SecondaryOrderFormData {
  // Dropdown selections
  brand: DropdownOption | null;
  city: DropdownOption | null;
  warehouse: DropdownOption | null;
  store: DropdownOption | null;
  product: ProductOption | null;
  batchCode: DropdownOption | null;
  
  // Form fields
  quantity: number;
  unitPrice: number;
  totalAmount: number;
  remarks: string;
  
  // Additional fields from screenshot
  orderNumber: string;
  orderDate: Date;
  deliveryDate: Date;
  priority: string;
}

interface PrefillLineItem {
  product: { Key: string; Value: string } | null;
  originalProductName?: string; // Original product name from invoice (used when no match found)
  quantity: number;
  rate: number;
  mfgDate?: string;
  expDate?: string;
  matchConfidence?: number;
  matchType?: 'exact' | 'high' | 'medium' | 'low';
}

interface PrefillData {
  brand: { Key: string; Value: string } | null;
  originalBrandName?: string; // Original brand name from invoice (used when no match found)
  store: { Key: string; Value: string } | null;
  originalStoreName?: string; // Original store name from invoice (used when no match found)
  city?: string; // City extracted from invoice
  invoiceNumber?: string;
  invoiceDate?: string;
  totalAmount?: number;
  remarks?: string;
  lineItems?: PrefillLineItem[];
  matchQuality?: {
    total_fields: number;
    matched_fields: number;
    match_percentage: number;
  };
  boundingBoxes?: {
    header: Record<string, { x: number; y: number; width: number; height: number; page: number }>;
    line_items: Array<Record<string, { x: number; y: number; width: number; height: number; page: number }>>;
    summary: Record<string, { x: number; y: number; width: number; height: number; page: number }>;
  };
}

interface SecondaryOrderFormProps {
  onClose?: () => void;
  editMode?: boolean;
  viewOnly?: boolean; // Show an existing order read-only (no editing, no save)
  invoiceUploadId?: string; // Set when the order is being created from an uploaded invoice
  existingOrder?: any; // Using any for now since SecondaryOrder interface needs to match backend structure
  prefillData?: PrefillData | null; // AI-extracted invoice data
  showMatchBadges?: boolean; // Show confidence indicators
  onFieldHover?: (fieldName: string | null) => void; // Callback for field hover
  onLineItemHover?: (index: number | null) => void; // Callback for line item hover
}

const SecondaryOrderForm: React.FC<SecondaryOrderFormProps> = ({ 
  onClose, 
  editMode = false,
  viewOnly = false,
  invoiceUploadId,
  onFieldHover,
  onLineItemHover, 
  existingOrder,
  prefillData = null,
  showMatchBadges = false
}) => {
  // Form state
  const [formData, setFormData] = useState<SecondaryOrderFormData>({
    brand: null,
    city: null,
    warehouse: null,
    store: null,
    product: null,
    batchCode: null,
    quantity: 0,
    unitPrice: 0,
    totalAmount: 0,
    remarks: '',
    orderNumber: '',
    orderDate: new Date(),
    deliveryDate: new Date(),
    priority: 'Normal',
  });

  // Dropdown data state
  const [dropdownData, setDropdownData] = useState({
    brands: [] as DropdownOption[],
    cities: [] as DropdownOption[],
    warehouses: [] as DropdownOption[],
    stores: [] as DropdownOption[],
    products: [] as ProductOption[],
    batches: [] as BatchOption[],
  });

  // Loading states
  const [loading, setLoading] = useState({
    brands: false,
    cities: false,
    warehouses: false,
    stores: false,
    products: false,
    batches: false,
    saving: false,
  });

  // Search states for autocomplete
  const [searchQueries, setSearchQueries] = useState({
    products: '',
  });

  // Line items management state
  const [lineItems, setLineItems] = useState<SecondaryOrderDetail[]>([]);
  const [currentLineItem, setCurrentLineItem] = useState<Partial<SecondaryOrderDetail>>({
    line_number: 1,
    product_name: '',
    batch_code: '',
    quantity: 0,
    unit_price: 0,
    total_amount: 0,
    manufacturing_date: '',
    expiry_date: '',
  });

  // Store selected options for line item form
  const [selectedProductOption, setSelectedProductOption] = useState<ProductOption | null>(null);
  const [selectedBatchOption, setSelectedBatchOption] = useState<BatchOption | null>(null);

  const [error, setError] = useState<string | null>(null);
  // Estimated delivery charge to the brand (Contract Management pricing), shown while booking
  const [chargeEstimate, setChargeEstimate] = useState<OrderCharge | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  
  // Lock form while processing Google AI response
  const [isProcessingAI, setIsProcessingAI] = useState(false);
  
  // Track if AI data has been processed to prevent loops
  const [unmatchedStoreName, setUnmatchedStoreName] = useState<string>('');
  const [aiDataProcessed, setAiDataProcessed] = useState(false);
  
  // Store selection modal
  const [storeModalOpen, setStoreModalOpen] = useState(false);
  const [storeSearchTerm, setStoreSearchTerm] = useState('');
  
  // Debug modal state
  useEffect(() => {
    console.log('🔔 Store modal state changed:', storeModalOpen);
  }, [storeModalOpen]);

  // Load initial data
  useEffect(() => {
    loadBrands();
    // Generate initial order number for new orders
    if (!editMode && !prefillData) {
      setFormData(prev => ({ ...prev, orderNumber: generateOrderNumber() }));
    }
  }, [editMode, prefillData]);

  // Handle AI-extracted invoice prefill data - CLEAN APPROACH
  useEffect(() => {
    if (prefillData && !aiDataProcessed) {
      console.log('\n\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━');
      console.log('🎯 AI DATA PROCESSING STARTED');
      console.log('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━');
      console.log('📋 API Call Sequence:');
      console.log('  1️⃣  GET /orders/dropdown/brands');
      console.log('  2️⃣  GET /orders/dropdown/cities?brandId=X');
      console.log('  3️⃣  GET /orders/dropdown/stores?brandId=X&cityId=Y');
      console.log('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n');
      setIsProcessingAI(true);
      setAiDataProcessed(true);
      
      const extractedBrandName = prefillData.brand?.Value || prefillData.originalBrandName;
      const extractedCityName = prefillData.city;
      const extractedStoreName = prefillData.originalStoreName;
      
      console.log('📦 Extracted from invoice:', { 
        brand: extractedBrandName, 
        city: extractedCityName, 
        store: extractedStoreName 
      });
      
      // Log bounding boxes if available
      if (prefillData.boundingBoxes) {
        console.log('📍 Bounding boxes received:', {
          header: Object.keys(prefillData.boundingBoxes.header).length,
          line_items: prefillData.boundingBoxes.line_items.length,
          summary: Object.keys(prefillData.boundingBoxes.summary).length
        });
        console.log('📍 Full bounding boxes:', prefillData.boundingBoxes);
      } else {
        console.log('⚠️ No bounding boxes in prefillData');
      }

      // Load brands once and match
      ordersApiService.getDropdownBrands().then(brandsResponse => {
        if (brandsResponse.isSuccess && brandsResponse.data) {
          setDropdownData(prev => ({ ...prev, brands: brandsResponse.data }));
          
          let matchedBrand: DropdownOption | null = null;
          
          if (prefillData.brand && prefillData.brand.Key !== '0') {
            // Already matched by backend
            matchedBrand = prefillData.brand;
          } else if (extractedBrandName) {
            // Try to match against dropdown
            matchedBrand = brandsResponse.data.find(
              (b: DropdownOption) => b.Value.toLowerCase().includes(extractedBrandName.toLowerCase())
            ) || null;
          }

          if (matchedBrand) {
            console.log('✅ Brand matched:', matchedBrand);
            setFormData(prev => ({ ...prev, brand: matchedBrand! }));
            
            // Store brand reference for nested closures
            const brand = matchedBrand;
            
            // Now load cities for this brand
            ordersApiService.getDropdownCities(brand.Key).then(citiesResponse => {
              if (citiesResponse.isSuccess && citiesResponse.data) {
                setDropdownData(prev => ({ ...prev, cities: citiesResponse.data }));
                
                // Try to match city
                let matchedCity: DropdownOption | null = null;
                if (extractedCityName) {
                  matchedCity = citiesResponse.data.find(
                    (c: DropdownOption) => c.Value.toLowerCase() === extractedCityName.toLowerCase()
                  ) || null;
                }
                
                if (matchedCity) {
                  console.log('✅ City matched:', matchedCity);
                  setFormData(prev => ({ ...prev, city: matchedCity! }));
                  
                  // Store city reference for nested closures
                  const city = matchedCity;
                  
                  // Now fetch stores with Brand + City combo
                  ordersApiService.getDropdownStores(brand.Key, city.Key).then(storesResponse => {
                    if (storesResponse.isSuccess && storesResponse.data) {
                      console.log('📍 Stores loaded:', storesResponse.data.length);
                      setDropdownData(prev => ({ ...prev, stores: storesResponse.data }));
                      
                      // Try to match store
                      let matchedStore: DropdownOption | null = null;
                      if (extractedStoreName) {
                        matchedStore = storesResponse.data.find(
                          (s: DropdownOption) => s.Value.toLowerCase().includes(extractedStoreName.toLowerCase())
                        ) || null;
                      }
                      
                      if (matchedStore) {
                        console.log('✅ Store matched:', matchedStore);
                        setFormData(prev => ({ ...prev, store: matchedStore! }));
                        setUnmatchedStoreName('');
                      } else {
                        console.log('❌ Store NOT matched, keeping store null');
                        setFormData(prev => ({ ...prev, store: null }));
                        setUnmatchedStoreName(extractedStoreName || '');
                      }
                    }
                  });
                }
              }
            });
          }
        }
      });

      // Set other fields
      // Parse invoice date and calculate delivery date (invoice date + 1 day)
      let orderDate = new Date();
      let deliveryDate = new Date();
      
      if (prefillData.invoiceDate) {
        try {
          // Handle formats like "12/11//2025" (with double slash) or "12/11/2025"
          const cleanedDate = prefillData.invoiceDate.replace(/\/+/g, '/'); // Replace multiple slashes with single
          const [day, month, year] = cleanedDate.split('/').map(part => parseInt(part, 10));
          
          if (day && month && year) {
            orderDate = new Date(year, month - 1, day); // month is 0-indexed
            deliveryDate = new Date(year, month - 1, day + 1); // Add 1 day
            console.log('📅 Dates set from invoice:', {
              invoiceDate: prefillData.invoiceDate,
              orderDate: orderDate.toLocaleDateString(),
              deliveryDate: deliveryDate.toLocaleDateString()
            });
          }
        } catch (error) {
          console.error('❌ Error parsing invoice date:', error);
        }
      }
      
      setFormData(prev => ({
        ...prev,
        orderNumber: prefillData.invoiceNumber || generateOrderNumber(),
        orderDate: orderDate,
        deliveryDate: deliveryDate,
        remarks: prefillData.remarks || '',
        totalAmount: prefillData.totalAmount || 0,
      }));
      
      // Processing complete - unlock form
      setTimeout(() => {
        setIsProcessingAI(false);
        console.log('\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━');
        console.log('✅ AI DATA PROCESSING COMPLETE');
        console.log('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━');
        console.log('📊 Summary:');
        console.log('  • Total API calls made during AI processing');
        console.log('  • Form unlocked and ready for user input');
        console.log('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n');
      }, 1000);

      // Pre-populate line items from invoice
      if (prefillData.lineItems && prefillData.lineItems.length > 0) {
        const mappedLineItems: SecondaryOrderDetail[] = prefillData.lineItems.map((item, index) => ({
          line_number: index + 1,
          // Use matched product name if available, otherwise use original extracted name
          product_name: item.product?.Value || item.originalProductName || '',
          product_id: item.product ? parseInt(item.product.Key) : 0,
          batch_code: '',
          quantity: item.quantity || 0,
          unit_price: item.rate || 0,
          total_amount: (item.quantity || 0) * (item.rate || 0),
          manufacturing_date: item.mfgDate || '',
          expiry_date: item.expDate || '',
          // Store match metadata for badge display
          match_confidence: item.matchConfidence,
          match_type: item.matchType,
        }));
        setLineItems(mappedLineItems);
      }
    }
  }, [prefillData]);

  // Populate form data when editing existing order
  useEffect(() => {
    if (editMode && existingOrder) {
      console.log('Edit mode - existingOrder data:', existingOrder);
      console.log('Line items from existingOrder.details:', existingOrder.details);
      
      // Pre-populate all form fields with existing order data
      setFormData(prev => ({
        ...prev,
        orderNumber: existingOrder.order_number || '',
        orderDate: existingOrder.order_date ? new Date(existingOrder.order_date) : new Date(),
        deliveryDate: existingOrder.delivery_reqd_date ? new Date(existingOrder.delivery_reqd_date) : new Date(),
        priority: existingOrder.status || 'Normal', // Using status as priority for now
        // Pre-populate brand, city, warehouse, store based on existing data
        brand: existingOrder.brand_name ? { 
          Key: String(existingOrder.order_brand_id || existingOrder.brand_name), 
          Value: existingOrder.brand_name 
        } : null,
        city: existingOrder.city ? { 
          Key: String(existingOrder.order_city_id || existingOrder.city), 
          Value: existingOrder.city 
        } : null,
        store: existingOrder.store_name ? { 
          Key: String(existingOrder.store_id), 
          Value: existingOrder.store_name 
        } : null,
        // Note: warehouse might need to be derived from origin_warehouse_id
        warehouse: null, // Will need backend support to get warehouse name from ID
      }));
      
      // Pre-populate line items if they exist
      if (existingOrder.details && existingOrder.details.length > 0) {
        console.log('Setting line items:', existingOrder.details);
        setLineItems(existingOrder.details);
      } else {
        console.log('No line items found in existingOrder.details:', existingOrder.details);
      }

      // Pre-populate dropdown options based on existing data to ensure they appear in selects
      if (existingOrder.brand_name) {
        setDropdownData(prev => ({
          ...prev,
          brands: [{ 
            Key: String(existingOrder.order_brand_id || existingOrder.brand_name), 
            Value: existingOrder.brand_name 
          }]
        }));
      }
      if (existingOrder.city) {
        setDropdownData(prev => ({
          ...prev,
          cities: [{ 
            Key: String(existingOrder.order_city_id || existingOrder.city), 
            Value: existingOrder.city 
          }]
        }));
      }
      if (existingOrder.store_name) {
        setDropdownData(prev => ({
          ...prev,
          stores: [{ 
            Key: String(existingOrder.store_id), 
            Value: existingOrder.store_name 
          }]
        }));
      }
    }
  }, [editMode, existingOrder]);

  // Load brands - this is the starting point of the cascade
  const loadBrands = async () => {
    setLoading(prev => ({ ...prev, brands: true }));
    try {
      const response = await ordersApiService.getDropdownBrands();
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, brands: response.data }));
      } else {
        setError('Failed to load brands');
      }
    } catch (err) {
      setError('Error loading brands');
      console.error('Brand loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, brands: false }));
    }
  };

  // Load cities when brand changes
  const loadCities = async (brandId?: string) => {
    setLoading(prev => ({ ...prev, cities: true }));
    try {
      const response = await ordersApiService.getDropdownCities(brandId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, cities: response.data }));
      } else {
        setError('Failed to load cities');
      }
    } catch (err) {
      setError('Error loading cities');
      console.error('Cities loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, cities: false }));
    }
  };

  // Load warehouses when brand or city changes
  const loadWarehouses = async (brandId?: string, cityId?: string) => {
    setLoading(prev => ({ ...prev, warehouses: true }));
    try {
      const response = await ordersApiService.getDropdownWarehouses(brandId, cityId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, warehouses: response.data }));
      } else {
        setError('Failed to load warehouses');
      }
    } catch (err) {
      setError('Error loading warehouses');
      console.error('Warehouses loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, warehouses: false }));
    }
  };

  // Load stores when brand or city changes
  const loadStores = async (brandId?: string, cityId?: string) => {
    setLoading(prev => ({ ...prev, stores: true }));
    try {
      const response = await ordersApiService.getDropdownStores(brandId, cityId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, stores: response.data }));
      } else {
        setError('Failed to load stores');
      }
    } catch (err) {
      setError('Error loading stores');
      console.error('Stores loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, stores: false }));
    }
  };

  // Load products with search and filters
  const loadProducts = async (searchText: string = '', brandId?: string, cityId?: string) => {
    setLoading(prev => ({ ...prev, products: true }));
    try {
      const response = await ordersApiService.searchProductsSKU({
        lookupName: 'ProductSKU',
        searchText,
        brandId: brandId ? parseInt(brandId) : undefined,
        cityId: cityId ? parseInt(cityId) : undefined,
        inventoryCheck: true,
        dataSize: 20
      });
      
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, products: response.Data || [] }));
      } else {
        setError('Failed to load products');
      }
    } catch (err: any) {
      // Parse backend error response for fail-fast handling
      let errorMessage = '❌ Failed to load products';
      let errorDetails = '';
      
      if (err.response && err.response.data) {
        const errorData = err.response.data;
        
        switch (errorData.errorType) {
          case 'DATABASE_CONNECTION':
            errorMessage = '🔌 Database Connection Failed';
            errorDetails = 'Cannot connect to the database server. Please check your network connection.';
            break;
          case 'DATABASE_AUTH':
            errorMessage = '🔐 Database Authentication Failed';
            errorDetails = 'Database credentials are invalid. Please contact support.';
            break;
          case 'DATABASE_ERROR':
            errorMessage = '� Database Error';
            errorDetails = errorData.message || 'An unexpected database error occurred.';
            break;
          default:
            errorMessage = '❌ Error Loading Products';
            errorDetails = errorData.message || err.message || 'Unknown error occurred.';
        }
        
        // Show user action guidance if provided
        if (errorData.userAction) {
          errorDetails += `\n\n${errorData.userAction}`;
        }
      } else {
        errorDetails = err.message || 'Network or server error occurred.';
      }
      
      setError(`${errorMessage}\n${errorDetails}`);
      console.error('Products loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, products: false }));
    }
  };

  // Load product batches when product changes
  const loadProductBatches = async (productId: string) => {
    setLoading(prev => ({ ...prev, batches: true }));
    try {
      const numericProductId = parseInt(productId);
      if (isNaN(numericProductId)) {
        throw new Error('Invalid product ID');
      }
      
      const response = await ordersApiService.getProductBatches(numericProductId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, batches: response.data }));
      } else {
        setError('Failed to load product batches');
      }
    } catch (err) {
      setError('Error loading product batches');
      console.error('Batches loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, batches: false }));
    }
  };

  // Handle brand change - cascade to reset and reload dependent dropdowns
  const handleBrandChange = (brand: string | DropdownOption | null) => {
    // Convert string to DropdownOption if needed (for freeSolo input)
    const brandOption: DropdownOption | null = typeof brand === 'string' 
      ? { Key: '0', Value: brand }
      : brand;

    setFormData(prev => ({
      ...prev,
      brand: brandOption,
      city: null,
      warehouse: null,
      store: null,
      product: null,
      batchCode: null,
    }));

    // Reset dependent dropdown data
    setDropdownData(prev => ({
      ...prev,
      cities: [],
      warehouses: [],
      stores: [],
      products: [],
      batches: [],
    }));

    // Load cities for the selected brand (only if it's a matched brand with valid Key)
    if (brandOption && brandOption.Key !== '0') {
      loadCities(brandOption.Key);
    }
  };

  // Handle city change - cascade to reload dependent dropdowns
  const handleCityChange = (city: DropdownOption | null) => {
    setFormData(prev => ({
      ...prev,
      city,
      warehouse: null,
      store: null,
      product: null,
      batchCode: null,
    }));

    // Reset dependent dropdown data
    setDropdownData(prev => ({
      ...prev,
      warehouses: [],
      stores: [],
      products: [],
      batches: [],
    }));

    // Load warehouses and stores for the selected brand and city
    if (city && formData.brand) {
      loadWarehouses(formData.brand.Key, city.Key);
      loadStores(formData.brand.Key, city.Key);
    }
    if (formData.brand && city) {
      loadWarehouses(formData.brand.Key, city.Key);
      loadStores(formData.brand.Key, city.Key);
      // Also refresh products with new filters
      loadProducts(searchQueries.products, formData.brand.Key, city.Key);
    }
  };

  // Handle warehouse change
  const handleWarehouseChange = (warehouse: DropdownOption | null) => {
    setFormData(prev => ({ ...prev, warehouse }));
  };

  // Handle store change
  const handleStoreChange = (store: string | DropdownOption | null) => {
    // Convert string to DropdownOption if needed (for freeSolo input)
    const storeOption: DropdownOption | null = typeof store === 'string'
      ? { Key: '0', Value: store }
      : store;

    setFormData(prev => ({ ...prev, store: storeOption }));
  };

  // Handle product change - load batches
  const handleProductChange = (product: ProductOption | null) => {
    setFormData(prev => ({
      ...prev,
      product,
      batchCode: null,
    }));

    // Reset batches
    setDropdownData(prev => ({
      ...prev,
      batches: [],
    }));

    // Load batches for the selected product using ProductSKUMapIID (the actual product ID)
    if (product) {
      // Use ProductSKUMapIID as primary, fallback to Key for compatibility
      const productId = product.ProductSKUMapIID || parseInt(product.Key);
      if (productId) {
        loadProductBatches(productId.toString());
      }
    }
  };

  // Handle batch code change
  const handleBatchCodeChange = (batchCode: DropdownOption | null) => {
    setFormData(prev => ({ ...prev, batchCode }));
  };

  // Handle product search
  const handleProductSearch = (searchText: string) => {
    setSearchQueries(prev => ({ ...prev, products: searchText }));
    loadProducts(searchText, formData.brand?.Key, formData.city?.Key);
  };

  // Calculate total amount when quantity or unit price changes
  useEffect(() => {
    const total = formData.quantity * formData.unitPrice;
    setFormData(prev => ({ ...prev, totalAmount: total }));
  }, [formData.quantity, formData.unitPrice]);

  // Calculate current line item total
  useEffect(() => {
    const total = (currentLineItem.quantity || 0) * (currentLineItem.unit_price || 0);
    setCurrentLineItem(prev => ({ ...prev, total_amount: total }));
  }, [currentLineItem.quantity, currentLineItem.unit_price]);

  // Load batches when product is selected for line item
  useEffect(() => {
    if (selectedProductOption?.ProductSKUMapIID) {
      loadBatchesForProduct(selectedProductOption.ProductSKUMapIID);
    }
  }, [selectedProductOption]);

  // Load batches for line item product selection
  const loadBatchesForProduct = (productId: number) => {
    loadProductBatches(productId.toString());
  };

  // Add line item to the order
  const addLineItem = () => {
    if (!currentLineItem.product_name) {
      setError('Please select a product');
      return;
    }
    if ((currentLineItem.quantity || 0) <= 0) {
      setError('Quantity must be greater than 0');
      return;
    }

    const newLineItem: SecondaryOrderDetail = {
      ...currentLineItem as SecondaryOrderDetail,
      line_number: lineItems.length + 1,
    };

    setLineItems(prev => [...prev, newLineItem]);
    
    // Reset current line item and selected options
    setCurrentLineItem({
      line_number: lineItems.length + 2,
      product_name: '',
      batch_code: '',
      quantity: 0,
      unit_price: 0,
      total_amount: 0,
      manufacturing_date: '',
      expiry_date: '',
    });

    setSelectedProductOption(null);
    setSelectedBatchOption(null);
    setError(null);
  };

  // Remove line item
  const removeLineItem = (index: number) => {
    const updatedItems = lineItems.filter((_, i) => i !== index);
    // Renumber line items
    const renumberedItems = updatedItems.map((item, i) => ({
      ...item,
      line_number: i + 1
    }));
    
    setLineItems(renumberedItems);
  };

  // Calculate order totals
  const calculateOrderTotals = () => {
    const subtotal = lineItems.reduce((sum, item) => sum + item.total_amount, 0);
    const totalQuantity = lineItems.reduce((sum, item) => sum + item.quantity, 0);
    return { subtotal, totalQuantity };
  };

  // Handle form submission
  const handleSubmit = async () => {
    setLoading(prev => ({ ...prev, saving: true }));
    setError(null);
    setSuccess(null);

    try {
      // Validate required fields
      if (!formData.brand || !formData.city || !formData.store) {
        setError('Please fill all required fields: Brand, City, and Store');
        return;
      }

      if (lineItems.length === 0) {
        setError('Please add at least one product to the order');
        return;
      }

      // Calculate total amounts from line items
      const { subtotal, totalQuantity } = calculateOrderTotals();

      // Prepare order data - matching backend schema with line items
      const orderData = {
        order_brand: parseInt(formData.brand.Key),
        brand_name: formData.brand.Value,
        order_city: formData.city.Value,
        order_locality: formData.warehouse?.Value || '',
        store_id: parseInt(formData.store.Key),
        store_name: formData.store.Value,
        order_qty: totalQuantity,
        invoice_amount: subtotal,
        comments: formData.remarks,
        order_number: formData.orderNumber,
        order_date: formData.orderDate.toISOString().split('T')[0], // YYYY-MM-DD format
        delivery_reqd_date: formData.deliveryDate.toISOString().split('T')[0],
        order_status: 'Accepted',
        // Add line items for Head & Sub-list structure
        details: lineItems.map(item => ({
          line_number: item.line_number,
          product_id: item.product_id,
          product_name: item.product_name,
          batch_code: item.batch_code || '',
          quantity: item.quantity,
          unit_price: item.unit_price,
          total_amount: item.total_amount,
          manufacturing_date: item.manufacturing_date || undefined,
          expiry_date: item.expiry_date || undefined,
        })),
      };

      let response;
      if (editMode && existingOrder?.id) {
        // Update existing order
        response = await ordersApiService.updateSecondaryOrder(existingOrder.id, orderData);
      } else {
        // Create new order
        // When created from an uploaded invoice, the backend keeps that PDF as the order's attachment
        response = await ordersApiService.createSecondaryOrder(
          invoiceUploadId ? ({ ...orderData, invoice_upload_id: invoiceUploadId } as any) : orderData
        );
      }
      
      if (response.isSuccess) {
        const successMessage = editMode ? 'Secondary order updated successfully!' : 'Secondary order created successfully!';
        setSuccess(successMessage);
        
        // For edit mode, close the modal; for create mode, reset form
        if (editMode) {
          setTimeout(() => {
            onClose?.();
          }, 1500); // Give time to show success message
        } else {
          // Reset form for new order creation
          setFormData({
            brand: null,
            city: null,
            warehouse: null,
            store: null,
            product: null,
            batchCode: null,
            quantity: 0,
            unitPrice: 0,
            totalAmount: 0,
            remarks: '',
            orderNumber: '',
            orderDate: new Date(),
            deliveryDate: new Date(),
            priority: 'Normal',
          });
        
        // Reset line items
        setLineItems([]);
        setCurrentLineItem({
          line_number: 1,
          product_name: '',
          batch_code: '',
          quantity: 0,
          unit_price: 0,
          total_amount: 0,
          manufacturing_date: '',
          expiry_date: '',
        });
        setSelectedProductOption(null);
        setSelectedBatchOption(null);
        
        // Reset dropdown data
        setDropdownData({
          brands: dropdownData.brands, // Keep brands loaded
          cities: [],
          warehouses: [],
          stores: [],
          products: [],
          batches: [],
        });
        
        // Close the dialog after a short delay to show success message
        if (onClose) {
          setTimeout(() => {
            onClose();
          }, 1500);
        }
        }
      } else {
        setError(response.message || 'Failed to create order');
      }
    } catch (err) {
      setError('Error creating order');
      console.error('Order creation error:', err);
    } finally {
      setLoading(prev => ({ ...prev, saving: false }));
    }
  };

  // Generate unique order number
  const generateOrderNumber = () => {
    const now = new Date();
    const year = now.getFullYear();
    const month = (now.getMonth() + 1).toString().padStart(2, '0');
    const day = now.getDate().toString().padStart(2, '0');
    const randomSuffix = Math.random().toString(36).substr(2, 6).toUpperCase();
    return `SO-${year}${month}${day}-${randomSuffix}`;
  };

  // Handle form reset
  const handleReset = () => {
    const newOrderNumber = generateOrderNumber();
    setFormData({
      brand: null,
      city: null,
      warehouse: null,
      store: null,
      product: null,
      batchCode: null,
      quantity: 0,
      unitPrice: 0,
      totalAmount: 0,
      remarks: '',
      orderNumber: newOrderNumber,
      orderDate: new Date(),
      deliveryDate: new Date(),
      priority: 'Normal',
    });
    
    // Reset line items
    setLineItems([]);
    setCurrentLineItem({
      line_number: 1,
      product_name: '',
      batch_code: '',
      quantity: 0,
      unit_price: 0,
      total_amount: 0,
      manufacturing_date: '',
      expiry_date: '',
    });
    setSelectedProductOption(null);
    setSelectedBatchOption(null);
    
    // Reset dependent dropdown data but keep brands
    setDropdownData(prev => ({
      ...prev,
      cities: [],
      warehouses: [],
      stores: [],
      products: [],
      batches: [],
    }));

    setError(null);
    setSuccess(null);
  };

  // Handle cancel/close
  const handleCancel = () => {
    if (onClose) {
      onClose();
    }
  };

  useEffect(() => {
    const brandId = Number(formData.brand?.Key);
    const cityId = Number(formData.city?.Key);
    if (viewOnly || !Number.isFinite(brandId) || !Number.isFinite(cityId) || !brandId || !cityId) {
      setChargeEstimate(null);
      return;
    }
    const d = formData.deliveryDate instanceof Date && !isNaN(formData.deliveryDate.getTime())
      ? formData.deliveryDate.toISOString().split('T')[0] : '';
    let cancelled = false;
    apiService.get(`/contracts/quote/drop?brand_id=${brandId}&city_id=${cityId}${d ? `&date=${d}` : ''}`)
      .then((r: any) => { if (!cancelled) setChargeEstimate({ ...r.data, stage: 'estimate', same_drop_as: null }); })
      .catch(() => { if (!cancelled) setChargeEstimate(null); });
    return () => { cancelled = true; };
  }, [viewOnly, formData.brand, formData.city, formData.deliveryDate]);

  return (
    <Box sx={{ p: 3 }}>
      <Paper elevation={3} sx={{ p: 3 }}>
        <Typography variant="h5" gutterBottom>
          {viewOnly ? 'Secondary Order' : editMode ? 'Edit Secondary Order' : 'Create Secondary Order'}
        </Typography>
        
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            <Box sx={{ whiteSpace: 'pre-line' }}>
              {error}
            </Box>
          </Alert>
        )}
        
        {success && (
          <Alert severity="success" sx={{ mb: 2 }}>
            {success}
          </Alert>
        )}

        <Box component="form" onSubmit={(e) => { e.preventDefault(); if (!viewOnly) handleSubmit(); }}>
          {/* A disabled fieldset makes every field read-only in view mode */}
          <Box component="fieldset" disabled={viewOnly} sx={{ border: 0, p: 0, m: 0, minWidth: 0 }}>
          <Stack spacing={3}>
            {/* Basic Info Section */}
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <TextField
                fullWidth
                label="Order Number"
                value={formData.orderNumber}
                onChange={(e) => setFormData(prev => ({ ...prev, orderNumber: e.target.value }))}
                disabled
                onMouseEnter={() => onFieldHover?.('Invoice Number')}
                onMouseLeave={() => onFieldHover?.(null)}
              />
              <TextField
                fullWidth
                label="Order Date"
                type="date"
                value={formData.orderDate.toISOString().split('T')[0]}
                onChange={(e) => setFormData(prev => ({ ...prev, orderDate: new Date(e.target.value) }))}
                InputLabelProps={{ shrink: true }}
                onMouseEnter={() => onFieldHover?.('Invoice Date')}
                onMouseLeave={() => onFieldHover?.(null)}
              />
            </Stack>

            {/* Location & Store Selection */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Location & Store Selection
              </Typography>
            </Divider>

            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <FormControl 
                fullWidth
                onMouseEnter={() => onFieldHover?.('Biller')}
                onMouseLeave={() => onFieldHover?.(null)}
              >
                <Autocomplete
                  freeSolo
                  options={dropdownData.brands}
                  getOptionLabel={(option) => typeof option === 'string' ? option : option.Value}
                  isOptionEqualToValue={(option, value) => {
                    if (typeof option === 'string' || typeof value === 'string') return false;
                    return option.Key === value.Key;
                  }}
                  value={formData.brand}
                  onChange={(_, newValue) => handleBrandChange(newValue)}
                  loading={loading.brands}
                  disabled={isProcessingAI}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={typeof option === 'string' ? option : option.Key}>
                      {typeof option === 'string' ? option : option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Brand *"
                      InputProps={{
                        ...params.InputProps,
                        style: {
                          color: formData.brand?.Key === '0' ? '#d32f2f' : (formData.brand ? '#2e7d32' : undefined)
                        },
                        endAdornment: (
                          <>
                            {loading.brands ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                      helperText={
                        formData.brand?.Key === '0' 
                          ? `❌ No match found for "${formData.brand.Value}"`
                          : formData.brand 
                          ? `✅ Matched brand`
                          : 'Select a brand'
                      }
                    />
                  )}
                />
              </FormControl>

              <FormControl 
                fullWidth
                onMouseEnter={() => onFieldHover?.('City')}
                onMouseLeave={() => onFieldHover?.(null)}
              >
                <Autocomplete
                  options={dropdownData.cities}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.city}
                  onChange={(_, newValue) => handleCityChange(newValue)}
                  loading={loading.cities}
                  disabled={!formData.brand || isProcessingAI}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      {option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="City *"
                      InputProps={{
                        ...params.InputProps,
                        style: {
                          color: formData.city ? '#2e7d32' : undefined
                        },
                        endAdornment: (
                          <>
                            {loading.cities ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                      helperText={formData.city ? '✅ Matched city' : 'Select a city'}
                    />
                  )}
                />
              </FormControl>

              <FormControl 
                fullWidth
                onMouseEnter={() => onFieldHover?.('Billed to')}
                onMouseLeave={() => onFieldHover?.(null)}
              >
                <TextField
                  label="Store Name *"
                  value={formData.store?.Value || ''}
                  onClick={() => {
                    console.log('🖱️ Store field clicked');
                    console.log('🔒 Disabled?', !formData.brand || isProcessingAI);
                    console.log('📦 Stores available:', dropdownData.stores.length);
                    if (!formData.brand || isProcessingAI) return;
                    console.log('✅ Opening store modal');
                    setStoreModalOpen(true);
                  }}
                  placeholder={unmatchedStoreName ? `"${unmatchedStoreName}" not found - click to select` : 'Click to select store'}
                  InputProps={{
                    readOnly: true,
                    style: {
                      cursor: 'pointer',
                      color: unmatchedStoreName ? '#d32f2f' : (formData.store ? '#2e7d32' : undefined)
                    },
                    endAdornment: loading.stores ? <CircularProgress color="inherit" size={20} /> : <SearchIcon />,
                  }}
                  disabled={!formData.brand || isProcessingAI}
                  helperText={
                    unmatchedStoreName
                      ? `❌ No match found for "${unmatchedStoreName}" - Click to select from ${dropdownData.stores.length} stores`
                      : formData.store 
                      ? `✅ Matched store`
                      : `Select from ${dropdownData.stores.length} available stores`
                  }
                />
              </FormControl>

              <TextField
                sx={{ maxWidth: { md: '300px' } }}
                label="Delivery Date"
                type="date"
                value={formData.deliveryDate.toISOString().split('T')[0]}
                onChange={(e) => setFormData(prev => ({ ...prev, deliveryDate: new Date(e.target.value) }))}
                InputLabelProps={{ shrink: true }}
                onMouseEnter={() => onFieldHover?.('Invoice Date')}
                onMouseLeave={() => onFieldHover?.(null)}
              />
            </Stack>

            {/* Order Line Items */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Order Line Items
              </Typography>
            </Divider>

            {/* Current Line Item Form */}
            {!viewOnly && (
            <Paper sx={{ p: 2, bgcolor: 'grey.50' }}>
              <Typography variant="subtitle2" sx={{ mb: 2 }}>Add New Item</Typography>
              
              {/* All Product Fields in Single Row */}
              <Stack direction={{ xs: 'column', xl: 'row' }} spacing={1} sx={{ mb: 2 }}>
                <FormControl sx={{ minWidth: 200 }}>
                  <Autocomplete
                    options={dropdownData.products}
                    getOptionLabel={(option) => option.Value}
                    isOptionEqualToValue={(option, value) => option.Key === value.Key}
                    value={selectedProductOption}
                    onChange={(_, newValue) => {
                      setSelectedProductOption(newValue);
                      setCurrentLineItem(prev => ({
                        ...prev,
                        product_name: newValue?.Value || '',
                        product_id: newValue?.ProductSKUMapIID
                      }));
                      // Clear batch when product changes
                      setSelectedBatchOption(null);
                      setCurrentLineItem(prev => ({ ...prev, batch_code: '' }));
                    }}
                    onInputChange={(_, newInputValue) => handleProductSearch(newInputValue)}
                    loading={loading.products}
                    disabled={!formData.brand || !formData.city}
                    filterOptions={(x) => x}
                    renderOption={(props, option) => (
                      <Box component="li" {...props} key={option.Key}>
                        <Box>
                          <Typography variant="body2">{option.Value}</Typography>
                          {option.SKUCode && (
                            <Typography variant="caption" color="text.secondary">
                              SKU: {option.SKUCode}
                            </Typography>
                          )}
                        </Box>
                      </Box>
                    )}
                    renderInput={(params) => (
                      <TextField
                        {...params}
                        label="Product *"
                        size="small"
                        InputProps={{
                          ...params.InputProps,
                          endAdornment: (
                            <>
                              {loading.products ? <CircularProgress color="inherit" size={16} /> : null}
                              {params.InputProps.endAdornment}
                            </>
                          ),
                        }}
                      />
                    )}
                  />
                </FormControl>

                <FormControl sx={{ minWidth: 150 }}>
                  <Autocomplete
                    options={dropdownData.batches}
                    getOptionLabel={(option) => option.Value}
                    isOptionEqualToValue={(option, value) => option.Key === value.Key}
                    value={selectedBatchOption}
                    onChange={(_, newValue) => {
                      setSelectedBatchOption(newValue);
                      setCurrentLineItem(prev => ({
                        ...prev,
                        batch_code: newValue?.Value || '',
                        manufacturing_date: newValue?.MfgDate || '',
                        expiry_date: newValue?.ExpDate || ''
                      }));
                    }}
                    loading={loading.batches}
                    disabled={!selectedProductOption}
                    renderOption={(props, option) => (
                      <Box component="li" {...props} key={option.Key}>
                        <Box>
                          <Typography variant="body2">{option.Value}</Typography>
                          {(option.MfgDate || option.ExpDate) && (
                            <Typography variant="caption" color="text.secondary">
                              {option.MfgDate && `Mfg: ${option.MfgDate}`}
                              {option.MfgDate && option.ExpDate && ' | '}
                              {option.ExpDate && `Exp: ${option.ExpDate}`}
                            </Typography>
                          )}
                        </Box>
                      </Box>
                    )}
                    renderInput={(params) => (
                      <TextField
                        {...params}
                        label="Batch Code"
                        size="small"
                        InputProps={{
                          ...params.InputProps,
                          endAdornment: (
                            <>
                              {loading.batches ? <CircularProgress color="inherit" size={16} /> : null}
                              {params.InputProps.endAdornment}
                            </>
                          ),
                        }}
                      />
                    )}
                  />
                </FormControl>

                <TextField
                  label="Quantity *"
                  type="number"
                  size="small"
                  sx={{ minWidth: 100 }}
                  value={currentLineItem.quantity}
                  onChange={(e) => setCurrentLineItem(prev => ({ ...prev, quantity: parseFloat(e.target.value) || 0 }))}
                  inputProps={{ min: 0, step: 1 }}
                />

                <TextField
                  label="Unit Price"
                  type="number"
                  size="small"
                  sx={{ minWidth: 120 }}
                  value={currentLineItem.unit_price}
                  onChange={(e) => setCurrentLineItem(prev => ({ ...prev, unit_price: parseFloat(e.target.value) || 0 }))}
                  inputProps={{ min: 0, step: 0.01 }}
                />

                <TextField
                  label="Total Amount"
                  type="number"
                  size="small"
                  sx={{ minWidth: 120 }}
                  value={(currentLineItem.total_amount || 0).toFixed(2)}
                  disabled
                  InputProps={{ readOnly: true }}
                />

                <TextField
                  label="Manufacturing Date"
                  type="date"
                  size="small"
                  sx={{ minWidth: 140 }}
                  value={currentLineItem.manufacturing_date}
                  InputLabelProps={{ shrink: true }}
                  InputProps={{ readOnly: true }}
                  disabled
                  helperText="Auto-filled from batch"
                />

                <TextField
                  label="Expiry Date"
                  type="date"
                  size="small"
                  sx={{ minWidth: 140 }}
                  value={currentLineItem.expiry_date}
                  InputLabelProps={{ shrink: true }}
                  InputProps={{ readOnly: true }}
                  disabled
                  helperText="Auto-filled from batch"
                />

                <Button
                  variant="contained"
                  onClick={addLineItem}
                  startIcon={<AddIcon />}
                  size="small"
                  sx={{ minWidth: 100, height: 40 }}
                >
                  Add Item
                </Button>
              </Stack>
            </Paper>
            )}

            {viewOnly && lineItems.length === 0 && (
              <Typography variant="body2" color="text.secondary">This order has no line items.</Typography>
            )}

            {/* Line Items Table */}
            {lineItems.length > 0 && (
              <Paper sx={{ p: 2 }}>
                <Typography variant="subtitle2" sx={{ mb: 2 }}>Order Items ({lineItems.length})</Typography>
                <Box sx={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr style={{ backgroundColor: '#f5f5f5' }}>
                        <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>#</th>
                        <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>Product</th>
                        <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>Batch</th>
                        <th style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>Qty</th>
                        <th style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>Unit Price</th>
                        <th style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>Total</th>
                        {!viewOnly && (
                          <th style={{ padding: '8px', textAlign: 'center', border: '1px solid #ddd' }}>Actions</th>
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {lineItems.map((item, index) => {
                        // Determine product name color based on match confidence
                        const isMatched = item.match_confidence && item.match_confidence >= 70;
                        const productNameColor = isMatched ? '#2e7d32' : '#d32f2f'; // green for matched, red for unmatched
                        const hasMatchData = item.match_confidence !== undefined;
                        
                        return (
                          <tr 
                            key={index}
                            onMouseEnter={() => onLineItemHover?.(index)}
                            onMouseLeave={() => onLineItemHover?.(null)}
                            style={{ cursor: 'pointer' }}
                          >
                            <td style={{ padding: '8px', border: '1px solid #ddd' }}>{item.line_number}</td>
                            <td style={{ 
                              padding: '8px', 
                              border: '1px solid #ddd',
                              color: hasMatchData ? productNameColor : 'inherit',
                              fontWeight: hasMatchData ? 500 : 'normal'
                            }}>
                              {item.product_name}
                              {hasMatchData && item.match_type && (
                                <span style={{ 
                                  fontSize: '0.75rem', 
                                  marginLeft: '8px', 
                                  color: '#666',
                                  fontWeight: 'normal'
                                }}>
                                  ({item.match_type})
                                </span>
                              )}
                            </td>
                            <td style={{ padding: '8px', border: '1px solid #ddd' }}>{item.batch_code || '-'}</td>
                            <td style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>{item.quantity}</td>
                            <td style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>{item.unit_price}</td>
                            <td style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>{item.total_amount.toFixed(2)}</td>
                            {!viewOnly && (
                              <td style={{ padding: '8px', textAlign: 'center', border: '1px solid #ddd' }}>
                                <Button
                                  size="small"
                                  color="error"
                                  onClick={() => removeLineItem(index)}
                                  startIcon={<ClearIcon />}
                                >
                                  Remove
                                </Button>
                              </td>
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </Box>

                {/* Order Summary */}
                <Box 
                  sx={{ mt: 2, p: 2, bgcolor: 'primary.main', color: 'white', borderRadius: 1 }}
                  onMouseEnter={() => onFieldHover?.('Total Amount')}
                  onMouseLeave={() => onFieldHover?.(null)}
                >
                  <Stack direction="row" justifyContent="space-between">
                    <Typography variant="subtitle2">
                      Total Items: {lineItems.length} | Total Quantity: {calculateOrderTotals().totalQuantity}
                    </Typography>
                    <Typography variant="subtitle2" sx={{ fontWeight: 'bold' }}>
                      Total Amount: ₹{calculateOrderTotals().subtotal.toFixed(2)}
                    </Typography>
                  </Stack>
                </Box>
              </Paper>
            )}

            {!viewOnly && chargeEstimate && (
              <Box sx={{ mt: 2 }}>
                <ChargePanel charge={chargeEstimate} title="Estimated delivery charge to the brand" />
              </Box>
            )}

            {/* Action Buttons */}
            {!viewOnly && (
            <Stack direction="row" spacing={2} sx={{ mt: 2 }}>
              <Button
                type="submit"
                variant="contained"
                startIcon={loading.saving ? <CircularProgress size={20} /> : <SaveIcon />}
                disabled={loading.saving}
                size="large"
              >
                {loading.saving ? (editMode ? 'Updating...' : 'Creating...') : (editMode ? 'Update Order' : 'Create Order')}
              </Button>
              
              <Button
                type="button"
                variant="outlined"
                startIcon={<ClearIcon />}
                onClick={handleReset}
                disabled={loading.saving}
                size="large"
              >
                Clear Form
              </Button>

              <Button
                type="button"
                variant="text"
                startIcon={<AddIcon />}
                onClick={() => setFormData(prev => ({ ...prev, orderNumber: generateOrderNumber() }))}
                disabled={loading.saving}
                size="large"
              >
                Generate New Order #
              </Button>

              {/* Show Cancel button when used in dialog */}
              {onClose && (
                <Button
                  type="button"
                  variant="text"
                  onClick={handleCancel}
                  disabled={loading.saving}
                  size="large"
                  sx={{ ml: 'auto' }}
                >
                  Cancel
                </Button>
              )}
            </Stack>
            )}
          </Stack>
          </Box>
        </Box>

        {/* View mode: just a Close button (outside the disabled fieldset) */}
        {viewOnly && onClose && (
          <Stack direction="row" justifyContent="flex-end" sx={{ mt: 3 }}>
            <Button variant="contained" onClick={onClose} size="large">
              Close
            </Button>
          </Stack>
        )}
      </Paper>

      {/* Store Selection Modal */}
      <Dialog 
        open={storeModalOpen} 
        onClose={() => {
          console.log('🚪 Closing store modal');
          setStoreModalOpen(false);
        }}
        maxWidth="sm"
        fullWidth
        sx={{ zIndex: 9999 }}
        disablePortal={false}
      >
        <DialogTitle>
          Select Store
          <TextField
            fullWidth
            size="small"
            placeholder="Search stores..."
            value={storeSearchTerm}
            onChange={(e) => setStoreSearchTerm(e.target.value)}
            sx={{ mt: 2 }}
            autoFocus
          />
        </DialogTitle>
        <DialogContent>
          <List sx={{ maxHeight: '400px', overflow: 'auto' }}>
            {dropdownData.stores
              .filter(store => 
                store.Value.toLowerCase().includes(storeSearchTerm.toLowerCase())
              )
              .map((store) => (
                <ListItem key={store.Key} disablePadding>
                  <ListItemButton
                    onClick={() => {
                      handleStoreChange(store);
                      setUnmatchedStoreName('');
                      setStoreModalOpen(false);
                      setStoreSearchTerm('');
                    }}
                    selected={formData.store?.Key === store.Key}
                  >
                    <ListItemText 
                      primary={store.Value}
                      primaryTypographyProps={{
                        color: formData.store?.Key === store.Key ? 'primary' : 'text.primary'
                      }}
                    />
                  </ListItemButton>
                </ListItem>
              ))}
          </List>
        </DialogContent>
      </Dialog>
    </Box>
  );
};

export default SecondaryOrderForm;