import { SecondaryOrder } from '../types/orders';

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

  // Generic GET method
  async get(endpoint: string) {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    });

    return this.handleResponse(response);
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

  // ============================================
  // DROPDOWN APIS
  // ============================================

  // Get brands for dropdown selection
  async getDropdownBrands(brandId?: number, cityId?: number) {
    const queryParams = new URLSearchParams();
    if (brandId) queryParams.append('brandId', brandId.toString());
    if (cityId) queryParams.append('cityId', cityId.toString());

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/brands?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Get stores for dropdown selection, filtered by brand and/or city
  async getDropdownStores(brandId?: string, cityId?: string, detailed?: boolean) {
    const queryParams = new URLSearchParams();
    if (brandId) queryParams.append('brandId', brandId);
    if (cityId) queryParams.append('cityId', cityId);
    if (detailed) queryParams.append('detailed', 'true');

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/stores?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Get warehouses for dropdown selection, filtered by brand and/or city
  async getDropdownWarehouses(brandId?: string, cityId?: string) {
    const queryParams = new URLSearchParams();
    if (brandId) queryParams.append('brandId', brandId);
    if (cityId) queryParams.append('cityId', cityId);

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/warehouses?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Get cities for dropdown - filtered by brand if provided
  async getDropdownCities(brandId?: string) {
    const queryParams = new URLSearchParams();
    if (brandId) queryParams.append('brandId', brandId);

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/cities?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Advanced product search with filtering and inventory checking
  async searchProductsSKU(params: {
    lookupName?: string;
    searchText?: string;
    brandId?: number;
    cityId?: number;
    inventoryCheck?: boolean;
    dataSize?: number;
  }) {
    const queryParams = new URLSearchParams();
    if (params.lookupName) queryParams.append('lookupName', params.lookupName);
    if (params.searchText) queryParams.append('searchText', params.searchText);
    if (params.brandId) queryParams.append('brandId', params.brandId.toString());
    if (params.cityId) queryParams.append('cityId', params.cityId.toString());
    if (params.inventoryCheck !== undefined) queryParams.append('inventoryCheck', params.inventoryCheck.toString());
    if (params.dataSize) queryParams.append('dataSize', params.dataSize.toString());

    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/products/search?${queryParams}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Get available batches for a specific product
  async getProductBatches(skuId: number) {
    const response = await fetch(
      `${API_BASE_URL}/orders/dropdown/products/${skuId}/batches`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Get pre-computed trip assignments (replaces real-time route optimization)
  async getTripAssignments(tripId: number) {
    const response = await fetch(
      `${API_BASE_URL}/orders/trips/${tripId}/assignments`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }

  // Confirm trip with route optimization
  async confirmTrip(tripId: number) {
    const response = await fetch(
      `${API_BASE_URL}/orders/trips/${tripId}/confirm`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
      }
    );

    return this.handleResponse(response);
  }
}

export const ordersApiService = new OrdersApiService();