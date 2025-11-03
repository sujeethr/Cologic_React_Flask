// Trip Planning related types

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
}

export interface BrandGroup {
  group_key: string;
  brand_id: number;
  brand_name: string;
  city: string;
  order_count: number;
  total_quantity: number;
  order_numbers: string[];
  store_count: number;
  stores: string[];
}

export interface Vehicle {
  vehicleiid?: number;
  vehicleid: string;
  vehicleId?: string; // Alternative field name for compatibility
  vehiclename: string;
  vehicletype: string;
  vehiclecapacity: number;
  capacity: number; // Alternative field name for compatibility
  vehicleownership: string;
  city: string;
  city_id: number;
  warehouse_id: number;
  trip_id?: number;
  trip_info?: {
    trip_id: number;
    orders_count: number;
  };
  is_assigned: boolean;
  display_name: string;
}

export interface TripAssignmentRequest {
  vehicle_id: string;
  order_ids: string[];
}

export interface TripUnassignmentRequest {
  trip_id: number;
}

export interface Trip {
  trip_id: number;
  trip_date: string;
  trip_vehicle_id: string;
  orders: PendingOrder[];
}