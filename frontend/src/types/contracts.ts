// Contract Management (price book) types — see backend/contracts.py

export type PricingType = 'contract' | 'rate' | 'market';
export type DatedStatus = 'current' | 'scheduled' | 'ended';

export interface DropdownOption {
  Key: string;
  Value: string;
}

export interface ServiceCategory {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  item_count?: number;
  created_at: string | null;
}

export interface ServiceItem {
  id: number;
  name: string;
  category_id: number;
  category_name: string;
  pricing_type: PricingType;
  unit: string | null;
  overflow_item_id: number | null;
  overflow_item_name: string | null;
  vehicle_types: string[];
  is_active: boolean;
  cities_offered: string | null;
}

export interface CityPrice {
  id: number;
  city_id: number;
  city_name: string;
  service_item_id: number;
  service_name: string;
  category: string;
  pricing_type: PricingType;
  unit: string | null;
  rate: number;
  from_date: string;
  to_date: string | null;
  status: DatedStatus;
}

export interface RateContract {
  id: number;
  brand_id: number;
  brand_name: string;
  service_item_id: number;
  service_name: string;
  category: string;
  pricing_type: PricingType;
  unit: string | null;
  discount_perc: number;
  from_date: string;
  to_date: string | null;
  contract_reference: string | null;
  status: DatedStatus;
  warning: string | null;
}

export interface BrandPriceRow {
  city_name: string;
  service_name: string;
  category: string;
  unit: string | null;
  city_rate: number;
  discount_perc: number;
  brand_rate: number;
}

export interface ContractLine {
  line_id?: number;
  service_item_id: number | '';
  service_name?: string;
  category?: string;
  unit?: string | null;
  monthly_qty: number | '';
  rate: number | '';
  monthly_value?: number;
  vehicle_id: string | null;
  vehicle_name?: string | null;
  vehicle_type?: string | null;
  overflow_item_name?: string | null;
  notes?: string | null;
}

export type ContractState = 'draft' | 'active' | 'upcoming' | 'ended' | 'cancelled';

export interface BrandContract {
  contract_id: number;
  brand_id: number;
  brand_name: string;
  city_id: number;
  city_name: string;
  contract_reference: string | null;
  from_date: string;
  to_date: string | null;
  status: 'draft' | 'active' | 'cancelled';
  state: ContractState;
  notes: string | null;
  lines: ContractLine[];
  monthly_value: number;
}

export interface Vehicle {
  vehicle_id: string;
  vehicle_name: string;
  vehicle_type: string;
  city_id: number;
  city_name: string;
  contract_id: number | null;
  contract_brand: string | null;
}

/** What a secondary order (drop) is charged — backend/services/order_charges.py */
export interface OrderCharge {
  stage: 'estimate' | 'planned' | 'final';
  basis: 'included' | 'contract' | 'rate_contract' | 'city_rate' | 'market' | 'not_offered' | 'no_contract' | 'no_item';
  basis_label: string;
  service_name: string | null;
  unit: string | null;
  qty: number | null;
  rate: number | null;
  amount: number | null;
  city_rate: number | null;
  discount_perc: number | null;
  contract_id: number | null;
  vehicle_id: string | null;
  vehicle_name?: string | null;
  trip_id?: number | null;
  on_date?: string | null;
  same_drop_as: string | null;
  warning: string | null;
  note?: string | null;
  estimate?: boolean;
}
