import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './contexts/AuthContext';
import { TripProvider } from './contexts/TripContext';
import MobileLogin from './components/MobileLogin';
import MobileDashboard from './components/MobileDashboard';
import MobileBeats from './components/MobileBeats';
import MobileInventory from './components/MobileInventory';
import MobileRoute from './components/MobileRoute';
import MobileOrders from './components/MobileOrders';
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
  
  return isAuthenticated ? <>{children}</> : <Navigate to="/mobile/login" replace />;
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
                <TripProvider initialTripId={197}>
                  <MobileDashboard />
                </TripProvider>
              </ProtectedMobileRoute>
            } 
          />
          <Route 
            path="beats" 
            element={
              <ProtectedMobileRoute>
                <TripProvider initialTripId={197}>
                  <MobileBeats />
                </TripProvider>
                </ProtectedMobileRoute>
              } 
            />
            <Route 
              path="inventory" 
              element={
                <ProtectedMobileRoute>
                  <TripProvider initialTripId={197}>
                    <MobileInventory />
                  </TripProvider>
                </ProtectedMobileRoute>
              } 
            />
            <Route 
              path="route" 
              element={
                <ProtectedMobileRoute>
                  <TripProvider initialTripId={197}>
                    <MobileRoute />
                  </TripProvider>
                </ProtectedMobileRoute>
              } 
            />
            <Route 
              path="orders" 
              element={
                <ProtectedMobileRoute>
                  <TripProvider initialTripId={197}>
                    <MobileOrders />
                  </TripProvider>
                </ProtectedMobileRoute>
              } 
            />
            {/* Default route - redirect to login first */}
            <Route path="/" element={<Navigate to="login" replace />} />
          </Routes>
        </div>
    </AuthProvider>
  );
};

export default MobileApp;