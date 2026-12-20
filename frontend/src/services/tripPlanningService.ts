import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

export interface PendingOrder {
  order_no?: number;
  order_number: string;
  brand_id: number;
  brand_name: string;
  store_id?: number;
  store_name?: string;
  city: string;
  locality?: string;
  quantity: number;
  delivery_date: string;
  invoice_id?: string;
  invoice_amount?: number;
  invoice_date?: string;
}

/** Charge totals for a group of drops (brand group, trip or staged plan). */
/** Trip charges (contracting v2, distribution_pricing.py): per trip by the truck's size, one charge per customer. */
export interface ChargeTotal {
  amount: number;
  unpriced: number;      // customers without a price (no truck / item / rate)
  customers?: number;
  included?: number;     // customers on a vehicle dedicated to them
  truck?: string | null;
}

export interface BrandGroup {
  group_key: string;
  brand_id: number;
  brand_name: string;
  city: string;
  order_count: number;
  total_quantity: number;
  order_numbers?: string[];
  store_count: number;
  stores?: string[];
  charge?: ChargeTotal | null;
}

export interface Vehicle {
  vehicleiid: number;
  vehicleid: string;
  vehiclename: string;
  vehicletype: string;
  vehiclecapacity: number;
  vehicleownership: string;
  city: string;
  city_id: number;
  warehouse_id: number;
  trip_info?: {
    trip_id: number;
    orders_count: number;
    charge?: ChargeTotal | null;
  };
  is_assigned: boolean;
  display_name: string;
  // From Admin › Vehicles: the name, and the truck (registration) on the planning date
  vehicle_name?: string | null;
  regn_no?: string | null;
  size_name?: string | null;
  temperature?: string | null;
  vendor_name?: string | null;
  brand_name?: string | null;
  use_type?: string | null;
}

export interface TripAssignmentRequest {
  vehicle_id: string;
  orders: string[] | number[]; // Brand group keys ("brand_warehouse") or order numbers
  mode: 'brand' | 'invoice';
  planning_date: string;
  warehouse_id: string;        // the Cologic warehouse being planned (the city comes from it)
  city?: string;
}

/** A Cologic warehouse trips are planned from (migration 026): e.g. WH_Mum 01 (Mumbai + Pune), Bhiwandi Warehouse. */
export interface PlanningWarehouse {
  warehouse_id: number;
  warehouse_name: string;
  city_id: number | null;
  city_name: string | null;
  label: string;
  vehicles: number;
}

export interface TripAssignmentResponse {
  isSuccess: boolean;
  message: string;
  data?: {
    trip_id: number;
    vehicle_id: string;
    orders_assigned: number[];
    assignment_count: number;
    warehouse_order?: {
      warehouse_order_id: number;
      total_products: number;
      total_quantity: number;
      status: string;
    };
    warehouse_warnings?: string[];
    warehouse_order_result?: any;
  };
  errors?: any;
}

class TripPlanningService {
  private getAuthHeaders() {
    const token = localStorage.getItem('access_token');
    return {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json'
    };
  }

  /**
   * Get pending orders for trip planning (next day delivery)
   */
  async getPendingOrders(
    warehouseId?: string,
    planningDate?: string,
    mode: 'brand' | 'invoice' = 'brand'
  ): Promise<{ orders: (PendingOrder | BrandGroup)[], count: number, planning_date: string }> {
    try {
      const params = new URLSearchParams();
      if (warehouseId) params.append('warehouse_id', warehouseId);
      if (planningDate) params.append('planning_date', planningDate);
      params.append('mode', mode);

      const response = await axios.get(
        `${API_BASE_URL}/orders/trip-planning/pending-orders?${params.toString()}`,
        { headers: this.getAuthHeaders() }
      );

      if (response.data.isSuccess) {
        return {
          orders: response.data.data,
          count: response.data.count,
          planning_date: new Date().toISOString().split('T')[0] // Use current date
        };
      } else {
        throw new Error(response.data.message || 'Failed to fetch pending orders');
      }
    } catch (error: any) {
      console.error('Error fetching pending orders:', error);
      throw new Error(error.response?.data?.message || 'Failed to fetch pending orders');
    }
  }

  /**
   * Get available vehicles for trip planning
   */
  async getAvailableVehicles(
    warehouseId?: string,
    planningDate?: string
  ): Promise<{ vehicles: Vehicle[], count: number, planning_date: string }> {
    try {
      const params = new URLSearchParams();
      if (warehouseId) params.append('warehouse_id', warehouseId);
      if (planningDate) params.append('planning_date', planningDate);

      const response = await axios.get(
        `${API_BASE_URL}/orders/trip-planning/available-vehicles?${params.toString()}`,
        { headers: this.getAuthHeaders() }
      );

      if (response.data.isSuccess) {
        return {
          vehicles: response.data.data,
          count: response.data.count,
          planning_date: new Date().toISOString().split('T')[0] // Use current date
        };
      } else {
        throw new Error(response.data.message || 'Failed to fetch available vehicles');
      }
    } catch (error: any) {
      console.error('Error fetching available vehicles:', error);
      throw new Error(error.response?.data?.message || 'Failed to fetch available vehicles');
    }
  }

  /**
   * Assign orders to a vehicle for trip planning
   */
  async assignOrdersToTrip(request: TripAssignmentRequest): Promise<TripAssignmentResponse> {
    try {
      const response = await axios.post(
        `${API_BASE_URL}/orders/trip-planning/assign-trip`,
        request,
        { headers: this.getAuthHeaders() }
      );

      return response.data;
    } catch (error: any) {
      console.error('Error assigning orders to trip:', error);
      return {
        isSuccess: false,
        message: error.response?.data?.message || 'Failed to assign orders to trip',
        errors: error.response?.data?.errors
      };
    }
  }

  /**
   * Remove orders from trip assignment
   */
  async unassignOrdersFromTrip(
    tripId: number, 
    orders?: number[]
  ): Promise<TripAssignmentResponse> {
    try {
      const response = await axios.post(
        `${API_BASE_URL}/orders/trip-planning/unassign-trip`,
        { trip_id: tripId },
        { headers: this.getAuthHeaders() }
      );

      return response.data;
    } catch (error: any) {
      console.error('Error unassigning orders from trip:', error);
      return {
        isSuccess: false,
        message: error.response?.data?.message || 'Failed to unassign orders from trip',
        errors: error.response?.data?.errors
      };
    }
  }

  /** Cologic warehouses trips are planned from (planning, Trips, loadout and beats pick one of these). */
  async getWarehouses(): Promise<PlanningWarehouse[]> {
    try {
      const response = await axios.get(`${API_BASE_URL}/orders/trip-planning/warehouses`, { headers: this.getAuthHeaders() });
      return response.data.isSuccess && Array.isArray(response.data.data) ? response.data.data : [];
    } catch (error) {
      console.error('Error fetching planning warehouses:', error);
      return [];
    }
  }

  /**
   * Get list of cities for filtering
   */
  async getCities(): Promise<string[]> {
    try {
      // Use the simple cities endpoint to get all available cities
      const response = await axios.get(`${API_BASE_URL}/orders/cities`, {
        headers: this.getAuthHeaders()
      });
      
      if (response.data.isSuccess && Array.isArray(response.data.data)) {
        return response.data.data;
      }
      
      return [];
    } catch (error) {
      console.error('Error fetching cities:', error);
      return [];
    }
  }
}

export const tripPlanningService = new TripPlanningService();