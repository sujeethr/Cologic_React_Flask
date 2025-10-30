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
  brand_id: number;
  brand_name: string;
  service_item_id: number;
  service_name: string;
  category: string;
  discount_perc: number;
  city_rate: number;
  effective_price: number;
  city_name: string;
  city_id: number;
  from_date: string | null;
  to_date: string | null;
  approval_status: string;
  contract_reference?: string | null;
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