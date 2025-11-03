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
  ListItem
} from '@mui/material';
import {
  useDraggable
} from '@dnd-kit/core';
import { 
  LocalShipping, 
  Store, 
  Inventory,
  BusinessCenter
} from '@mui/icons-material';
import { PendingOrder, BrandGroup } from '../../services/tripPlanningService';

interface DraggableOrderCardProps {
  order: PendingOrder;
}

const DraggableOrderCard: React.FC<DraggableOrderCardProps> = ({ order }) => {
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
    }
  });

  const style = transform ? {
    transform: `translate3d(${transform.x}px, ${transform.y}px, 0)`,
    opacity: isDragging ? 0.5 : 1,
  } : undefined;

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
          
          <Box display="flex" alignItems="center" gap={1}>
            <LocalShipping sx={{ fontSize: 14, color: 'text.secondary' }} />
            <Typography variant="body2" color="text.secondary">
              {order.city} {order.locality && `- ${order.locality}`}
            </Typography>
          </Box>
          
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
        </Stack>
      </CardContent>
    </Card>
  );
};

interface DraggableBrandGroupProps {
  group: BrandGroup;
}

const DraggableBrandGroup: React.FC<DraggableBrandGroupProps> = ({ group }) => {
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
    }
  });

  const style = transform ? {
    transform: `translate3d(${transform.x}px, ${transform.y}px, 0)`,
    opacity: isDragging ? 0.5 : 1,
  } : undefined;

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
          
          <Box sx={{ mt: 1 }}>
            <Typography variant="caption" color="text.secondary" fontWeight="bold">
              Stores:
            </Typography>
            <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 0.5 }}>
              {group.stores.slice(0, 3).join(', ')}
              {group.stores.length > 3 && ` +${group.stores.length - 3} more`}
            </Typography>
          </Box>
          
          <Box sx={{ mt: 1 }}>
            <Typography variant="caption" color="text.secondary" fontWeight="bold">
              Sample Orders:
            </Typography>
            <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 0.5 }}>
              {group.order_numbers.slice(0, 2).join(', ')}
              {group.order_numbers.length > 2 && ` +${group.order_numbers.length - 2} more`}
            </Typography>
          </Box>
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
}

const OrdersPane: React.FC<OrdersPaneProps> = ({ orders, planningMode, loading, selectedCity }) => {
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
        {orders.map((item, index) => (
          <ListItem key={index} sx={{ p: 0, mb: 1 }}>
            {planningMode === 'brand' ? (
              <DraggableBrandGroup group={item as BrandGroup} />
            ) : (
              <DraggableOrderCard order={item as PendingOrder} />
            )}
          </ListItem>
        ))}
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