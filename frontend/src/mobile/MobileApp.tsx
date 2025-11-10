import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './contexts/AuthContext';
import MobileLogin from './components/MobileLogin';
import MobileDashboard from './components/MobileDashboard';
import MobileBeats from './components/MobileBeats';
import { useAuth } from './contexts/AuthContext';

// Protected route component for mobile
const ProtectedMobileRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, loading } = useAuth();
  
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500 mx-auto"></div>
          <p className="mt-2 text-gray-600">Loading...</p>
        </div>
      </div>
    );
  }
  
  return isAuthenticated ? <>{children}</> : <Navigate to="login" replace />;
};

const MobileApp: React.FC = () => {
  return (
    <AuthProvider>
      <div className="mobile-app min-h-screen bg-gray-50">
        <Routes>
          <Route path="login" element={<MobileLogin />} />
          <Route 
            path="dashboard" 
            element={
              <ProtectedMobileRoute>
                <MobileDashboard />
              </ProtectedMobileRoute>
            } 
          />
          <Route 
            path="beats" 
            element={
              <ProtectedMobileRoute>
                <MobileBeats />
              </ProtectedMobileRoute>
            } 
          />
          {/* Default route - redirect to dashboard and let ProtectedRoute handle auth */}
          <Route path="/" element={<Navigate to="dashboard" replace />} />
        </Routes>
      </div>
    </AuthProvider>
  );
};

export default MobileApp;