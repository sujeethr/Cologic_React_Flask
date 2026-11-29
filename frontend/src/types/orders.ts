export interface InventoryItem {
  id: number;
  product_name: string;
  brand_name: string;
  store_name: string;
  city: string;
  locality: string;
  trip: string;
  invoice_number: string;
  order_quantity: number;
  invoice_amount: number;
  cologic_charges: number;
  charge?: import("./contracts").OrderCharge | null;
  driver: string;
  order_date: string;
  status: string;
  attachments?: string;
  comments?: string;
}

// Interface for line items (maps to secondaryorderdetails table)
export interface SecondaryOrderDetail {
  id?: number;
  line_number: number;
  product_id?: number;
  product_name: string;
  batch_code: string;
  quantity: number;
  unit_price: number;
  total_amount: number;
  manufacturing_date?: string;
  expiry_date?: string;
  // AI matching metadata
  match_confidence?: number;
  match_type?: string;
}

export interface SecondaryOrder {
  id: number;
  order_no: number;
  order_number: string;
  brand_name: string;
  store_name: string;
  city: string;
  locality: string;
  trip: string;
  invoice_number: string;
  order_quantity: number;
  invoice_amount: number;
  cologic_charges: number;
  charge?: import("./contracts").OrderCharge | null;
  driver: string;
  order_date: string; // YYYY-MM-DD format
  booking_date?: string; // ISO format
  status_id?: number | null; // services/statuses.py — the app works on this, not on the status text
  status: 'Pending' | 'Accepted' | 'In Progress' | 'Completed' | 'Cancelled' | string;
  delivery_reqd_date?: string;
  invoice_date?: string;
  vehicle_id?: string;
  origin_warehouse_id?: number;
  order_brand_id?: number;
  store_id: number;
  order_city_id?: number;
  trip_assigned?: number;
  attachments?: File[];
  comments?: string;
  // Line items array (for Head & Sub-list structure)
  details?: SecondaryOrderDetail[];
}

// Primary Order Interfaces
export interface PrimaryOrderDetail {
  primary_order_detail_id?: number;
  primary_order_id?: number;
  line_number: number;
  product_id?: number;
  product_name: string;
  planned_qty: number;
  actual_qty?: number;
  batch_code: string;
  manufacturing_date?: string;
  expiry_date?: string;
  mfg_date?: string;
  exp_date?: string;
}

export interface PrimaryOrder {
  id?: number;
  primary_order_id: number;
  origin_wh_id?: number;
  destination_wh_id?: number;
  primary_movement_type?: string;
  primary_order_brand_id: number;
  brand_name?: string;
  warehouse_name?: string;
  primary_order_planned_date?: string;
  primary_order_total_qty?: number;
  primary_order_status?: 'Pending' | 'Accepted' | 'In Progress' | 'Completed' | 'Cancelled' | string;
  primary_order_booking_date?: string;
  primary_order_actual_date?: string;
  trip_assigned?: number;
  order_type_id?: number;
  order_type_name?: string;
  order_number?: string;
  vehicle_id?: string;
  display_date?: string;
  primary_transport_required?: boolean;
  city?: string;
  // Line items array
  details?: PrimaryOrderDetail[];
}