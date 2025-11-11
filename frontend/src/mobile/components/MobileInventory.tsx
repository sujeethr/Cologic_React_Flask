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
  List,
  ListItem,
  ListItemText,
  Divider,
  Avatar,
  LinearProgress,
  Accordion,
  AccordionSummary,
  AccordionDetails,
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
  ExpandMore as ExpandIcon,
  Home as HomeIcon,
  Route as RouteIcon,
  Assignment as OrdersIcon,
  CheckCircle as AvailableIcon,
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
      minHeight: '100vh',
      backgroundColor: '#f5f5f5'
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
          <Avatar sx={{ mr: 2, backgroundColor: 'rgba(255,255,255,0.2)' }}>
            <InventoryIconMUI />
          </Avatar>
          <Box sx={{ flexGrow: 1 }}>
            <Typography variant="h6" sx={{ fontWeight: 600 }}>
              Vehicle Inventory
            </Typography>
            <Typography variant="caption" sx={{ opacity: 0.9 }}>
              Trip {tripId} - Loaded Stock
            </Typography>
          </Box>
        </Toolbar>
      </AppBar>

      {/* Content */}
      <Container maxWidth="sm" sx={{ py: 3, pb: 10 }}>
        {/* Summary Cards */}
        <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 2, mb: 3 }}>
          <Card elevation={2}>
            <CardContent sx={{ textAlign: 'center' }}>
              <Typography variant="h3" color="primary" sx={{ fontWeight: 700 }}>
                {totalItems}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Product Types
              </Typography>
            </CardContent>
          </Card>

          <Card elevation={2}>
            <CardContent sx={{ textAlign: 'center' }}>
              <Typography variant="h3" color="success.main" sx={{ fontWeight: 700 }}>
                {totalQuantity}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Total Units
              </Typography>
            </CardContent>
          </Card>
        </Box>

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
          <Alert severity="info">
            No inventory loaded for this trip yet. The vehicle may not have been loaded or the warehouse order is pending.
          </Alert>
        )}

        {/* Inventory List - Grouped by Brand */}
        {!loading && !tripLoading && Object.keys(groupedInventory).length > 0 && (
          <Box>
            {Object.entries(groupedInventory).map(([brandName, items]) => (
              <Accordion key={brandName} defaultExpanded sx={{ mb: 2, borderRadius: 2 }}>
                <AccordionSummary expandIcon={<ExpandIcon />}>
                  <Stack direction="row" alignItems="center" spacing={2} sx={{ width: '100%' }}>
                    <TruckIcon color="primary" />
                    <Box sx={{ flexGrow: 1 }}>
                      <Typography variant="subtitle1" fontWeight={600}>
                        {brandName}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {items.length} products • {items.reduce((sum, i) => sum + i.quantity, 0)} units
                      </Typography>
                    </Box>
                  </Stack>
                </AccordionSummary>
                <AccordionDetails>
                  <List disablePadding>
                    {items.map((item, index) => (
                      <React.Fragment key={item.product_id}>
                        {index > 0 && <Divider />}
                        <ListItem sx={{ py: 2 }}>
                          <ListItemText
                            primary={
                              <Typography variant="body1" fontWeight={500}>
                                {item.product_name}
                              </Typography>
                            }
                            secondary={
                              <Stack spacing={0.5} sx={{ mt: 1 }}>
                                <Stack direction="row" spacing={1} alignItems="center">
                                  <Chip 
                                    label={`${item.quantity} units`}
                                    size="small"
                                    color="primary"
                                    variant="outlined"
                                  />
                                  {item.batch_code && (
                                    <Chip 
                                      label={`Batch: ${item.batch_code}`}
                                      size="small"
                                      variant="outlined"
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
                              </Stack>
                            }
                          />
                        </ListItem>
                      </React.Fragment>
                    ))}
                  </List>
                </AccordionDetails>
              </Accordion>
            ))}
          </Box>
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
          <BottomNavigationAction label="Home" icon={<HomeIcon />} />
          <BottomNavigationAction label="Inventory" icon={<InventoryIconMUI />} />
          <BottomNavigationAction label="Route" icon={<RouteIcon />} />
          <BottomNavigationAction label="Orders" icon={<OrdersIcon />} />
        </BottomNavigation>
      </Paper>
    </Box>
  );
};

export default MobileInventory;
