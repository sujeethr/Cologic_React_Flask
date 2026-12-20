import React, { useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  List,
  ListItem,
  CircularProgress,
  Tooltip,
  Chip,
  Button,
  Stack,
  TextField
} from '@mui/material';
import { useDroppable } from '@dnd-kit/core';
import { Vehicle, ChargeTotal } from '../../services/tripPlanningService';
import {
  LocalShipping as LocalShippingIcon,
  Assignment as AssignmentIcon,
  Clear as ClearIcon,
  CheckCircle as CheckCircleIcon
} from '@mui/icons-material';

interface DroppableVehicleCardProps {
  vehicle: Vehicle;
  onTripAssignment: (vehicleId: string, orderIds: string[]) => void;
  onTripUnassignment: (tripId: number) => void;
  isLoading: boolean;
  stagedAssignments: Map<string, string>;
  stagedCharge?: ChargeTotal | null;
}

const chargeLine = (c: ChargeTotal, estimate: boolean) => (
  <Typography variant="caption" display="block" sx={{ mt: 0.5 }}>
    Charges {estimate ? '≈ ' : ''}<b>₹{c.amount.toLocaleString('en-IN')}</b>
    {c.customers !== undefined ? ` · ${c.customers} customer${c.customers === 1 ? '' : 's'}` : ''}
    {c.included ? ` · ${c.included} dedicated` : ''}
    {c.unpriced > 0 && <span style={{ color: '#ed6c02' }}> · {c.unpriced} not priced</span>}
  </Typography>
);

const DroppableVehicleCard: React.FC<DroppableVehicleCardProps> = ({
  vehicle,
  onTripAssignment,
  onTripUnassignment,
  isLoading,
  stagedAssignments,
  stagedCharge,
}) => {
  // Calculate staged orders for this vehicle
  const stagedOrdersForVehicle = Array.from(stagedAssignments.entries())
    .filter(([orderKey, vehicleId]) => vehicleId === vehicle.vehicleid);
  const stagedOrdersCount = stagedOrdersForVehicle.length;
  const { setNodeRef, isOver } = useDroppable({
    id: `vehicle-${vehicle.vehicleid}`,
    data: {
      vehicle,
      accepts: ['order']
    }
  });

  const isAssigned = vehicle.is_assigned;

  const handleUnassign = () => {
    if (vehicle.trip_info?.trip_id && !isLoading) {
      onTripUnassignment(vehicle.trip_info.trip_id);
    }
  };

  const getCardColor = () => {
    if (isAssigned) return '#e8f5e8'; // Light green for assigned
    if (isOver) return '#e3f2fd'; // Light blue for hover
    return '#ffffff'; // White for available
  };

  const getBorderColor = () => {
    if (isAssigned) return '#4caf50'; // Green for assigned
    if (isOver) return '#1976d2'; // Blue for hover
    return '#e0e0e0'; // Gray for available
  };

  return (
    <Tooltip
      title={!isAssigned ? "Drop orders here to create a trip" : `Vehicle: ${vehicle.vehicleid}\nCapacity: ${vehicle.vehiclecapacity || 0}kg`}
      placement="top"
      arrow
    >
      <Card
        ref={setNodeRef}
        sx={{
          mb: 1,
          border: `2px solid ${getBorderColor()}`,
          backgroundColor: getCardColor(),
          transition: 'all 0.2s ease',
          position: 'relative',
          cursor: isAssigned ? 'default' : 'pointer',
          '&:hover': {
            boxShadow: 3
          }
        }}
      >
        {isLoading && (
          <Box
            sx={{
              position: 'absolute',
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              backgroundColor: 'rgba(255, 255, 255, 0.8)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              zIndex: 2
            }}
          >
            <CircularProgress size={24} />
          </Box>
        )}

        <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
          <Stack spacing={1}>
            <Box display="flex" justifyContent="space-between" alignItems="center">
              <Box display="flex" alignItems="center" gap={1}>
                <LocalShippingIcon sx={{ fontSize: 18, color: 'primary.main' }} />
                <Box>
                  <Typography variant="subtitle2" fontWeight="bold">
                    {vehicle.vehicle_name || vehicle.vehicleid}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    {[vehicle.regn_no || 'no truck', vehicle.size_name, vehicle.brand_name].filter(Boolean).join(' · ')}
                  </Typography>
                </Box>
              </Box>
              
              {isAssigned ? (
                <Chip
                  icon={<CheckCircleIcon />}
                  label={`Trip ${vehicle.trip_info?.trip_id}`}
                  color="success"
                  size="small"
                />
              ) : (
                <Chip
                  label="Available"
                  color="default"
                  variant="outlined"
                  size="small"
                />
              )}
            </Box>

            <Typography variant="body2" color="text.secondary">
              {vehicle.vehicletype} • {vehicle.vehiclecapacity || 0}kg
            </Typography>

            <Typography variant="body2" color="text.secondary">
              {vehicle.city}
            </Typography>

            {/* Existing committed trip */}
            {isAssigned && vehicle.trip_info && (
              <Box sx={{ mt: 1, p: 1, backgroundColor: 'rgba(76, 175, 80, 0.1)', borderRadius: 1 }}>
                <Box display="flex" alignItems="center" justifyContent="space-between">
                  <Box display="flex" alignItems="center" gap={1}>
                    <AssignmentIcon sx={{ fontSize: 16, color: 'success.main' }} />
                    <Typography variant="body2" fontWeight="bold" color="success.main">
                      {vehicle.trip_info.orders_count} orders
                    </Typography>
                  </Box>

                  <Button
                    size="small"
                    startIcon={<ClearIcon />}
                    onClick={handleUnassign}
                    color="error"
                    variant="outlined"
                    sx={{ minWidth: 'auto', px: 1 }}
                  >
                    Remove
                  </Button>
                </Box>
                {vehicle.trip_info.charge && chargeLine(vehicle.trip_info.charge, false)}
              </Box>
            )}

            {/* Staged assignments (not yet committed) */}
            {stagedOrdersCount > 0 && (
              <Box sx={{ mt: 1, p: 1, backgroundColor: 'rgba(33, 150, 243, 0.1)', borderRadius: 1, border: '1px dashed #2196f3' }}>
                <Box display="flex" alignItems="center" gap={1}>
                  <CheckCircleIcon sx={{ fontSize: 16, color: 'primary.main' }} />
                  <Typography variant="body2" fontWeight="bold" color="primary.main">
                    {stagedOrdersCount} staged order{stagedOrdersCount > 1 ? 's' : ''} (pending commit)
                  </Typography>
                </Box>
                {stagedCharge && chargeLine(stagedCharge, true)}
              </Box>
            )}
          </Stack>
        </CardContent>
      </Card>
    </Tooltip>
  );
};

interface VehiclesPaneProps {
  vehicles: Vehicle[];
  onTripAssignment: (vehicleId: string, orderIds: string[]) => void;
  onTripUnassignment: (tripId: number) => void;
  assignmentLoading: string | null;
  loading: boolean;
  selectedCity: string;
  stagedAssignments: Map<string, string>;
  stagedCharges?: Map<string, ChargeTotal>;
}

const VehiclesPane: React.FC<VehiclesPaneProps> = ({
  vehicles,
  onTripAssignment,
  onTripUnassignment,
  assignmentLoading,
  loading,
  selectedCity,
  stagedAssignments,
  stagedCharges,
}) => {
  const [search, setSearch] = useState('');
  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" flex={1}>
        <CircularProgress />
      </Box>
    );
  }

  if (vehicles.length === 0) {
    return (
      <Box display="flex" flexDirection="column" alignItems="center" justifyContent="center" flex={1} p={3}>
        <Typography variant="h6" color="text.secondary" gutterBottom>
          {selectedCity === 'All' ? 'Select a City to Start Trip Planning' : 'No Vehicles Available'}
        </Typography>
        <Typography variant="body2" color="text.secondary" textAlign="center">
          {selectedCity === 'All' 
            ? 'Choose a city from the dropdown above to view pending orders and available vehicles.'
            : 'No vehicles found for the selected city.'
          }
        </Typography>
      </Box>
    );
  }

  // Sort vehicles: assigned trips first, then available vehicles
  const q = search.trim().toLowerCase();
  const qNoSpace = q.replace(/[\s.-]/g, '');
  const shown = !q ? vehicles : vehicles.filter((v) =>
    [v.vehicleid, v.vehicle_name, v.brand_name, v.vendor_name, v.size_name].some((x) => x && String(x).toLowerCase().includes(q))
    || (v.regn_no && v.regn_no.toLowerCase().includes(qNoSpace)));
  const sortedVehicles = [...shown].sort((a, b) => {
    if (a.is_assigned && !b.is_assigned) return -1;
    if (!a.is_assigned && b.is_assigned) return 1;
    return 0;
  });

  const assignedCount = vehicles.filter(v => v.is_assigned).length;
  const availableCount = vehicles.length - assignedCount;

  return (
    <Box sx={{ flex: 1, overflow: 'auto', p: 2 }}>
      <Box sx={{ mb: 2 }}>
        <Typography variant="body2" color="text.secondary">
          {assignedCount} vehicles with trips • {availableCount} available
        </Typography>
        <TextField size="small" fullWidth sx={{ mt: 1 }} value={search} onChange={(e) => setSearch(e.target.value)}
          placeholder="Find a vehicle: name, registration or last digits" />
      </Box>

      <List sx={{ p: 0 }}>
        {sortedVehicles.map((vehicle) => (
          <ListItem key={vehicle.vehicleid} sx={{ p: 0 }}>
            <DroppableVehicleCard
              vehicle={vehicle}
              onTripAssignment={onTripAssignment}
              onTripUnassignment={onTripUnassignment}
              isLoading={assignmentLoading === vehicle.vehicleid}
              stagedAssignments={stagedAssignments}
              stagedCharge={stagedCharges?.get(vehicle.vehicleid)}
            />
          </ListItem>
        ))}
      </List>

      <Box sx={{ mt: 2, p: 2, backgroundColor: '#f5f5f5', borderRadius: 1 }}>
        <Typography variant="body2" color="text.secondary">
          🎯 <strong>Drop Zone:</strong> Drag orders from the left panel to any available vehicle to create trips. Hover for vehicle details.
        </Typography>
      </Box>
    </Box>
  );
};

export default VehiclesPane;