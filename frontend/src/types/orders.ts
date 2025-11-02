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
  driver: string;
  order_date: string; // YYYY-MM-DD format
  booking_date?: string; // ISO format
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