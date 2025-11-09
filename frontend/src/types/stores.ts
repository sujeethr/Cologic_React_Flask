export interface Store {
  store_id: number;
  store_name: string;
  store_locality: string;
  address: string;
  city_id: number;
  brand_master: string;
  locality_1: string;
  salesman_name: string;
  status: string;
  warehouse_master: string;
  latitude?: number;
  longitude?: number;
  google_place_id?: string;
}

export interface StoreFormData {
  store_name: string;
  store_locality: string;
  address: string;
  city_id: number;
  brand_master: string;
  locality_1: string;
  salesman_name: string;
  status: 'active' | 'inactive';
  warehouse_master: string;
  latitude?: number;
  longitude?: number;
  google_place_id?: string;
}

export interface GeocodingResult {
  lat: number;
  lng: number;
  formatted_address: string;
  place_id: string;
  types: string[];
}

export interface MapPosition {
  lat: number;
  lng: number;
}

export interface StoreFilters {
  brandId?: number;
  cityId?: number;
}

export interface DropdownItem {
  Key: string;
  Value: string;
}

export interface GeocodingStatus {
  total_stores: number;
  need_geocoding: number;
  geocoded: number;
  completion_percentage: number;
  total_stores_in_database?: number;
  stores_without_address?: number;
  eligible_for_geocoding?: number;
}