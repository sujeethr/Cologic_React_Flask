import React, { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Paper,
  Typography,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Switch,
  FormControlLabel,
  Button,
  Chip,
  Alert,
  CircularProgress,
  Stack
} from '@mui/material';
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
} from '@dnd-kit/sortable';
import { RefreshOutlined, CalendarToday } from '@mui/icons-material';
import { 
  tripPlanningService, 
  PendingOrder, 
  BrandGroup, 
  Vehicle,
  TripAssignmentRequest 
} from '../../services/tripPlanningService';
import OrdersPane from './OrdersPane';
import VehiclesPane from './VehiclesPane';

const TripPlanningPage: React.FC = () => {
  // State management
  const [planningMode, setPlanningMode] = useState<'brand' | 'invoice'>('brand');
  const [selectedCity, setSelectedCity] = useState<string>('All');
  const [planningDate, setPlanningDate] = useState<string>('');
  const [pendingOrders, setPendingOrders] = useState<(PendingOrder | BrandGroup)[]>([]);
  const [availableVehicles, setAvailableVehicles] = useState<Vehicle[]>([]);
  const [cities, setCities] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [assignmentLoading, setAssignmentLoading] = useState<string | null>(null);

  // Initialize planning date to tomorrow
  useEffect(() => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    setPlanningDate(tomorrow.toISOString().split('T')[0]);
  }, []);

  // Load initial data
  const loadData = useCallback(async () => {
    // Only load data if a specific city is selected (not "All")
    if (selectedCity === 'All') {
      setPendingOrders([]);
      setAvailableVehicles([]);
      setLoading(false);
      return;
    }
    
    setLoading(true);
    setError(null);

    try {
      // Load pending orders and vehicles in parallel
      const [ordersResult, vehiclesResult, citiesResult] = await Promise.all([
        tripPlanningService.getPendingOrders(selectedCity, undefined, planningMode), // No date filter
        tripPlanningService.getAvailableVehicles(selectedCity, undefined), // No date filter
        tripPlanningService.getCities()
      ]);

      setPendingOrders(ordersResult.orders);
      setAvailableVehicles(vehiclesResult.vehicles);
      setCities(citiesResult);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedCity, planningMode]);

  // Load cities on component mount
  useEffect(() => {
    const loadCities = async () => {
      try {
        const citiesResult = await tripPlanningService.getCities();
        setCities(citiesResult);
      } catch (err: any) {
        console.error('Error loading cities:', err);
      }
    };
    loadCities();
  }, []);

  // Load data when city or mode changes
  useEffect(() => {
    loadData();
  }, [loadData]);

  // Sensor setup for drag and drop
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  // Handle drag and drop assignment
  const handleTripAssignment = async (vehicleId: string, orderIds: string[]) => {
    setAssignmentLoading(vehicleId);
    
    try {
      const request: TripAssignmentRequest = {
        vehicle_id: vehicleId,
        orders: orderIds,
        mode: planningMode,
        planning_date: planningDate,
        city: selectedCity === 'All' ? '' : selectedCity
      };

      const result = await tripPlanningService.assignOrdersToTrip(request);

      if (result.isSuccess) {
        // Refresh data to show updated assignments
        await loadData();
        
        // Show success message could be added here
        console.log(`Successfully assigned ${result.data?.assignment_count} orders to trip`);
      } else {
        setError(result.message);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setAssignmentLoading(null);
    }
  };

  // Handle drag end event
  const handleDragEnd = (event: any) => {
    const { active, over } = event;

    if (!over) return;

    // Extract vehicle info from drop target
    const vehicleData = over.data?.current?.vehicle;
    if (!vehicleData) return;

    // Extract dragged item info
    const draggedData = active.data?.current;
    if (!draggedData) return;

    let orderIds: string[] = [];
    
    if (draggedData.type === 'order') {
      // Individual order
      orderIds = [draggedData.order.order_no.toString()];
    } else if (draggedData.type === 'brand_group') {
      // Brand group - use the group key
      orderIds = [draggedData.group.group_key];
    }
    
    if (orderIds.length > 0) {
      handleTripAssignment(vehicleData.vehicleid, orderIds);
    }
  };

  // Handle unassigning from trip
  const handleTripUnassignment = async (tripId: number) => {
    try {
      const result = await tripPlanningService.unassignOrdersFromTrip(tripId);
      
      if (result.isSuccess) {
        // Refresh data
        await loadData();
        console.log('Successfully unassigned orders from trip');
      } else {
        setError(result.message);
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleRefresh = () => {
    loadData();
  };

  const getTomorrowDate = () => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    return tomorrow.toLocaleDateString('en-US', { 
      weekday: 'long', 
      year: 'numeric', 
      month: 'long', 
      day: 'numeric' 
    });
  };

  const getOrdersCount = () => {
    if (planningMode === 'brand') {
      return (pendingOrders as BrandGroup[]).reduce((sum, group) => sum + group.order_count, 0);
    }
    return pendingOrders.length;
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight={400}>
        <CircularProgress />
        <Typography variant="body1" sx={{ ml: 2 }}>
          Loading trip planning data...
        </Typography>
      </Box>
    );
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={handleDragEnd}
    >
      <Box sx={{ padding: 3 }}>
        {/* Header Section */}
        <Paper sx={{ padding: 2, marginBottom: 3 }}>
          <Box display="flex" alignItems="center" justifyContent="space-between" mb={2}>
            <Box display="flex" alignItems="center">
              <CalendarToday sx={{ mr: 1, color: 'primary.main' }} />
              <Typography variant="h4" component="h1">
                Trip Planning
              </Typography>
            </Box>
            <Button
              variant="outlined"
              startIcon={<RefreshOutlined />}
              onClick={handleRefresh}
              disabled={loading}
            >
              Refresh
            </Button>
          </Box>

          <Typography variant="subtitle1" color="textSecondary" gutterBottom>
            Planning delivery trips for {getTomorrowDate()}
          </Typography>

          {/* Controls */}
          <Stack direction="row" spacing={3} alignItems="flex-start" sx={{ mt: 2, flexWrap: 'wrap', gap: 2 }}>
            <Box sx={{ minWidth: 200 }}>
              <FormControlLabel
                control={
                  <Switch
                    checked={planningMode === 'brand'}
                    onChange={(e) => setPlanningMode(e.target.checked ? 'brand' : 'invoice')}
                    color="primary"
                  />
                }
                label={
                  <Box>
                    <Typography variant="body2" fontWeight="bold">
                      {planningMode === 'brand' ? 'Brand Level' : 'Invoice Level'}
                    </Typography>
                    <Typography variant="caption" color="textSecondary">
                      {planningMode === 'brand' ? 
                        'Group orders by brand' : 
                        'Individual order assignment'
                      }
                    </Typography>
                  </Box>
                }
                sx={{ alignItems: 'flex-start' }}
              />
            </Box>

            <Box sx={{ minWidth: 150 }}>
              <FormControl fullWidth size="small">
                <InputLabel>City</InputLabel>
                <Select
                  value={selectedCity}
                  onChange={(e) => setSelectedCity(e.target.value)}
                  label="City"
                >
                  <MenuItem value="All">All Cities</MenuItem>
                  {cities.map((city) => (
                    <MenuItem key={city} value={city}>
                      {city}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Box>

            <Box display="flex" gap={1} alignItems="center" sx={{ flexGrow: 1 }}>
              <Chip
                label={`${getOrdersCount()} Orders`}
                color="primary"
                variant="outlined"
                size="small"
              />
              <Chip
                label={`${availableVehicles.length} Vehicles`}
                color="secondary"
                variant="outlined"
                size="small"
              />
              <Chip
                label={`${availableVehicles.filter(v => v.is_assigned).length} Assigned`}
                color="success"
                variant="outlined"
                size="small"
              />
            </Box>
          </Stack>
        </Paper>

        {/* Error Alert */}
        {error && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        {/* Main Content */}
        <Stack direction="row" spacing={3} sx={{ height: 'calc(100vh - 280px)' }}>
          {/* Orders Pane - Left Side */}
          <Paper sx={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
            <Box sx={{ p: 2, borderBottom: '1px solid #e0e0e0' }}>
              <Typography variant="h6" component="h2">
                📋 Pending Orders
              </Typography>
              <Typography variant="body2" color="textSecondary">
                Drag orders to vehicles to create trips
              </Typography>
            </Box>
            
            <OrdersPane
              orders={pendingOrders}
              planningMode={planningMode}
              loading={loading}
            />
          </Paper>

          {/* Vehicles Pane - Right Side */}
          <Paper sx={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
            <Box sx={{ p: 2, borderBottom: '1px solid #e0e0e0' }}>
              <Typography variant="h6" component="h2">
                🚛 Available Vehicles
              </Typography>
              <Typography variant="body2" color="textSecondary">
                Drop orders here to assign trips
              </Typography>
            </Box>
            
            <VehiclesPane
              vehicles={availableVehicles}
              onTripAssignment={handleTripAssignment}
              onTripUnassignment={handleTripUnassignment}
              assignmentLoading={assignmentLoading}
              loading={loading}
            />
          </Paper>
        </Stack>

        {/* Instructions */}
        <Paper sx={{ p: 2, mt: 3, backgroundColor: '#f5f5f5' }}>
          <Typography variant="body2" color="textSecondary">
            <strong>💡 How to use:</strong> 
            {planningMode === 'brand' ? (
              <span> Toggle to "Brand Level" to group all orders by brand. Drag a brand group to a vehicle to assign all orders of that brand to the trip.</span>
            ) : (
              <span> Toggle to "Invoice Level" to see individual orders. Drag specific orders to vehicles for custom trip assignment.</span>
            )}
            {' '}Vehicles will show their trip status and order count after assignment.
          </Typography>
        </Paper>
      </Box>
    </DndContext>
  );
};

export default TripPlanningPage;