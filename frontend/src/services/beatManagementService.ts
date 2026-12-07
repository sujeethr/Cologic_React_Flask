import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000/api/v1/beat-management';

// Types
export interface AppUser {
  user_id: number;
  email: string;
  name: string;
  role: 'admin' | 'warehouse_manager' | 'driver' | 'salesman';
  city?: string;
  city_id?: number;
  warehouse_id?: number;
  warehouse_name?: string;
  phone?: string;
  photo_url?: string;
  is_active: boolean;
  last_login?: string;
  created_at?: string;
  updated_at?: string;
}

export interface BeatAssignment {
  assignment_id: number;
  trip_id: number;
  user_id: number;
  user_name: string;
  vehicle_id?: number;
  vehicle_name?: string;
  vehicle_id_display?: string;
  assignment_date: string;
  status: 'assigned' | 'accepted' | 'in_progress' | 'completed' | 'cancelled';
  trip_city: string;
  warehouse_name?: string | null;
  trip_type: string;
  assigned_at?: string;
  accepted_at?: string;
  started_at?: string;
  completed_at?: string;
  notes?: string;
  created_at?: string;
  updated_at?: string;
}

export interface Trip {
  trip_id: number;
  trip_date?: string;
  trip_city: string;
  trip_type: string;
  trip_vehicle_id?: string;
  assigned_driver?: number;
  orders_count: number;
}

export interface Vehicle {
  vehicleiid: number;
  vehicleid: string;
  vehiclename: string;
  vehicletype: string;
  vehiclecapacity?: number;
  vehicleownership: string;
  city?: string;
  city_id?: number;
  warehouse_id?: number;
}

export interface AvailableResources {
  available_users: AppUser[];
  available_trips: Trip[];
  available_vehicles: Vehicle[];
}

export interface PaginationInfo {
  page: number;
  pages: number;
  per_page: number;
  total: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  error?: string;
  message?: string;
}

export interface UsersResponse {
  success: boolean;
  users: AppUser[];
  pagination: PaginationInfo;
  filters: {
    cities: string[];
    roles: string[];
    warehouses: Array<{warehouse_id: number; warehouse_name: string}>;
  };
}

export interface BeatsResponse {
  success: boolean;
  beats: BeatAssignment[];
  pagination: PaginationInfo;
  filters: {
    cities: string[];
    statuses: string[];
  };
}

// Get auth token from localStorage
const getAuthToken = (): string => {
  return localStorage.getItem('access_token') || '';
};

// Create axios instance with interceptors
const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Add auth token to requests
apiClient.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Handle response errors
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Handle unauthorized access
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

class BeatManagementService {
  // User Management APIs
  async getUsers(params: {
    page?: number;
    per_page?: number;
    search?: string;
    role?: string;
    city?: string;
    warehouse_id?: number;
    is_active?: string;
  } = {}): Promise<UsersResponse> {
    try {
      const response = await apiClient.get('/users', { params });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch users');
    }
  }

  async createUser(userData: {
    name: string;
    email: string;
    role: string;
    city?: string;
    city_id?: number;
    warehouse_id?: number;
    phone?: string;
    photo_url?: string;
    is_active?: boolean;
  }): Promise<ApiResponse<AppUser>> {
    try {
      const response = await apiClient.post('/users', userData);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to create user');
    }
  }

  async updateUser(userId: number, userData: Partial<AppUser>): Promise<ApiResponse<AppUser>> {
    try {
      const response = await apiClient.put(`/users/${userId}`, userData);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to update user');
    }
  }

  async deleteUser(userId: number): Promise<ApiResponse<void>> {
    try {
      const response = await apiClient.delete(`/users/${userId}`);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to delete user');
    }
  }

  // Beat Assignment APIs
  async getBeats(params: {
    page?: number;
    per_page?: number;
    search?: string;
    status?: string;
    city?: string;
    warehouse_id?: string;   // the trip's Cologic warehouse, or All
    assignment_date?: string;
    user_id?: number;
  } = {}): Promise<BeatsResponse> {
    try {
      const response = await apiClient.get('/beats', { params });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch beat assignments');
    }
  }

  async createBeat(beatData: {
    trip_id: number;
    user_id: number;
    vehicle_id?: number;
    assignment_date: string;
    status?: string;
    notes?: string;
  }): Promise<ApiResponse<BeatAssignment>> {
    try {
      const response = await apiClient.post('/beats', beatData);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to create beat assignment');
    }
  }

  async updateBeat(assignmentId: number, beatData: Partial<BeatAssignment>): Promise<ApiResponse<BeatAssignment>> {
    try {
      const response = await apiClient.put(`/beats/${assignmentId}`, beatData);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to update beat assignment');
    }
  }

  async deleteBeat(assignmentId: number): Promise<ApiResponse<void>> {
    try {
      const response = await apiClient.delete(`/beats/${assignmentId}`);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to delete beat assignment');
    }
  }

  // Helper APIs
  async getAvailableResources(params: {
    assignment_date: string;
    city?: string;
  }): Promise<AvailableResources> {
    try {
      const response = await apiClient.get('/available-resources', { params });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch available resources');
    }
  }

  // Dashboard/Summary APIs
  async getUserSummary(userId: number): Promise<{
    user: AppUser;
    current_assignments: BeatAssignment[];
    assignment_history: BeatAssignment[];
  }> {
    try {
      const response = await apiClient.get(`/users/${userId}/summary`);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch user summary');
    }
  }

  async getAssignmentSummary(date: string): Promise<{
    total_assignments: number;
    by_status: Record<string, number>;
    by_city: Record<string, number>;
    unassigned_trips: Trip[];
    available_users: AppUser[];
  }> {
    try {
      const response = await apiClient.get(`/summary/${date}`);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch assignment summary');
    }
  }

  // Bulk operations
  async bulkAssignBeats(assignments: Array<{
    trip_id: number;
    user_id: number;
    vehicle_id?: number;
    assignment_date: string;
  }>): Promise<ApiResponse<BeatAssignment[]>> {
    try {
      const response = await apiClient.post('/beats/bulk', { assignments });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to create bulk assignments');
    }
  }

  async replicateBeats(sourceDate: string, targetDate: string): Promise<ApiResponse<BeatAssignment[]>> {
    try {
      const response = await apiClient.post('/beats/replicate', { sourceDate, targetDate });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to replicate beat assignments');
    }
  }

  // Trip management
  async getTripsByCity(city: string): Promise<ApiResponse<any[]>> {
    try {
      const response = await apiClient.get('/trips', { params: { city } });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch trips');
    }
  }

  async assignDriverToTrip(tripId: number, driverId: number): Promise<ApiResponse<any>> {
    try {
      const response = await apiClient.put(`/trips/${tripId}/assign-driver`, { driver_id: driverId });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to assign driver to trip');
    }
  }

  async updateTripStatus(tripId: number, status: string): Promise<ApiResponse<any>> {
    try {
      const response = await apiClient.put(`/trips/${tripId}/status`, { status });
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to update trip status');
    }
  }

  async getTripDetails(tripId: number): Promise<ApiResponse<any>> {
    try {
      const response = await apiClient.get(`/trips/${tripId}`);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to fetch trip details');
    }
  }

  async updateTrip(tripId: number, data: any): Promise<ApiResponse<any>> {
    try {
      const response = await apiClient.put(`/trips/${tripId}`, data);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to update trip');
    }
  }

  async deleteTrip(tripId: number): Promise<ApiResponse<any>> {
    try {
      const response = await apiClient.delete(`/trips/${tripId}`);
      return response.data;
    } catch (error: any) {
      throw new Error(error.response?.data?.error || 'Failed to delete trip');
    }
  }
}

export const beatManagementService = new BeatManagementService();
export default beatManagementService;