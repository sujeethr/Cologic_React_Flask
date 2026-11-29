import React from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Chip,
  Stack,
  CircularProgress,
  List,
  ListItem,
  Button,
  IconButton
} from '@mui/material';
import {
  useDraggable
} from '@dnd-kit/core';
import {
  LocalShipping, 
  Store, 
  Inventory,
  BusinessCenter,
  Clear as ClearIcon,
  CheckCircle as CheckCircleIcon,
  CalendarToday
} from '@mui/icons-material';
import { PendingOrder, BrandGroup } from '../../services/tripPlanningService';
import ChargeCell from './ChargeInfo';
import { Suggestion } from '../../services/planningService';

interface DraggableOrderCardProps {
  order: PendingOrder;
  isStaged: boolean;
  stagedVehicleId?: string;
  onRemoveStaging: (orderKey: string) => void;
  suggestion?: Suggestion;
}

/** Why the planning assistant suggested this vehicle (or why it couldn't). */
const SuggestionNote: React.FC<{ suggestion: Suggestion; stagedVehicleId?: string }> = ({ suggestion, stagedVehicleId }) => {
  const changed = stagedVehicleId && suggestion.vehicle_id && stagedVehicleId !== suggestion.vehicle_id;
  if (suggestion.source === 'none') {
    return (
      <Box sx={{ mt: 1, p: 1, borderRadius: 1, bgcolor: '#fff8e1', border: '1px solid #ffe082' }}>
        <Typography variant="caption" sx={{ color: '#8d6e00', display: 'block' }}>
          {suggestion.reason}
        </Typography>
        {suggestion.warnings.map((w, i) => (
          <Typography key={i} variant="caption" sx={{ color: '#8d6e00', display: 'block' }}>
            • {w}
          </Typography>
        ))}
      </Box>
    );
  }
  return (
    <Box sx={{ mt: 0.75 }}>
      <Box display="flex" alignItems="center" gap={0.75} flexWrap="wrap">
        <Chip
          size="small"
          label={
            suggestion.source === 'rule'
              ? 'Rule'
              : `History ${suggestion.confidence !== null ? Math.round(suggestion.confidence * 100) + '%' : ''}`
          }
          color={suggestion.source === 'rule' ? 'secondary' : (suggestion.confidence ?? 1) < 0.6 ? 'warning' : 'default'}
          variant="outlined"
          sx={{ height: 20, fontSize: '0.68rem' }}
        />
        <Typography variant="caption" color="text.secondary">
          {suggestion.reason}
        </Typography>
      </Box>
      {changed && (
        <Typography variant="caption" color="text.secondary" sx={{ display: 'block', fontStyle: 'italic' }}>
          You changed this from the suggested {suggestion.vehicle_id}.
        </Typography>
      )}
      {suggestion.warnings.map((w, i) => (
        <Typography key={i} variant="caption" sx={{ color: 'warning.dark', display: 'block' }}>
          • {w}
        </Typography>
      ))}
    </Box>
  );
};

const DraggableOrderCard: React.FC<DraggableOrderCardProps> = ({ order, isStaged, stagedVehicleId, onRemoveStaging, suggestion }) => {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    isDragging,
  } = useDraggable({
    id: `order-${order.order_no}`,
    data: {
      type: 'order',
      order
    },
    disabled: isStaged // Disable dragging if staged
  });

  const style = transform ? {
    transform: `translate3d(${transform.x}px, ${transform.y}px, 0)`,
    opacity: isDragging ? 0.5 : (isStaged ? 0.6 : 1),
  } : { opacity: isStaged ? 0.6 : 1 };

  return (
    <Card 
      ref={setNodeRef}
      style={style}
      sx={{ 
        mb: 1, 
        cursor: 'move',
        border: '1px solid #e0e0e0',
        '&:hover': {
          border: '1px solid #1976d2',
          boxShadow: 2
        }
      }}
      {...listeners}
      {...attributes}
    >
      <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
        <Box display="flex" justifyContent="space-between" alignItems="flex-start" mb={1}>
          <Typography variant="subtitle2" fontWeight="bold">
            {order.order_number}
          </Typography>
          <Chip 
            label={`${order.quantity} items`} 
            size="small" 
            color="primary" 
            variant="outlined"
          />
        </Box>
        
        <Stack spacing={0.5}>
          <Box display="flex" alignItems="center" gap={1}>
            <BusinessCenter sx={{ fontSize: 14, color: 'text.secondary' }} />
            <Typography variant="body2" color="text.secondary">
              {order.brand_name}
            </Typography>
          </Box>
          
          <Box display="flex" alignItems="center" gap={1}>
            <Store sx={{ fontSize: 14, color: 'text.secondary' }} />
            <Typography variant="body2" color="text.secondary">
              {order.store_name}
            </Typography>
          </Box>
          
          {order.invoice_date && (
            <Box display="flex" alignItems="center" gap={1}>
              <CalendarToday sx={{ fontSize: 14, color: 'text.secondary' }} />
              <Typography variant="body2" color="text.secondary">
                {new Date(order.invoice_date).toLocaleDateString('en-IN', { 
                  day: '2-digit', 
                  month: 'short', 
                  year: 'numeric' 
                })}
              </Typography>
            </Box>
          )}
          
          {order.invoice_amount && (
            <Box display="flex" justifyContent="space-between" alignItems="center" mt={1}>
              <Typography variant="body2" color="text.secondary">
                Invoice: {order.invoice_id}
              </Typography>
              <Typography variant="body2" fontWeight="bold">
                ₹{order.invoice_amount.toLocaleString()}
              </Typography>
            </Box>
          )}
          
          {order.charge && (
            <Box display="flex" justifyContent="space-between" alignItems="center" mt={0.5}>
              <Typography variant="body2" color="text.secondary">Delivery charge</Typography>
              <ChargeCell charge={order.charge} />
            </Box>
          )}

          {/* Staging indicator and controls */}
          {isStaged && (
            <Box display="flex" justifyContent="space-between" alignItems="center" mt={1} 
                 sx={{ backgroundColor: '#f0f8ff', p: 1, borderRadius: 1, border: '1px solid #e3f2fd' }}>
              <Box display="flex" alignItems="center" gap={1}>
                <CheckCircleIcon sx={{ fontSize: 16, color: 'success.main' }} />
                <Typography variant="caption" color="success.main" fontWeight="bold">
                  Assigned to {stagedVehicleId}
                </Typography>
              </Box>
              <IconButton
                size="small"
                onClick={() => onRemoveStaging(`order_${order.order_no}`)}
                sx={{ color: 'error.main' }}
              >
                <ClearIcon fontSize="small" />
              </IconButton>
            </Box>
          )}
          {suggestion && <SuggestionNote suggestion={suggestion} stagedVehicleId={stagedVehicleId} />}
        </Stack>
      </CardContent>
    </Card>
  );
};

interface DraggableBrandGroupProps {
  group: BrandGroup;
  isStaged: boolean;
  stagedVehicleId?: string;
  onRemoveStaging: (orderKey: string) => void;
}

const DraggableBrandGroup: React.FC<DraggableBrandGroupProps> = ({ group, isStaged, stagedVehicleId, onRemoveStaging }) => {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    isDragging,
  } = useDraggable({
    id: `brand-${group.group_key}`,
    data: {
      type: 'brand_group',
      group
    },
    disabled: isStaged // Disable dragging if staged
  });

  const style = transform ? {
    transform: `translate3d(${transform.x}px, ${transform.y}px, 0)`,
    opacity: isDragging ? 0.5 : (isStaged ? 0.6 : 1),
  } : { opacity: isStaged ? 0.6 : 1 };

  return (
    <Card 
      ref={setNodeRef}
      style={style}
      sx={{ 
        mb: 2, 
        cursor: 'move',
        border: '2px solid #e3f2fd',
        backgroundColor: '#f8f9fa',
        '&:hover': {
          border: '2px solid #1976d2',
          boxShadow: 3,
          backgroundColor: '#fff'
        }
      }}
      {...listeners}
      {...attributes}
    >
      <CardContent sx={{ p: 3, '&:last-child': { pb: 3 } }}>
        <Box display="flex" justifyContent="space-between" alignItems="flex-start" mb={2}>
          <Typography variant="h6" fontWeight="bold" color="primary">
            {group.brand_name}
          </Typography>
          <Chip 
            label={`${group.order_count} orders`} 
            color="primary"
            variant="filled"
          />
        </Box>
        
        <Stack spacing={1}>
          <Box display="flex" alignItems="center" justifyContent="space-between">
            <Box display="flex" alignItems="center" gap={1}>
              <LocalShipping sx={{ fontSize: 16, color: 'text.secondary' }} />
              <Typography variant="body2" fontWeight="medium">
                City: {group.city}
              </Typography>
            </Box>
            <Typography variant="body2" color="text.secondary">
              {group.store_count} stores
            </Typography>
          </Box>
          
          <Box display="flex" alignItems="center" gap={1}>
            <Inventory sx={{ fontSize: 16, color: 'text.secondary' }} />
            <Typography variant="body2">
              Total Quantity: {group.total_quantity} items
            </Typography>
          </Box>
          {group.charge && (
            <Typography variant="body2" sx={{ mt: 0.5 }}>
              Delivery charges: <b>~₹{group.charge.amount.toLocaleString('en-IN')}</b>
              {group.charge.unpriced > 0 && (
                <Typography component="span" variant="body2" color="warning.main">
                  {' '}· {group.charge.unpriced} drop{group.charge.unpriced > 1 ? 's' : ''} without a rate
                </Typography>
              )}
            </Typography>
          )}
          
          <Box sx={{ mt: 1 }}>
            <Typography variant="caption" color="text.secondary" fontWeight="bold">
              Stores:
            </Typography>
            <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 0.5 }}>
              {group.stores && group.stores.length > 0 
                ? `${group.stores.slice(0, 3).join(', ')}${group.stores.length > 3 ? ` +${group.stores.length - 3} more` : ''}`
                : 'No stores listed'
              }
            </Typography>
          </Box>
          
          <Box sx={{ mt: 1 }}>
            <Typography variant="caption" color="text.secondary" fontWeight="bold">
              Sample Orders:
            </Typography>
            <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 0.5 }}>
              {group.order_numbers && group.order_numbers.length > 0 
                ? `${group.order_numbers.slice(0, 2).join(', ')}${group.order_numbers.length > 2 ? ` +${group.order_numbers.length - 2} more` : ''}`
                : 'No orders listed'
              }
            </Typography>
          </Box>
          
          {/* Staging indicator and controls */}
          {isStaged && (
            <Box display="flex" justifyContent="space-between" alignItems="center" mt={2} 
                 sx={{ backgroundColor: '#f0f8ff', p: 1.5, borderRadius: 1, border: '2px solid #e3f2fd' }}>
              <Box display="flex" alignItems="center" gap={1}>
                <CheckCircleIcon sx={{ fontSize: 18, color: 'success.main' }} />
                <Typography variant="body2" color="success.main" fontWeight="bold">
                  Brand assigned to {stagedVehicleId}
                </Typography>
              </Box>
              <IconButton
                size="small"
                onClick={() => onRemoveStaging(`group_${group.group_key}`)}
                sx={{ color: 'error.main' }}
              >
                <ClearIcon fontSize="small" />
              </IconButton>
            </Box>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
};

interface OrdersPaneProps {
  orders: (PendingOrder | BrandGroup)[];
  planningMode: 'brand' | 'invoice';
  loading: boolean;
  selectedCity: string;
  stagedAssignments: Map<string, string>;
  onRemoveStaging: (orderKey: string) => void;
  suggestions?: Map<string, Suggestion>;
}

const OrdersPane: React.FC<OrdersPaneProps> = ({ orders, planningMode, loading, selectedCity, stagedAssignments, onRemoveStaging, suggestions }) => {
  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" flex={1}>
        <CircularProgress />
      </Box>
    );
  }

  if (orders.length === 0) {
    return (
      <Box display="flex" flexDirection="column" alignItems="center" justifyContent="center" flex={1} p={3}>
        <Typography variant="h6" color="text.secondary" gutterBottom>
          {selectedCity === 'All' ? 'Select a City to Start Trip Planning' : 'No Pending Orders'}
        </Typography>
        <Typography variant="body2" color="text.secondary" textAlign="center">
          {selectedCity === 'All' 
            ? 'Choose a city from the dropdown above to view pending orders and available vehicles.'
            : 'All orders for tomorrow have been assigned to trips, or there are no orders scheduled for delivery.'
          }
        </Typography>
      </Box>
    );
  }

  return (
    <Box sx={{ flex: 1, overflow: 'auto', p: 2 }}>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {planningMode === 'brand' 
          ? `${orders.length} brand groups available for assignment`
          : `${orders.length} individual orders pending assignment`
        }
      </Typography>
      
      <List sx={{ p: 0 }}>
        {orders.map((item, index) => {
          // Check if this item is staged
          const orderKey = planningMode === 'brand' 
            ? `group_${(item as BrandGroup).group_key}`
            : `order_${(item as PendingOrder).order_no}`;
          const isStaged = stagedAssignments.has(orderKey);
          const stagedVehicleId = stagedAssignments.get(orderKey);
          
          return (
            <ListItem key={index} sx={{ p: 0, mb: 1 }}>
              {planningMode === 'brand' ? (
                <DraggableBrandGroup 
                  group={item as BrandGroup} 
                  isStaged={isStaged}
                  stagedVehicleId={stagedVehicleId}
                  onRemoveStaging={onRemoveStaging}
                />
              ) : (
                <DraggableOrderCard
                  order={item as PendingOrder}
                  isStaged={isStaged}
                  stagedVehicleId={stagedVehicleId}
                  onRemoveStaging={onRemoveStaging}
                  suggestion={suggestions?.get(orderKey)}
                />
              )}
            </ListItem>
          );
        })}
      </List>
      
      <Box sx={{ mt: 2, p: 2, backgroundColor: '#f5f5f5', borderRadius: 1 }}>
        <Typography variant="body2" color="text.secondary">
          💡 <strong>Tip:</strong> {planningMode === 'brand' 
            ? 'Drag brand groups to assign all orders of that brand to a vehicle.'
            : 'Drag individual orders to specific vehicles for custom trip planning.'
          }
        </Typography>
      </Box>
    </Box>
  );
};

export default OrdersPane;