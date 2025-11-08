import { PrimaryOrder } from '../types/orders';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

class PrimaryOrdersApiService {
  private getAuthHeaders(): HeadersInit {
    const token = localStorage.getItem('access_token');
    return {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    };
  }

  private async handleResponse(response: Response) {
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({ message: response.statusText }));
      throw new Error(errorData.message || `HTTP error! status: ${response.status}`);
    }
    return response.json();
  }

  // Primary Orders API
  async getPrimaryOrders(params?: {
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
      `${API_BASE_URL}/primary-orders/primary-orders?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  async createPrimaryOrder(orderData: Partial<PrimaryOrder>) {
    const response = await fetch(`${API_BASE_URL}/primary-orders/primary-orders`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(orderData),
    });

    return this.handleResponse(response);
  }

  async updatePrimaryOrder(orderId: number, orderData: Partial<PrimaryOrder>) {
    const response = await fetch(`${API_BASE_URL}/primary-orders/primary-orders/${orderId}`, {
      method: 'PUT',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(orderData),
    });

    return this.handleResponse(response);
  }

  async deletePrimaryOrder(orderId: number) {
    const response = await fetch(`${API_BASE_URL}/primary-orders/primary-orders/${orderId}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }

  async getPrimaryOrder(orderId: number) {
    const response = await fetch(`${API_BASE_URL}/primary-orders/primary-orders/${orderId}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }

  // Dropdown APIs - reusing existing endpoints from orders API
  async getBrands() {
    const response = await fetch(`${API_BASE_URL}/orders/dropdown/brands`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
  }

  async getCities(brandId?: number) {
    const queryParams = new URLSearchParams();
    if (brandId) queryParams.append('brandId', brandId.toString());

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/cities?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  async searchProducts(params: {
    searchText: string;
    brandId?: number;
    cityId?: number;
    lookupName?: string;
    dataSize?: number;
    inventoryCheck?: boolean;
  }) {
    const queryParams = new URLSearchParams();
    queryParams.append('searchText', params.searchText);
    queryParams.append('lookupName', params.lookupName || 'ProductSKU');
    if (params.brandId) queryParams.append('brandId', params.brandId.toString());
    if (params.cityId) queryParams.append('cityId', params.cityId.toString());
    if (params.dataSize) queryParams.append('dataSize', params.dataSize.toString());
    if (params.inventoryCheck) queryParams.append('inventoryCheck', params.inventoryCheck.toString());

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/products/search?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Note: The orders API doesn't have a batch endpoint, so we'll need to either:
  // 1. Add it to orders.py, or 
  // 2. Keep this one in primary orders API as it's specific functionality
  // For now, keeping it as is since batches might be specific to primary orders
  async getProductBatches(productId: number) {
    // This might need to be implemented in orders.py or kept specific to primary orders
    // For now, we'll comment this out and handle batches differently
    throw new Error('Product batches endpoint needs to be implemented or handled differently');
  }
}

export const primaryOrdersApiService = new PrimaryOrdersApiService();