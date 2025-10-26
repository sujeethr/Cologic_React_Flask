import { SecondaryOrder, InventoryItem } from '../types/orders';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

class OrdersApiService {
  private getAuthHeaders(): HeadersInit {
    const token = localStorage.getItem('access_token');
    return {
      'Content-Type': 'application/json',
      'Authorization': token ? `Bearer ${token}` : ''
    };
  }

  private async handleResponse(response: Response) {
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({ message: 'Network error' }));
      throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
    }
    return response.json();
  }

  // Secondary Orders API
  async getSecondaryOrders(params?: {
    page?: number;
    per_page?: number;
    search?: string;
    status?: string;
    city?: string;
    start_date?: string;
    end_date?: string;
    sort_by?: string;
    sort_order?: string;
  }) {
    const queryParams = new URLSearchParams();
    if (params?.page) queryParams.append('page', params.page.toString());
    if (params?.per_page) queryParams.append('per_page', params.per_page.toString());
    if (params?.search) queryParams.append('search', params.search);
    if (params?.status && params.status !== 'All') queryParams.append('status', params.status);
    if (params?.city && params.city !== 'All') queryParams.append('city', params.city);
    if (params?.start_date) queryParams.append('start_date', params.start_date);
    if (params?.end_date) queryParams.append('end_date', params.end_date);
    if (params?.sort_by) queryParams.append('sort_by', params.sort_by);
    if (params?.sort_order) queryParams.append('sort_order', params.sort_order);

    const response = await fetch(
      `${API_BASE_URL}/orders/secondary-orders?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  async createSecondaryOrder(orderData: Partial<SecondaryOrder>) {
    const response = await fetch(`${API_BASE_URL}/orders/secondary-orders`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(orderData),
    });

    return this.handleResponse(response);
  }

  async updateSecondaryOrder(orderId: number, orderData: Partial<SecondaryOrder>) {
    const response = await fetch(`${API_BASE_URL}/orders/secondary-orders/${orderId}`, {
      method: 'PUT',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(orderData),
    });

    return this.handleResponse(response);
  }

  async deleteSecondaryOrder(orderId: number) {
    const response = await fetch(`${API_BASE_URL}/orders/secondary-orders/${orderId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }

  async getSecondaryOrder(orderId: number) {
    const response = await fetch(`${API_BASE_URL}/orders/secondary-orders/${orderId}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }

  // Inventory API
  async getInventory(params?: {
    page?: number;
    per_page?: number;
    search?: string;
    city?: string;
  }) {
    const queryParams = new URLSearchParams();
    if (params?.page) queryParams.append('page', params.page.toString());
    if (params?.per_page) queryParams.append('per_page', params.per_page.toString());
    if (params?.search) queryParams.append('search', params.search);
    if (params?.city && params.city !== 'All') queryParams.append('city', params.city);

    const response = await fetch(
      `${API_BASE_URL}/orders/inventory?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Lookup APIs
  async getCities() {
    const response = await fetch(`${API_BASE_URL}/orders/cities`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }

  async getBrands() {
    const response = await fetch(`${API_BASE_URL}/orders/brands`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }
}

export const ordersApiService = new OrdersApiService();