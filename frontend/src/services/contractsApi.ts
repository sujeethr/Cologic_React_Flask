import axios, { AxiosResponse } from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

export interface Contract {
  id?: number;
  title: string;
  description: string;
  client: string;
  status: 'draft' | 'active' | 'completed' | 'cancelled';
  startDate: string;
  endDate: string;
  value: number;
  createdAt?: string;
  updatedAt?: string;
}

class ContractsApi {
  private async request<T>(endpoint: string, options?: any): Promise<T> {
    try {
      const response: AxiosResponse<T> = await axios({
        url: `${API_BASE_URL}${endpoint}`,
        method: options?.method || 'GET',
        data: options?.data,
        headers: {
          'Content-Type': 'application/json',
          ...options?.headers,
        },
        ...options,
      });
      return response.data;
    } catch (error: any) {
      console.error(`API request failed for ${endpoint}:`, {
        message: error.message,
        status: error.response?.status,
        statusText: error.response?.statusText,
        data: error.response?.data,
        url: error.config?.url
      });
      throw error;
    }
  }

  async getAllContracts(): Promise<Contract[]> {
    return this.request<Contract[]>('/contracts');
  }

  async getContractById(id: number): Promise<Contract> {
    return this.request<Contract>(`/contracts/${id}`);
  }

  async createContract(contract: Omit<Contract, 'id' | 'createdAt' | 'updatedAt'>): Promise<Contract> {
    return this.request<Contract>('/contracts', {
      method: 'POST',
      data: contract,
    });
  }

  async updateContract(id: number, contract: Partial<Contract>): Promise<Contract> {
    return this.request<Contract>(`/contracts/${id}`, {
      method: 'PUT',
      data: contract,
    });
  }

  async deleteContract(id: number): Promise<void> {
    return this.request<void>(`/contracts/${id}`, {
      method: 'DELETE',
    });
  }

  async getContractsByStatus(status: Contract['status']): Promise<Contract[]> {
    return this.request<Contract[]>(`/contracts?status=${status}`);
  }

  async getBrandPrices(brandId: number): Promise<any[]> {
    try {
      return await this.request<any[]>(`/contracts/brand-prices?brand_id=${brandId}`);
    } catch (error: any) {
      console.error('getBrandPrices failed:', error);
      
      // If the endpoint doesn't exist, try alternative paths
      if (error.response?.status === 500 || error.response?.status === 404) {
        console.warn('Trying alternative endpoint path...');
        try {
          return await this.request<any[]>(`/brand-prices?brand_id=${brandId}`);
        } catch (altError) {
          console.error('Alternative endpoint also failed:', altError);
        }
      }
      throw error;
    }
  }
}

export const contractsApi = new ContractsApi();
export default contractsApi;
