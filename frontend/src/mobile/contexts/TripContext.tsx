import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { mobileApi, TripOrder, OrderDetail, WarehouseOrder } from '../services/mobileApi';

// Trip status progression
export type TripStatus = 'planning' | 'loading' | 'on_route' | 'delivering' | 'completed';

interface TripInfo {
  trip_id: number;
  trip_date: string;
  trip_city: string;
  trip_type: string;
  trip_vehicle_id: string;
  assigned_driver: number;
  status?: TripStatus;
}

interface TripStats {
  todayOrders: number;
  completedOrders: number;
  targetOrders: number;
  targetAchievement: number;
  currentBeat: string;
  routeStatus: TripStatus;
}

interface TripContextType {
  // Trip data
  tripId: number;
  tripInfo: TripInfo | null;
  orders: TripOrder[];
  warehouseOrders: WarehouseOrder[];
  stats: TripStats;
  
  // Loading states
  loading: boolean;
  error: string | null;
  
  // Actions
  loadTripData: (tripId: number) => Promise<void>;
  refreshOrders: () => Promise<void>;
  updateOrderInList: (orderId: number, updates: Partial<TripOrder>) => void;
  getTripStatus: () => TripStatus;
  setTripStatus: (status: TripStatus) => void;
}

const TripContext = createContext<TripContextType | undefined>(undefined);

export const useTripContext = () => {
  const context = useContext(TripContext);
  if (!context) {
    throw new Error('useTripContext must be used within a TripProvider');
  }
  return context;
};

interface TripProviderProps {
  children: ReactNode;
  initialTripId?: number;
}

export const TripProvider: React.FC<TripProviderProps> = ({ children, initialTripId = 197 }) => {
  const [tripId] = useState<number>(initialTripId);
  const [tripInfo, setTripInfo] = useState<TripInfo | null>(null);
  const [orders, setOrders] = useState<TripOrder[]>([]);
  const [warehouseOrders, setWarehouseOrders] = useState<WarehouseOrder[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [tripStatus, setTripStatus] = useState<TripStatus>('on_route');

  // Calculate trip statistics
  const stats: TripStats = {
    todayOrders: orders.length,
    completedOrders: orders.filter(o => o.order_status === 'Delivered' || o.order_status === 'Completed').length,
    targetOrders: orders.length,
    targetAchievement: orders.length > 0 
      ? Math.round((orders.filter(o => o.order_status === 'Delivered' || o.order_status === 'Completed').length / orders.length) * 100)
      : 0,
    currentBeat: tripInfo?.trip_city || 'Loading...',
    routeStatus: tripStatus,
  };

  /**
   * Load complete trip data including orders and inventory
   */
  const loadTripData = async (tripIdParam: number) => {
    setLoading(true);
    setError(null);

    try {
      // Load orders for this trip
      const ordersResponse = await mobileApi.getTripOrders(tripIdParam);
      if (ordersResponse.isSuccess && ordersResponse.data) {
        setOrders(ordersResponse.data.orders || []);
      }

      // Load warehouse orders (inventory)
      try {
        const inventoryResponse = await mobileApi.getVehicleInventory(tripIdParam);
        if (inventoryResponse.success) {
          setWarehouseOrders(inventoryResponse.warehouse_orders || []);
        }
      } catch (invError) {
        console.warn('Could not load warehouse orders:', invError);
        // Non-critical, continue
      }

      // Get trip info from response if available
      // TODO: Create dedicated trip info endpoint in backend
      if (orders.length > 0) {
        setTripInfo({
          trip_id: tripIdParam,
          trip_date: new Date().toISOString(),
          trip_city: orders[0]?.city || 'Unknown',
          trip_type: 'Delivery',
          trip_vehicle_id: 'MH01AB1234', // TODO: Get from API
          assigned_driver: 1, // TODO: Get from auth context
          status: tripStatus,
        });
      }

    } catch (err: any) {
      console.error('Error loading trip data:', err);
      setError(err.message || 'Failed to load trip data');
    } finally {
      setLoading(false);
    }
  };

  /**
   * Refresh orders list
   */
  const refreshOrders = async () => {
    try {
      const ordersResponse = await mobileApi.getTripOrders(tripId);
      if (ordersResponse.isSuccess && ordersResponse.data) {
        setOrders(ordersResponse.data.orders || []);
      }
    } catch (err: any) {
      console.error('Error refreshing orders:', err);
      setError(err.message || 'Failed to refresh orders');
    }
  };

  /**
   * Update a specific order in the list (after delivery, status change, etc.)
   */
  const updateOrderInList = (orderId: number, updates: Partial<TripOrder>) => {
    setOrders(prevOrders =>
      prevOrders.map(order =>
        order.order_no === orderId
          ? { ...order, ...updates }
          : order
      )
    );
  };

  /**
   * Get current trip status
   */
  const getTripStatus = (): TripStatus => {
    return tripStatus;
  };

  // Load initial trip data
  useEffect(() => {
    loadTripData(tripId);
  }, [tripId]);

  const value: TripContextType = {
    tripId,
    tripInfo,
    orders,
    warehouseOrders,
    stats,
    loading,
    error,
    loadTripData,
    refreshOrders,
    updateOrderInList,
    getTripStatus,
    setTripStatus,
  };

  return <TripContext.Provider value={value}>{children}</TripContext.Provider>;
};

export default TripContext;
