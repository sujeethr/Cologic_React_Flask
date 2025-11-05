/**
 * Warehouse Loadout Service
 * 
 * Handles API calls for warehouse loadout operations including:
 * - City and warehouse selection (with auto-detection capability)
 * - Warehouse order management by warehouse ID or city name
 * - Batch selection and inventory tracking
 * - Loadout execution
 */

import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

// Type definitions for loadout system
export interface City {
  city_name: string;
}

export interface Warehouse {
  warehouse_id: number;
  warehouse_name: string;
  warehouse_parent_city: string;
  wh_type: string;
}

export interface WarehouseOrder {
  wh_order_id: number;
  origin_wh_id: number;
  destination_wh_id: number;
  planned_date: string;
  total_qty: number;
  status: string;
  movement_reference: string;
  trip_id: number;
  order_type: string;
  wh_order_type: string;
  
  // Trip info
  trip_date: string;
  trip_city: string;
  trip_vehicle_id: number;
  
  // Vehicle info
  vehicle_code: string;
  vehicle_name: string;
  vehicle_type: string;
  vehicle_capacity: number;
  
  // Warehouse info
  origin_warehouse_name: string;
  origin_city: string;
  destination_warehouse_name: string;
}

export interface BatchInfo {
  inventory_id: number;
  quantity_available: number;
  batch_code: string;
  mfg_date: string | null;
  exp_date: string | null;
  selected_qty: number;
}

export interface ProductDetail {
  wh_order_detail_id: number;
  product_id: number;
  planned_qty: number;
  actual_qty: number;
  product_name: string;
  sku_id: string;
  sku_name: string;
  product_category: string;
  brand_id: number;
  brand_name: string;
  available_batches: BatchInfo[];
}

export interface WarehouseOrderHeader {
  wh_order_id: number;
  origin_wh_id: number;
  destination_wh_id: number;
  planned_date: string;
  total_qty: number;
  status: string;
  movement_reference: string;
  trip_id: number;
  origin_warehouse_name: string;
  warehouse_city: string;
  trip_date: string;
  trip_city: string;
  vehicle_code: string;
  vehicle_name: string;
}

export interface WarehouseOrderDetails {
  header: WarehouseOrderHeader;
  products: ProductDetail[];
}

export interface LoadoutDetail {
  wh_order_detail_id: number;
  product_id: number;
  planned_qty: number;
  actual_qty: number;
  batch_allocations: {
    inventory_id: number;
    batch_code: string;
    selected_qty: number;
    mfg_date?: string;
    exp_date?: string;
  }[];
}

export interface LoadoutRequest {
  wh_order_id: number;
  loadout_details: LoadoutDetail[];
  user_id?: string;
  notes?: string;
}

export interface LoadoutResponse {
  success: boolean;
  wh_order_id?: number;
  status?: string;
  inventory_updates?: any[];
  total_planned?: number;
  total_actual?: number;
  message?: string;
  error?: string;
  validation_errors?: string[];
}

class LoadoutService {
  private getAuthHeaders() {
    const token = localStorage.getItem('access_token');
    return {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json'
    };
  }

  /**
   * Get all available cities with warehouses
   */
  async getCities(): Promise<City[]> {
    try {
      const response = await axios.get(`${API_BASE_URL}/loadout/cities`, {
        headers: this.getAuthHeaders()
      });
      
      if (response.data.success) {
        return response.data.cities;
      } else {
        throw new Error(response.data.error || 'Failed to fetch cities');
      }
    } catch (error) {
      console.error('Error fetching cities:', error);
      throw error;
    }
  }

  /**
   * Get warehouses filtered by city
   */
  async getWarehouses(city?: string): Promise<Warehouse[]> {
    try {
      const params = city ? { city } : {};
      
      const response = await axios.get(`${API_BASE_URL}/loadout/warehouses`, {
        headers: this.getAuthHeaders(),
        params
      });
      
      if (response.data.success) {
        return response.data.warehouses;
      } else {
        throw new Error(response.data.error || 'Failed to fetch warehouses');
      }
    } catch (error) {
      console.error('Error fetching warehouses:', error);
      throw error;
    }
  }

  /**
   * Get warehouse orders ready for loadout
   */
  async getWarehouseOrders(warehouseId?: number, status: string = 'planned'): Promise<WarehouseOrder[]> {
    try {
      const params: any = { status };
      if (warehouseId) params.warehouse_id = warehouseId;
      
      const response = await axios.get(`${API_BASE_URL}/loadout/warehouse-orders`, {
        headers: this.getAuthHeaders(),
        params
      });
      
      if (response.data.success) {
        return response.data.warehouse_orders;
      } else {
        throw new Error(response.data.error || 'Failed to fetch warehouse orders');
      }
    } catch (error) {
      console.error('Error fetching warehouse orders:', error);
      throw error;
    }
  }

  /**
   * Get warehouse orders by city (auto-determines warehouse)
   */
  async getWarehouseOrdersByCity(city: string, status: string = 'planned'): Promise<WarehouseOrder[]> {
    try {
      const params: any = { status, city };
      
      const response = await axios.get(`${API_BASE_URL}/loadout/warehouse-orders`, {
        headers: this.getAuthHeaders(),
        params
      });
      
      if (response.data.success) {
        return response.data.warehouse_orders;
      } else {
        throw new Error(response.data.error || 'Failed to fetch warehouse orders');
      }
    } catch (error) {
      console.error('Error fetching warehouse orders:', error);
      throw error;
    }
  }

  /**
   * Get detailed warehouse order information with batch data
   */
  async getWarehouseOrderDetails(whOrderId: number): Promise<WarehouseOrderDetails> {
    try {
      const response = await axios.get(`${API_BASE_URL}/loadout/warehouse-order-details/${whOrderId}`, {
        headers: this.getAuthHeaders()
      });
      
      if (response.data.success) {
        return response.data.warehouse_order_details;
      } else {
        throw new Error(response.data.error || 'Failed to fetch warehouse order details');
      }
    } catch (error) {
      console.error('Error fetching warehouse order details:', error);
      throw error;
    }
  }

  /**
   * Execute warehouse loadout with batch tracking
   */
  async executeLoadout(loadoutRequest: LoadoutRequest): Promise<LoadoutResponse> {
    try {
      const response = await axios.post(`${API_BASE_URL}/loadout/execute-loadout`, loadoutRequest, {
        headers: this.getAuthHeaders()
      });
      
      return response.data;
    } catch (error) {
      console.error('Error executing loadout:', error);
      throw error;
    }
  }

  /**
   * Calculate inventory impact (before/after quantities)
   */
  calculateInventoryImpact(batches: BatchInfo[]): { before: number; after: number; selected: number } {
    const before = batches.reduce((sum, batch) => sum + batch.quantity_available, 0);
    const selected = batches.reduce((sum, batch) => sum + batch.selected_qty, 0);
    const after = before - selected;
    
    return { before, after, selected };
  }

  /**
   * Validate batch allocations for a product
   */
  validateBatchAllocations(product: ProductDetail): { isValid: boolean; errors: string[] } {
    const errors: string[] = [];
    
    const totalSelected = product.available_batches.reduce(
      (sum, batch) => sum + batch.selected_qty, 0
    );
    
    if (totalSelected > product.actual_qty) {
      errors.push(
        `Total selected quantity (${totalSelected}) exceeds actual quantity (${product.actual_qty}) for ${product.product_name}`
      );
    }
    
    if (totalSelected < product.actual_qty) {
      errors.push(
        `Total selected quantity (${totalSelected}) is less than actual quantity (${product.actual_qty}) for ${product.product_name}`
      );
    }
    
    // Check individual batch availability
    for (const batch of product.available_batches) {
      if (batch.selected_qty > batch.quantity_available) {
        errors.push(
          `Selected quantity (${batch.selected_qty}) exceeds available quantity (${batch.quantity_available}) for batch ${batch.batch_code}`
        );
      }
    }
    
    return {
      isValid: errors.length === 0,
      errors
    };
  }

  /**
   * Auto-allocate batches using FEFO (First Expire First Out) logic
   */
  autoAllocateBatches(product: ProductDetail, targetQuantity: number): void {
    // Sort batches by expiration date (FEFO - First Expire First Out)
    const sortedBatches = [...product.available_batches].sort((a, b) => {
      if (!a.exp_date && !b.exp_date) return 0;
      if (!a.exp_date) return 1; // No expiry date goes last
      if (!b.exp_date) return -1;
      return new Date(a.exp_date).getTime() - new Date(b.exp_date).getTime();
    });

    // Reset all selections
    product.available_batches.forEach(batch => batch.selected_qty = 0);

    let remainingQuantity = targetQuantity;

    // Allocate quantity starting with earliest expiry dates
    for (const batch of sortedBatches) {
      if (remainingQuantity <= 0) break;

      const originalBatch = product.available_batches.find(b => b.inventory_id === batch.inventory_id);
      if (!originalBatch) continue;

      const allocateQty = Math.min(remainingQuantity, batch.quantity_available);
      originalBatch.selected_qty = allocateQty;
      remainingQuantity -= allocateQty;
    }
  }

  /**
   * Format date for display
   */
  formatDate(dateString: string | null): string {
    if (!dateString) return 'N/A';
    
    try {
      return new Date(dateString).toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'short', 
        day: 'numeric'
      });
    } catch (error) {
      return dateString;
    }
  }

  /**
   * Calculate days until expiry
   */
  getDaysUntilExpiry(expDate: string | null): number | null {
    if (!expDate) return null;
    
    try {
      const expiry = new Date(expDate);
      const today = new Date();
      const diffTime = expiry.getTime() - today.getTime();
      const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
      return diffDays;
    } catch (error) {
      return null;
    }
  }

  /**
   * Get expiry status for UI display
   */
  getExpiryStatus(expDate: string | null): 'expired' | 'expiring-soon' | 'good' | 'unknown' {
    const daysUntilExpiry = this.getDaysUntilExpiry(expDate);
    
    if (daysUntilExpiry === null) return 'unknown';
    if (daysUntilExpiry < 0) return 'expired';
    if (daysUntilExpiry <= 30) return 'expiring-soon';
    return 'good';
  }
}

// Export singleton instance
const loadoutService = new LoadoutService();
export default loadoutService;