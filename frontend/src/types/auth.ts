// Authentication related types that match the Django backend

export interface LoginRequest {
  email: string;
  password: string;
  rememberMe?: boolean;
}

export interface LoginResponse {
  isSuccess: boolean;
  user?: User;
  tokens?: {
    access: string;
    refresh: string;
  };
  message: string;
  errors?: Record<string, string[]>;
}

export interface User {
  login_iid: number;
  login_user_id?: string;
  login_email_id: string;
  user_name?: string;
  full_name?: string;
  profile_file?: string;
  customer_id?: number;
  supplier_id?: number;
  employee_id?: number;
  status_id?: number;
  last_login_date?: string;
  site_id?: number;
  is_active: boolean;
  first_name?: string;
  last_name?: string;
  
  // Additional fields from .NET response
  loginID: string;
  userID: number;
  enableDeviceAccess: boolean;
  enableForceLogout: boolean;
  requirePasswordReset: boolean;
  isShareHolder: boolean;
  sessionId: string;
  active_sessions?: number;
}

export interface AuthState {
  isAuthenticated: boolean;
  user: User | null;
  tokens: {
    access: string | null;
    refresh: string | null;
  };
  loading: boolean;
  error: string | null;
}

export interface PasswordChangeRequest {
  oldPassword: string;
  newPassword: string;
  confirmPassword: string;
  sessionId?: string;
}

export interface ApiError {
  message: string;
  errors?: Record<string, string[]>;
  status?: number;
}