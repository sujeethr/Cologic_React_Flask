import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Box,
  AppBar,
  Toolbar,
  Typography,
  IconButton,
  Card,
  CardContent,
  Container,
  Stack,
  Chip,
  Divider,
  Avatar,
  Alert,
  CircularProgress,
  BottomNavigation,
  BottomNavigationAction,
  Paper
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  Inventory as InventoryIconMUI,
  LocalShipping as TruckIcon,
  Home as HomeIcon,
  Route as RouteIcon,
  Assignment as OrdersIcon,
  Warning as WarningIcon
} from '@mui/icons-material';
import { useTripContext } from '../contexts/TripContext';
import { mobileApi } from '../services/mobileApi';

interface InventoryItem {
  product_id: number;
  product_name: string;
  brand_name: string;
  quantity: number;
  batch_code: string;
  mfg_date?: string;
  exp_date?: string;
}

interface GroupedInventory {
  [brandName: string]: InventoryItem[];
}

const MobileInventory: React.FC = () => {
  const navigate = useNavigate();
  const { tripId, warehouseOrders, loading: tripLoading } = useTripContext();
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [bottomNavValue, setBottomNavValue] = useState(1); // Inventory tab is index 1
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load warehouse order details to get inventory
  useEffect(() => {
    loadInventory();
  }, [warehouseOrders]);

  const loadInventory = async () => {
    if (warehouseOrders.length === 0) {
      return;
    }

    setLoading(true);
    setError(null);

    try {
      // Get details for the first warehouse order
      const whOrderId = warehouseOrders[0].wh_order_id;
      const response = await mobileApi.getWarehouseOrderDetails(whOrderId);
      
      if (response.warehouse_order_details && response.warehouse_order_details.products) {
        // Map products to inventory items
        const items: InventoryItem[] = response.warehouse_order_details.products.map((p: any) => ({
          product_id: p.product_id,
          product_name: p.product_name || `Product ${p.product_id}`,
          brand_name: p.brand_name || 'Unknown Brand',
          quantity: p.planned_qty || 0,
          batch_code: p.batch_code || '',
          mfg_date: p.mfg_date,
          exp_date: p.exp_date,
        }));
        setInventory(items);
      }
    } catch (err: any) {
      console.error('Error loading inventory:', err);
      setError(err.message || 'Failed to load inventory');
    } finally {
      setLoading(false);
    }
  };

  // Group inventory by brand
  const groupedInventory: GroupedInventory = inventory.reduce((acc, item) => {
    if (!acc[item.brand_name]) {
      acc[item.brand_name] = [];
    }
    acc[item.brand_name].push(item);
    return acc;
  }, {} as GroupedInventory);

  // Calculate total quantities
  const totalItems = inventory.length;
  const totalQuantity = inventory.reduce((sum, item) => sum + item.quantity, 0);

  return (
    <Box sx={{ 
      display: 'flex',
      flexDirection: 'column',
      minHeight: '100vh',
      backgroundColor: '#f5f5f5',
      maxWidth: '480px',
      margin: '0 auto'
    }}>
      {/* Header */}
      <AppBar position="static" elevation={1} sx={{ backgroundColor: '#1976d2' }}>
        <Toolbar>
          <IconButton
            edge="start"
            color="inherit"
            onClick={() => navigate('/mobile/dashboard')}
            sx={{ mr: 2 }}
          >
            <BackIcon />
          </IconButton>
          <InventoryIconMUI sx={{ mr: 1 }} />
          <Typography variant="h6" sx={{ fontWeight: 600, flex: 1 }}>
            Vehicle Inventory
          </Typography>
          <Chip 
            label={`Trip ${tripId}`}
            size="small"
            sx={{ 
              backgroundColor: 'rgba(255,255,255,0.2)',
              color: 'white',
              fontWeight: 600
            }}
          />
        </Toolbar>
      </AppBar>

      <Container sx={{ flex: 1, py: 2, px: 2, pb: 10 }}>
        {/* Summary Cards */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent>
            <Stack direction="row" spacing={2} justifyContent="space-around">
              <Box sx={{ textAlign: 'center' }}>
                <Typography variant="h4" sx={{ color: '#1976d2', fontWeight: 700 }}>
                  {totalItems}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Product Types
                </Typography>
              </Box>
              <Box sx={{ textAlign: 'center' }}>
                <Typography variant="h4" sx={{ color: '#2e7d32', fontWeight: 700 }}>
                  {totalQuantity}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Total Units
                </Typography>
              </Box>
            </Stack>
          </CardContent>
        </Card>

        {/* Loading State */}
        {(loading || tripLoading) && (
          <Box sx={{ textAlign: 'center', py: 4 }}>
            <CircularProgress />
            <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
              Loading inventory...
            </Typography>
          </Box>
        )}

        {/* Error State */}
        {error && (
          <Alert severity="error" sx={{ mb: 3 }}>
            {error}
          </Alert>
        )}

        {/* Empty State */}
        {!loading && !tripLoading && inventory.length === 0 && (
          <Alert 
            severity="info" 
            icon={<WarningIcon />}
            sx={{ 
              borderRadius: 2,
              backgroundColor: '#e3f2fd',
              '& .MuiAlert-message': { width: '100%' }
            }}
          >
            <Typography variant="body2" sx={{ fontWeight: 500 }}>
              No inventory loaded for this trip yet.
            </Typography>
            <Typography variant="caption" color="text.secondary">
              The vehicle may not have been loaded or the warehouse order is pending.
            </Typography>
          </Alert>
        )}

        {/* Inventory List - Grouped by Brand */}
        {!loading && !tripLoading && Object.keys(groupedInventory).length > 0 && (
          <Stack spacing={2}>
            {Object.entries(groupedInventory).map(([brandName, items]) => (
              <Card 
                key={brandName} 
                elevation={2}
                sx={{ borderRadius: 3 }}
              >
                <CardContent>
                  <Stack direction="row" alignItems="center" spacing={2} sx={{ mb: 2 }}>
                    <Avatar sx={{ backgroundColor: '#1976d2', width: 40, height: 40 }}>
                      <TruckIcon />
                    </Avatar>
                    <Box sx={{ flexGrow: 1 }}>
                      <Typography variant="subtitle1" fontWeight={600}>
                        {brandName}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {items.length} products • {items.reduce((sum, i) => sum + i.quantity, 0)} units
                      </Typography>
                    </Box>
                  </Stack>
                  <Divider sx={{ my: 2 }} />
                  <Stack spacing={2}>
                    {items.map((item, index) => (
                      <Box key={item.product_id}>
                        {index > 0 && <Divider sx={{ my: 2 }} />}
                        <Box>
                          <Typography variant="body1" fontWeight={500} sx={{ mb: 1 }}>
                            {item.product_name}
                          </Typography>
                          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" sx={{ mb: 0.5 }}>
                            <Chip 
                              label={`${item.quantity} units`}
                              size="small"
                              color="primary"
                              sx={{ 
                                height: 24,
                                fontSize: '0.75rem',
                                fontWeight: 600
                              }}
                            />
                            {item.batch_code && (
                              <Chip 
                                label={`Batch: ${item.batch_code}`}
                                size="small"
                                variant="outlined"
                                sx={{ 
                                  height: 24,
                                  fontSize: '0.7rem'
                                }}
                              />
                            )}
                          </Stack>
                          {(item.mfg_date || item.exp_date) && (
                            <Typography variant="caption" color="text.secondary">
                              {item.mfg_date && `Mfg: ${item.mfg_date}`}
                              {item.mfg_date && item.exp_date && ' • '}
                              {item.exp_date && `Exp: ${item.exp_date}`}
                            </Typography>
                          )}
                        </Box>
                      </Box>
                    ))}
                  </Stack>
                </CardContent>
              </Card>
            ))}
          </Stack>
        )}
      </Container>

      {/* Bottom Navigation */}
      <Paper 
        sx={{ 
          position: 'fixed', 
          bottom: 0, 
          left: '50%',
          transform: 'translateX(-50%)',
          width: '100%',
          maxWidth: '480px',
          zIndex: 1000,
          borderTop: '1px solid #e5e7eb'
        }} 
        elevation={8}
      >
        <BottomNavigation
          value={bottomNavValue}
          onChange={(event, newValue) => {
            setBottomNavValue(newValue);
            const paths = ['dashboard', 'inventory', 'route', 'orders'];
            navigate(`/mobile/${paths[newValue]}`);
          }}
          showLabels
          sx={{
            height: 70,
            '& .MuiBottomNavigationAction-root': {
              minWidth: 'auto',
              px: 1,
              '&.Mui-selected': {
                color: '#1976d2'
              }
            },
            '& .MuiBottomNavigationAction-label': {
              fontSize: '0.7rem',
              '&.Mui-selected': {
                fontSize: '0.75rem',
                fontWeight: 600
              }
            }
          }}
        >
          <BottomNavigationAction
            label="Home"
            icon={<HomeIcon />}
          />
          <BottomNavigationAction
            label="Inventory"
            icon={<InventoryIconMUI />}
          />
          <BottomNavigationAction
            label="Route"
            icon={<RouteIcon />}
          />
          <BottomNavigationAction
            label="Orders"
            icon={<OrdersIcon />}
          />
        </BottomNavigation>
      </Paper>
    </Box>
  );
};

export default MobileInventory;
