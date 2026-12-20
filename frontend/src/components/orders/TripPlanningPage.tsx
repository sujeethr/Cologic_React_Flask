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
  sortableKeyboardCoordinates,
} from '@dnd-kit/sortable';
import { RefreshOutlined, CalendarToday, AutoAwesome, Rule as RuleIcon, ArrowForward, Close as CloseIcon } from '@mui/icons-material';
import { IconButton } from '@mui/material';
import { planningService, Suggestion, SuggestResult } from '../../services/planningService';
import PlanningRulesDialog from './PlanningRulesDialog';
import { 
  tripPlanningService, 
  PendingOrder, 
  BrandGroup, 
  Vehicle,
  TripAssignmentRequest,
  PlanningWarehouse,
  ChargeTotal,
} from '../../services/tripPlanningService';
import apiService from '../../services/api';
import OrdersPane from './OrdersPane';
import VehiclesPane from './VehiclesPane';

const NEW_UI_DISMISSED_KEY = 'vehicleAssignment.newUiCalloutDismissed';

/** "New UI available" banner pointing to the redesigned Vehicle Assignment screen. */
const NewUiCallout: React.FC<{ onOpen: () => void }> = ({ onOpen }) => {
  const [hidden, setHidden] = useState(() => {
    try { return sessionStorage.getItem(NEW_UI_DISMISSED_KEY) === '1'; } catch { return false; }
  });
  if (hidden) return null;
  return (
    <Paper
      elevation={0}
      sx={{
        mb: 2, px: 2, py: 1.5, borderRadius: 2, display: 'flex', alignItems: 'center', gap: 2, flexWrap: 'wrap',
        color: 'common.white', background: 'linear-gradient(90deg, #2563eb 0%, #7c3aed 100%)',
      }}
    >
      <AutoAwesome />
      <Box sx={{ flex: 1, minWidth: 220 }}>
        <Typography variant="subtitle2" fontWeight={700}>New UI available</Typography>
        <Typography variant="body2" sx={{ opacity: 0.9 }}>
          Try the redesigned Vehicle Assignment: search and filters, select many orders and put them on a vehicle in one click,
          and a plan bar with live charge estimates.
        </Typography>
      </Box>
      <Button
        variant="contained"
        disableElevation
        endIcon={<ArrowForward />}
        onClick={onOpen}
        sx={{ bgcolor: 'common.white', color: 'primary.main', textTransform: 'none', fontWeight: 600, '&:hover': { bgcolor: 'grey.100' } }}
      >
        Try the new UI
      </Button>
      <IconButton
        size="small"
        aria-label="Hide for now"
        onClick={() => { try { sessionStorage.setItem(NEW_UI_DISMISSED_KEY, '1'); } catch {} setHidden(true); }}
        sx={{ color: 'common.white' }}
      >
        <CloseIcon fontSize="small" />
      </IconButton>
    </Paper>
  );
};

const TripPlanningPage: React.FC<{ onOpenNewUi?: () => void }> = ({ onOpenNewUi }) => {
  // State management
  const [planningMode, setPlanningMode] = useState<'brand' | 'invoice'>('brand');
  const [selectedWarehouse, setSelectedWarehouse] = useState<string>('');
  const [planningDate, setPlanningDate] = useState<string>('');
  const [pendingOrders, setPendingOrders] = useState<(PendingOrder | BrandGroup)[]>([]);
  const [availableVehicles, setAvailableVehicles] = useState<Vehicle[]>([]);
  const [warehouses, setWarehouses] = useState<PlanningWarehouse[]>([]);
  const warehouseLabel = warehouses.find((w) => String(w.warehouse_id) === selectedWarehouse)?.label || '';
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const [assignmentLoading, setAssignmentLoading] = useState<string | null>(null);
  
  // Staging system for trip assignments (before backend commit)
  const [stagedAssignments, setStagedAssignments] = useState<Map<string, string>>(new Map()); // orderKey -> vehicleId
  const [hasChanges, setHasChanges] = useState(false);
  const [commitLoading, setCommitLoading] = useState(false);

  // Planning assistant: suggested vehicle per order (rules first, then past trips), staged for review
  const [suggestions, setSuggestions] = useState<Map<string, Suggestion>>(new Map()); // orderKey -> suggestion
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [suggestSummary, setSuggestSummary] = useState<string | null>(null);
  const [pendingSuggest, setPendingSuggest] = useState<SuggestResult | null>(null);
  const [loadedMode, setLoadedMode] = useState<'brand' | 'invoice' | null>(null); // mode the loaded orders are in
  const [rulesOpen, setRulesOpen] = useState(false);

  // Trip charges of the staged (not yet committed) plan, per vehicle (per customer, by the truck's size)
  const [stagedCharges, setStagedCharges] = useState<Map<string, ChargeTotal>>(new Map());
  useEffect(() => {
    const byVehicle: Record<string, string[]> = {};
    stagedAssignments.forEach((vehicleId, key) => {
      let numbers: string[] = [];
      if (key.startsWith('group_')) {
        const g = (pendingOrders as BrandGroup[]).find(o => 'group_key' in o && `group_${o.group_key}` === key);
        numbers = g?.order_numbers || [];
      } else {
        const o = (pendingOrders as PendingOrder[]).find(p => `order_${p.order_no}` === key);
        if (o) numbers = [o.order_number];
      }
      byVehicle[vehicleId] = [...(byVehicle[vehicleId] || []), ...numbers];
    });
    if (Object.keys(byVehicle).length === 0) { setStagedCharges(new Map()); return; }
    let cancelled = false;
    const t = setTimeout(() => {
      apiService.post('/contracts/quote/plan', { date: planningDate || undefined, vehicles: byVehicle })
        .then((r: any) => {
          if (cancelled) return;
          const m = new Map<string, ChargeTotal>();
          Object.entries(r.data || {}).forEach(([v, c]: [string, any]) =>
            m.set(v, { amount: c.amount, customers: (c.customers || []).length, unpriced: c.unpriced, included: c.included, truck: c.truck }));
          setStagedCharges(m);
        })
        .catch(() => { if (!cancelled) setStagedCharges(new Map()); });
    }, 300);
    return () => { cancelled = true; clearTimeout(t); };
  }, [stagedAssignments, pendingOrders, planningDate]);

  // Initialize planning date to tomorrow
  useEffect(() => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    setPlanningDate(tomorrow.toISOString().split('T')[0]);
  }, []);

  // Load initial data
  const loadData = useCallback(async () => {
    // Only load data once a warehouse is selected
    if (!selectedWarehouse || selectedWarehouse === '') {
      setPendingOrders([]);
      setAvailableVehicles([]);
      setLoading(false);
      return;
    }
    
    setLoading(true);
    setError(null);

    try {
      // Load pending orders and vehicles of the selected warehouse in parallel
      const [ordersResult, vehiclesResult] = await Promise.all([
        tripPlanningService.getPendingOrders(selectedWarehouse, undefined, planningMode), // No date filter
        tripPlanningService.getAvailableVehicles(selectedWarehouse, undefined) // No date filter
      ]);

      // Ensure brand groups have proper array initialization
      const sanitizedOrders = ordersResult.orders.map((order: any) => {
        if ('order_numbers' in order) {
          // This is a brand group
          return {
            ...order,
            order_numbers: order.order_numbers || [],
            stores: order.stores || []
          };
        }
        return order;
      });

      setPendingOrders(sanitizedOrders);
      setAvailableVehicles(vehiclesResult.vehicles);
      setLoadedMode(planningMode);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedWarehouse, planningMode]);

  // Cologic warehouses trips are planned from (the city is derived from the warehouse)
  useEffect(() => {
    tripPlanningService.getWarehouses().then(setWarehouses).catch((err: any) => setError(`Failed to load warehouses: ${err.message}`));
  }, []);

  // Load data when warehouse or mode changes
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
        warehouse_id: selectedWarehouse
      };

      const result = await tripPlanningService.assignOrdersToTrip(request);

      if (result.isSuccess) {
        // Clear any previous errors
        setError(null);
        
        // Check for warehouse order warnings
        if (result.data?.warehouse_warnings && result.data.warehouse_warnings.length > 0) {
          setWarning(`Trip assigned successfully, but warehouse order issues: ${result.data.warehouse_warnings.join('; ')}`);
        } else {
          setWarning(null);
        }
        
        // Refresh data to show updated assignments
        await loadData();
        
        console.log(`Successfully assigned ${result.data?.assignment_count} orders to trip`);
      } else {
        setError(result.message);
        setWarning(null);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setAssignmentLoading(null);
    }
  };

  // Handle drag end event (now stages assignments instead of immediate commit)
  const handleDragEnd = (event: any) => {
    const { active, over } = event;

    if (!over) return;

    // Extract vehicle info from drop target
    const vehicleData = over.data?.current?.vehicle;
    if (!vehicleData) return;

    // Extract dragged item info
    const draggedData = active.data?.current;
    if (!draggedData) return;

    let orderKey: string = '';
    
    if (draggedData.type === 'order') {
      // Individual order
      orderKey = `order_${draggedData.order.order_no}`;
    } else if (draggedData.type === 'brand_group') {
      // Brand group - use the group key
      orderKey = `group_${draggedData.group.group_key}`;
    }
    
    if (orderKey) {
      // Stage the assignment (don't commit to backend yet)
      setStagedAssignments(prev => {
        const newAssignments = new Map(prev);
        newAssignments.set(orderKey, vehicleData.vehicleid);
        return newAssignments;
      });
      setHasChanges(true);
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

  // Handle removing staged assignment (unstage)
  const handleRemoveStaging = (orderKey: string) => {
    setStagedAssignments(prev => {
      const newAssignments = new Map(prev);
      newAssignments.delete(orderKey);
      return newAssignments;
    });
    setHasChanges(stagedAssignments.size > 1);
  };

  // Handle clearing all staged assignments
  const handleClearStaging = () => {
    setStagedAssignments(new Map());
    setHasChanges(false);
    setSuggestions(new Map());
    setSuggestSummary(null);
  };

  // Stage suggested vehicles for orders on screen; orders you staged yourself are left alone
  const applySuggestions = useCallback((result: SuggestResult) => {
    const onScreen = new Set(
      (pendingOrders as PendingOrder[]).filter((o) => o.order_no !== undefined).map((o) => `order_${o.order_no}`)
    );
    const vehicleIds = new Set(availableVehicles.map((v) => v.vehicleid));
    const map = new Map<string, Suggestion>();
    const next = new Map(stagedAssignments);
    result.orders.forEach((s) => {
      const key = `order_${s.order_no}`;
      if (!onScreen.has(key)) return;
      map.set(key, s);
      if (s.vehicle_id && vehicleIds.has(s.vehicle_id) && !next.has(key)) {
        next.set(key, s.vehicle_id);
      }
    });
    setStagedAssignments(next);
    setSuggestions(map);
    if (next.size > 0) setHasChanges(true);
    const { total, by_rule, by_history, needs_you } = result.summary;
    setSuggestSummary(
      total === 0
        ? 'No unassigned orders to suggest for at this warehouse.'
        : `Suggested vehicles for ${by_rule + by_history} of ${total} unassigned orders ` +
          `(${by_rule} by rules, ${by_history} from past trips)` +
          (needs_you ? `; ${needs_you} need${needs_you === 1 ? 's' : ''} you` : '') +
          '. Review the staged orders, change any you disagree with, then Commit.'
    );
  }, [pendingOrders, availableVehicles, stagedAssignments]);

  const handleSuggest = async () => {
    if (!selectedWarehouse) return;
    setSuggestLoading(true);
    setError(null);
    try {
      const result = await planningService.suggest(selectedWarehouse, planningDate);
      if (planningMode !== 'invoice') {
        // Suggestions are per order: switch to Invoice Level, then stage once those orders are loaded
        setPendingSuggest(result);
        setPlanningMode('invoice');
      } else {
        applySuggestions(result);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSuggestLoading(false);
    }
  };

  useEffect(() => {
    if (pendingSuggest && planningMode === 'invoice' && loadedMode === 'invoice' && !loading) {
      applySuggestions(pendingSuggest);
      setPendingSuggest(null);
    }
  }, [pendingSuggest, planningMode, loadedMode, loading, applySuggestions]);

  // A different warehouse or mode starts from a clean slate
  useEffect(() => {
    setSuggestions(new Map());
    setSuggestSummary(null);
  }, [selectedWarehouse]);

  // Handle committing all staged assignments to backend
  const handleCommitChanges = async () => {
    if (stagedAssignments.size === 0) return;

    setCommitLoading(true);
    const errors: string[] = [];
    const warnings: string[] = [];

    try {
      // Group assignments by vehicle for efficient processing
      const vehicleAssignments = new Map<string, string[]>();
      
      stagedAssignments.forEach((vehicleId, orderKey) => {
        if (!vehicleAssignments.has(vehicleId)) {
          vehicleAssignments.set(vehicleId, []);
        }
        
        // Extract the actual order identifier from the key
        const orderIdentifier = orderKey.replace(/^(order_|group_)/, '');
        vehicleAssignments.get(vehicleId)!.push(orderIdentifier);
      });

      // Process each vehicle's assignments one after another (not in parallel), so each
      // vehicle's trip and warehouse order get their own ids
      const assignVehicle = async ([vehicleId, orderIds]: [string, string[]]) => {
        try {
          const request: TripAssignmentRequest = {
            vehicle_id: vehicleId,
            orders: orderIds,
            mode: planningMode,
            planning_date: planningDate,
            warehouse_id: selectedWarehouse
          };

          const result = await tripPlanningService.assignOrdersToTrip(request);

          if (!result.isSuccess) {
            return { error: `Vehicle ${vehicleId}: ${result.message}`, warnings: [] };
          }
          
          // Collect warehouse warnings if any
          const vehicleWarnings = result.data?.warehouse_warnings || [];
          const formattedWarnings = vehicleWarnings.map((warning: string) => 
            `Vehicle ${vehicleId}: ${warning}`
          );
          
          return { error: null, warnings: formattedWarnings };
        } catch (err: any) {
          return { error: `Vehicle ${vehicleId}: ${err.message}`, warnings: [] };
        }
      };

      const results: Array<{ error: string | null; warnings: string[] }> = [];
      for (const entry of Array.from(vehicleAssignments.entries())) {
        results.push(await assignVehicle(entry));
      }
      const failedAssignments = results
        .filter(result => result.error !== null)
        .map(result => result.error!);
      const allWarnings = results.flatMap(result => result.warnings);
      
      errors.push(...failedAssignments);
      warnings.push(...allWarnings);

      if (errors.length > 0) {
        setError(`Some assignments failed: ${errors.join('; ')}`);
      } else {
        // Clear staging and refresh data
        setStagedAssignments(new Map());
        setHasChanges(false);
        setSuggestions(new Map());
        setSuggestSummary(null);
        await loadData();
      }

      // Set warnings regardless of errors
      if (warnings.length > 0) {
        setWarning(warnings.join('; '));
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setCommitLoading(false);
    }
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

  const getStagedVehiclesCount = () => {
    const stagedVehicles = new Set(Array.from(stagedAssignments.values()));
    return stagedVehicles.size;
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

  // Ask for a warehouse until one is picked
  const showWarehousePrompt = !selectedWarehouse || selectedWarehouse === '';

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={handleDragEnd}
    >
      <Box sx={{ padding: 3 }}>
        {onOpenNewUi && <NewUiCallout onOpen={onOpenNewUi} />}

        {/* Header Section */}
        <Paper sx={{ padding: 2, marginBottom: 3 }}>
          {/* Top Row: Title + Controls */}
          <Box display="flex" alignItems="center" justifyContent="space-between" mb={2} sx={{ flexWrap: 'wrap', gap: 2 }}>
            <Box display="flex" alignItems="center">
              <CalendarToday sx={{ mr: 1, color: 'primary.main' }} />
              <Typography variant="h4" component="h1">
                Trip Planning
              </Typography>
              <Typography variant="subtitle2" color="textSecondary" sx={{ ml: 2 }}>
                Planning for {getTomorrowDate()}
              </Typography>
            </Box>
            
            <Box display="flex" alignItems="center" gap={2} sx={{ flexWrap: 'wrap' }}>
              {/* Planning Mode Switch */}
              <FormControlLabel
                control={
                  <Switch
                    checked={planningMode === 'brand'}
                    onChange={(e) => setPlanningMode(e.target.checked ? 'brand' : 'invoice')}
                    color="primary"
                    size="small"
                  />
                }
                label={
                  <Typography variant="body2" fontWeight="bold">
                    {planningMode === 'brand' ? 'Brand Level' : 'Invoice Level'}
                  </Typography>
                }
              />

              {/* Warehouse selection (the city comes from the warehouse) */}
              <Box sx={{ minWidth: 220 }}>
                <FormControl fullWidth size="small">
                  <InputLabel>Warehouse</InputLabel>
                  <Select
                    value={selectedWarehouse}
                    onChange={(e) => setSelectedWarehouse(e.target.value)}
                    label="Warehouse"
                    displayEmpty
                  >
                    <MenuItem value="">Select warehouse</MenuItem>
                    {warehouses.map((w) => (
                      <MenuItem key={w.warehouse_id} value={String(w.warehouse_id)}>
                        {w.label}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              </Box>

              {/* Status Chips - Only show when a warehouse is selected */}
              {!showWarehousePrompt && (
                <Box display="flex" gap={1} alignItems="center">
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
                  {hasChanges && (
                    <Chip
                      label={`${getStagedVehiclesCount()} Staged`}
                      color="primary"
                      variant="filled"
                      size="small"
                    />
                  )}
                </Box>
              )}

              {/* Staging Controls - Only show when a warehouse is selected */}
              {!showWarehousePrompt && hasChanges && (
                <>
                  <Button
                    variant="outlined"
                    onClick={handleClearStaging}
                    disabled={commitLoading}
                    size="small"
                    color="secondary"
                  >
                    Clear All
                  </Button>
                  <Button
                    variant="contained"
                    onClick={handleCommitChanges}
                    disabled={commitLoading}
                    size="small"
                    color="primary"
                  >
                    {commitLoading ? 'Committing...' : `Commit ${stagedAssignments.size} Changes`}
                  </Button>
                </>
              )}

              {/* Planning assistant */}
              {!showWarehousePrompt && (
                <>
                  <Button
                    variant="contained"
                    color="secondary"
                    startIcon={suggestLoading ? <CircularProgress size={16} color="inherit" /> : <AutoAwesome />}
                    onClick={handleSuggest}
                    disabled={suggestLoading || commitLoading}
                    size="small"
                  >
                    {suggestLoading ? 'Suggesting…' : 'Suggest'}
                  </Button>
                  <Button variant="outlined" startIcon={<RuleIcon />} onClick={() => setRulesOpen(true)} size="small">
                    Rules
                  </Button>
                </>
              )}

              {/* Refresh Button */}
              <Button
                variant="outlined"
                startIcon={<RefreshOutlined />}
                onClick={handleRefresh}
                disabled={loading || commitLoading}
                size="small"
              >
                Refresh
              </Button>
            </Box>
          </Box>
        </Paper>

        {/* Error Alert */}
        {error && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
            {error}
          </Alert>
        )}

        {/* Warning Alert */}
        {warning && (
          <Alert severity="warning" sx={{ mb: 2 }} onClose={() => setWarning(null)}>
            {warning}
          </Alert>
        )}

        {/* Planning assistant summary */}
        {suggestSummary && (
          <Alert severity="info" icon={<AutoAwesome />} sx={{ mb: 2 }} onClose={() => setSuggestSummary(null)}>
            {suggestSummary}
          </Alert>
        )}

        <PlanningRulesDialog
          open={rulesOpen}
          onClose={() => setRulesOpen(false)}
          warehouseId={selectedWarehouse}
          warehouseLabel={warehouseLabel}
          vehicles={availableVehicles.map((v) => v.vehicleid)}
          labels={Object.fromEntries(availableVehicles.map((v) => [v.vehicleid, v.display_name || v.vehicleid]))}
        />

        {/* Main Content */}
        {showWarehousePrompt ? (
          <Paper sx={{ p: 6, textAlign: 'center', minHeight: 400, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
            <Typography variant="h5" color="textSecondary" gutterBottom>
              🏭 Select a Warehouse to Start Trip Planning
            </Typography>
            <Typography variant="body1" color="textSecondary" sx={{ mb: 3 }}>
              Trips are planned per Cologic warehouse: pick one above to see the orders shipping from it and the vehicles working from it.
            </Typography>
            <Typography variant="body2" color="textSecondary">
              Warehouses: {warehouses.length > 0 ? warehouses.map((w) => w.label).join(', ') : 'Loading...'}
            </Typography>
          </Paper>
        ) : (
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
                selectedCity={selectedWarehouse}
                stagedAssignments={stagedAssignments}
                onRemoveStaging={handleRemoveStaging}
                suggestions={suggestions}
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
                selectedCity={selectedWarehouse}
                stagedAssignments={stagedAssignments}
                stagedCharges={stagedCharges}
              />
            </Paper>
          </Stack>
        )}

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