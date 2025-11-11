import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

// Get auth token from localStorage
const getAuthToken = (): string | null => {
  return localStorage.getItem('access_token');
};

// Create axios instance with auth
const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Add auth interceptor
apiClient.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Mobile API Service
export const mobileApi = {
  /**
   * Get trip assigned to a specific driver
   * @param driverId - Driver's user ID
   * @returns Trip data with vehicle and city information
   */
  getTripByDriver: async (driverId: number) => {
    try {
      // Note: This endpoint might need to be created in backend
      // For now, we'll use trip-planning endpoints
      const response = await apiClient.get(`/trip-planning/available-vehicles`);
      // Filter for trips assigned to this driver
      return response.data;
    } catch (error) {
      console.error('Error fetching driver trip:', error);
      throw error;
    }
  },

  /**
   * Get all orders assigned to a specific trip
   * @param tripId - Trip ID (e.g., 197)
   * @returns List of secondary orders with store details
   */
  getTripOrders: async (tripId: number) => {
    try {
      const response = await apiClient.get(`/orders/secondary-orders`, {
        params: {
          trip_id: tripId,
          per_page: 100, // Get all orders for the trip
        },
      });
      return response.data;
    } catch (error) {
      console.error(`Error fetching orders for trip ${tripId}:`, error);
      throw error;
    }
  },

  /**
   * Get complete order details with SKU list for delivery confirmation
   * @param orderId - Order number (order_no)
   * @returns Order details with items array
   */
  getOrderDetails: async (orderId: number) => {
    try {
      const response = await apiClient.get(`/orders/secondary-orders/${orderId}/details`);
      return response.data;
    } catch (error) {
      console.error(`Error fetching order details for ${orderId}:`, error);
      throw error;
    }
  },

  /**
   * Confirm delivery with actual quantities for each SKU
   * @param orderId - Order number
   * @param skuQuantities - Array of {order_detail_no, actual_qty}
   * @param notes - Optional delivery notes
   * @returns Delivery confirmation result
   */
  deliverOrder: async (
    orderId: number,
    skuQuantities: Array<{ order_detail_no: number; actual_qty: number }>,
    notes?: string
  ) => {
    try {
      const response = await apiClient.patch(`/orders/secondary-orders/${orderId}/deliver`, {
        items: skuQuantities,
        notes: notes || '',
      });
      return response.data;
    } catch (error) {
      console.error(`Error delivering order ${orderId}:`, error);
      throw error;
    }
  },

  /**
   * Update order status (for intermediate statuses like "In Transit")
   * @param orderId - Order number
   * @param status - New status
   * @returns Updated order data
   */
  updateOrderStatus: async (orderId: number, status: string) => {
    try {
      // Note: This might use the existing PUT endpoint
      const response = await apiClient.put(`/orders/secondary-orders/${orderId}`, {
        order_status: status,
      });
      return response.data;
    } catch (error) {
      console.error(`Error updating order status for ${orderId}:`, error);
      throw error;
    }
  },

  /**
   * Get vehicle inventory from warehouse orders
   * @param tripId - Trip ID
   * @returns Warehouse orders with product inventory
   */
  getVehicleInventory: async (tripId: number) => {
    try {
      const response = await apiClient.get(`/warehouse-orders/by-trip/${tripId}`);
      return response.data;
    } catch (error) {
      console.error(`Error fetching inventory for trip ${tripId}:`, error);
      throw error;
    }
  },

  /**
   * Get warehouse order details with SKU breakdown
   * @param whOrderId - Warehouse order ID
   * @returns Detailed warehouse order with items
   */
  getWarehouseOrderDetails: async (whOrderId: number) => {
    try {
      const response = await apiClient.get(`/loadout/warehouse-order-details/${whOrderId}`);
      return response.data;
    } catch (error) {
      console.error(`Error fetching warehouse order details for ${whOrderId}:`, error);
      throw error;
    }
  },

  /**
   * Get trip information
   * @param tripId - Trip ID
   * @returns Trip details (city, vehicle, date, etc.)
   */
  getTripInfo: async (tripId: number) => {
    try {
      // This endpoint might need to be created
      // For now, get from warehouse orders response
      const response = await apiClient.get(`/warehouse-orders/by-trip/${tripId}`);
      return response.data;
    } catch (error) {
      console.error(`Error fetching trip info for ${tripId}:`, error);
      throw error;
    }
  },
};

// Type definitions for API responses
export interface TripOrder {
  order_no: number;
  order_number: string;
  order_status: string;
  store_name: string;
  store_id: number;
  city: string;
  locality: string;
  order_quantity: number;
  invoice_amount: number;
  delivery_reqd_date: string;
  delivered_time?: string;
}

export interface OrderDetail {
  order_no: number;
  order_number: string;
  order_status: string;
  store_name: string;
  store_address: string;
  store_locality: string;
  store_latitude?: number;
  store_longitude?: number;
  brand_name: string;
  order_city: string;
  invoice_id: string;
  invoice_amount: number;
  items: OrderItem[];
  total_items: number;
  total_qty: number;
}

export interface OrderItem {
  order_detail_no: number;
  product_id: number;
  product_name: string;
  qty: number;
  actual_qty: number;
  unit_price: number;
  batch_code: string;
  mfg_date?: string;
  exp_date?: string;
}

export interface WarehouseOrder {
  wh_order_id: number;
  wh_order_status: string;
  wh_order_total_qty: number;
  wh_order_planned_date?: string;
  wh_movement_reference: string;
}

export interface VehicleInventoryItem {
  product_id: number;
  product_name: string;
  brand_name: string;
  quantity_available: number;
  quantity_booked: number;
  batch_code: string;
  mfg_date?: string;
  exp_date?: string;
}

export default mobileApi;
