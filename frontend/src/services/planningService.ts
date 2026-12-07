import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

export interface Suggestion {
  order_no: number;
  order_number: string;
  brand: string | null;
  store: string | null;
  locality: string | null;
  quantity: number;
  vehicle_id: string | null;
  source: 'rule' | 'history' | 'none';
  confidence: number | null;
  reason: string;
  alternatives: Array<{ vehicle_id: string; orders: number }>;
  warnings: string[];
}

export interface SuggestResult {
  warehouse_id: number;
  orders: Suggestion[];
  vehicles: Array<{
    vehicle_id: string;
    orders: number;
    stops: number;
    units: number;
    max_stops: number | null;
    max_units: number | null;
    unavailable: boolean;
  }>;
  summary: { total: number; by_rule: number; by_history: number; needs_you: number; rules_used: number; history_orders: number };
}

export interface PlanningRule {
  rule_id?: number;
  rule_type: string;
  type_label?: string;
  warehouse_id: number | null;   // blank = every warehouse
  warehouse_name?: string | null;
  city?: string | null;          // derived from the warehouse
  vehicle_id: string | null;
  brand_id: number | null;
  brand_name?: string | null;
  store_id: number | null;
  store_name?: string | null;
  locality: string | null;
  value_int: number | null;
  value_list: string[] | null;
  on_date: string | null;
  priority: number;
  active: boolean;
  note: string | null;
  created_by?: string | null;
}

const headers = () => ({
  Authorization: `Bearer ${localStorage.getItem('access_token') || ''}`,
  'Content-Type': 'application/json',
});

const unwrap = (response: any) => {
  if (!response.data.isSuccess) throw new Error(response.data.message || 'Request failed');
  return response.data.data;
};

const errorMessage = (e: any) => e?.response?.data?.message || e?.message || 'Request failed';

export const planningService = {
  async suggest(warehouseId: string, planningDate?: string): Promise<SuggestResult> {
    try {
      return unwrap(await axios.post(`${API_BASE_URL}/planning/suggest`, { warehouse_id: warehouseId, planning_date: planningDate }, { headers: headers() }));
    } catch (e) {
      throw new Error(errorMessage(e));
    }
  },
  async ruleTypes(): Promise<Array<{ type: string; label: string }>> {
    return unwrap(await axios.get(`${API_BASE_URL}/planning/rule-types`, { headers: headers() }));
  },
  async listRules(warehouseId?: string): Promise<PlanningRule[]> {
    const q = warehouseId ? `?warehouse_id=${encodeURIComponent(warehouseId)}` : '';
    return unwrap(await axios.get(`${API_BASE_URL}/planning/rules${q}`, { headers: headers() }));
  },
  async createRule(rule: Partial<PlanningRule>) {
    try {
      return unwrap(await axios.post(`${API_BASE_URL}/planning/rules`, rule, { headers: headers() }));
    } catch (e) {
      throw new Error(errorMessage(e));
    }
  },
  async updateRule(id: number, changes: Partial<PlanningRule>) {
    try {
      return await axios.put(`${API_BASE_URL}/planning/rules/${id}`, changes, { headers: headers() });
    } catch (e) {
      throw new Error(errorMessage(e));
    }
  },
  async deleteRule(id: number) {
    try {
      return await axios.delete(`${API_BASE_URL}/planning/rules/${id}`, { headers: headers() });
    } catch (e) {
      throw new Error(errorMessage(e));
    }
  },
};
