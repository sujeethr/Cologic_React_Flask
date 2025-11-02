export interface CityPrice {
  id: number;
  city_id?: number;
  city_name: string;
  service_item_id?: number;
  service_name: string;
  category: string;
  rate: number;
  from_date: string | null;
  to_date: string | null;
}

export interface BrandPrice {
  id: number;
  discount_id: number;
  contract_id: number;
  brand_id: number;
  brand_name: string;
  service_item_id: number;
  service_name: string;
  category: string;
  qty_agmt_reqd: boolean;
  has_access: boolean;
  
  // Pricing fields
  discount_perc: number;
  city_rate: number;
  effective_price: number | null;
  
  // Contract fields (for agreement-required items)
  committed_qty?: number | null;
  committed_rate?: number | null;
  contract_from?: string | null;
  contract_to?: string | null;
  contract_reference?: string | null;
  contract_city_id?: number | null;
  
  // Discount fields
  from_date: string | null;
  to_date: string | null;
  approval_status: string;
  discount_reference?: string | null;
  
  // Future Discount fields
  future_discount_perc: number;
  future_from_date: string | null;
  future_to_date: string | null;
  future_discount_reference?: string | null;
  
  // Location fields
  city_name: string;
  city_id: number;
}

export interface Contract {
  id: number;
  brand_name: string;
  service_name: string;
  category: string;
  discount_perc: number;
  from_date: string | null;
  to_date: string | null;
  approval_status: string;
  contract_reference: string | null;
}

export interface ServiceCategory {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  created_at: string | null;
}

export interface ServiceItem {
  id: number;
  name: string;
  category_id: number;
  category_name: string;
  rate_agmt_reqd: boolean;
  qty_agmt_reqd: boolean;
  is_active: boolean;
  created_at: string | null;
}