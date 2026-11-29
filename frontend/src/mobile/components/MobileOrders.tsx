import React, { useState } from 'react';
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
  Avatar,
  Alert,
  CircularProgress,
  Button,
  BottomNavigation,
  BottomNavigationAction,
  Paper
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  Assignment as OrdersIcon,
  LocationOn as LocationIcon,
  Store as StoreIcon,
  CheckCircle as DeliveredIcon,
  Schedule as PendingIcon,
  LocalShipping as InTransitIcon,
  Cancel as FailedIcon,
  Map as MapIcon,
  Info as InfoIcon,
  Home as HomeIcon,
  Inventory as InventoryIcon,
  Route as RouteIcon
} from '@mui/icons-material';
import { useTripContext } from '../contexts/TripContext';
import OrderDetailsModal from './OrderDetailsModal';

const MobileOrders: React.FC = () => {
  const navigate = useNavigate();
  const { orders, loading, refreshOrders } = useTripContext();
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [bottomNavValue, setBottomNavValue] = useState(3); // Orders tab is index 3

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'Delivered':
      case 'Completed':
        return '#2e7d32';
      case 'In Transit':
      case 'Processing':
        return '#1976d2';
      case 'Pending':
      case 'Accepted':
      case 'Confirmed':
        return '#f57c00';
      case 'Failed':
      case 'Cancelled':
        return '#d32f2f';
      default:
        return '#757575';
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'Delivered':
      case 'Completed':
        return <DeliveredIcon />;
      case 'In Transit':
      case 'Processing':
        return <InTransitIcon />;
      case 'Pending':
      case 'Accepted':
      case 'Confirmed':
        return <PendingIcon />;
      case 'Failed':
      case 'Cancelled':
        return <FailedIcon />;
      default:
        return <OrdersIcon />;
    }
  };

  const getStatusLabel = (status: string) => {
    return status || 'Unknown';
  };

  const handleViewDetails = (orderId: number) => {
    setSelectedOrderId(orderId);
    setModalOpen(true);
  };

  const handleCloseModal = () => {
    setModalOpen(false);
    setSelectedOrderId(null);
  };

  const handleDeliveryConfirmed = async (orderId: number) => {
    // Refresh orders to get updated status
    await refreshOrders();
  };

  const handleNavigateToStore = (address: string) => {
    const mapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(address)}`;
    window.open(mapsUrl, '_blank');
  };

  const handleBottomNavChange = (event: React.SyntheticEvent, newValue: number) => {
    setBottomNavValue(newValue);
    const paths = ['dashboard', 'inventory', 'route', 'orders'];
    navigate(`/mobile/${paths[newValue]}`);
  };

  if (loading) {
    return (
      <Box sx={{ 
        display: 'flex', 
        flexDirection: 'column', 
        minHeight: '100vh',
        backgroundColor: '#f5f5f5',
        maxWidth: '480px',
        margin: '0 auto'
      }}>
        <AppBar position="static" elevation={1}>
          <Toolbar>
            <IconButton edge="start" color="inherit" onClick={() => navigate('/mobile/dashboard')}>
              <BackIcon />
            </IconButton>
            <Typography variant="h6">Orders</Typography>
          </Toolbar>
        </AppBar>
        <Container sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <CircularProgress />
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
            onChange={handleBottomNavChange}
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
              icon={<InventoryIcon />}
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
  }

  if (!orders || orders.length === 0) {
    return (
      <Box sx={{ 
        display: 'flex', 
        flexDirection: 'column', 
        minHeight: '100vh',
        backgroundColor: '#f5f5f5',
        maxWidth: '480px',
        margin: '0 auto'
      }}>
        <AppBar position="static" elevation={1}>
          <Toolbar>
            <IconButton edge="start" color="inherit" onClick={() => navigate('/mobile/dashboard')}>
              <BackIcon />
            </IconButton>
            <Typography variant="h6">Orders</Typography>
          </Toolbar>
        </AppBar>
        <Container sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Alert severity="info">
            <Typography variant="h6" gutterBottom>No Orders</Typography>
            <Typography variant="body2">
              You dont have any orders assigned for this trip.
            </Typography>
          </Alert>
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
            onChange={handleBottomNavChange}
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
              icon={<InventoryIcon />}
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
  }

  const deliveredCount = orders.filter(o => o.order_status === 'Delivered' || o.order_status === 'Completed').length;
  const pendingCount = orders.filter(o => o.order_status === 'Pending' || o.order_status === 'Accepted' || o.order_status === 'Confirmed').length;

  return (
    <Box sx={{ 
      display: 'flex', 
      flexDirection: 'column', 
      minHeight: '100vh',
      backgroundColor: '#f5f5f5',
      maxWidth: '480px',
      margin: '0 auto'
    }}>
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
          <OrdersIcon sx={{ mr: 1 }} />
          <Typography variant="h6" sx={{ fontWeight: 600, flex: 1 }}>
            Delivery Orders
          </Typography>
          <Chip 
            label={`${deliveredCount}/${orders.length}`}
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
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent>
            <Stack direction="row" spacing={2} justifyContent="space-around">
              <Box sx={{ textAlign: 'center' }}>
                <Typography variant="h4" sx={{ color: '#f57c00', fontWeight: 700 }}>
                  {pendingCount}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Pending
                </Typography>
              </Box>
              <Box sx={{ textAlign: 'center' }}>
                <Typography variant="h4" sx={{ color: '#1976d2', fontWeight: 700 }}>
                  {orders.length - deliveredCount - pendingCount}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  In Progress
                </Typography>
              </Box>
              <Box sx={{ textAlign: 'center' }}>
                <Typography variant="h4" sx={{ color: '#2e7d32', fontWeight: 700 }}>
                  {deliveredCount}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Delivered
                </Typography>
              </Box>
            </Stack>
          </CardContent>
        </Card>

        <Stack spacing={2}>
          {orders.map((order, index) => (
            <Card 
              key={order.order_no || index}
              elevation={2} 
              sx={{ 
                borderRadius: 3,
                border: selectedOrderId === order.order_no ? '2px solid #1976d2' : 'none'
              }}
            >
              <CardContent>
                <Stack direction="row" alignItems="flex-start" spacing={2} mb={2}>
                  <Avatar sx={{ 
                    backgroundColor: getStatusColor(order.order_status),
                    width: 48,
                    height: 48
                  }}>
                    {getStatusIcon(order.order_status)}
                  </Avatar>
                  <Box sx={{ flex: 1 }}>
                    <Stack direction="row" alignItems="center" justifyContent="space-between" mb={0.5}>
                      <Typography variant="h6" sx={{ fontWeight: 600 }}>
                        {order.store_name || 'Store'}
                      </Typography>
                      <Chip 
                        label={getStatusLabel(order.order_status)}
                        size="small"
                        sx={{ 
                          backgroundColor: getStatusColor(order.order_status),
                          color: 'white',
                          fontWeight: 500,
                          fontSize: '0.7rem'
                        }}
                      />
                    </Stack>
                    <Typography variant="body2" color="text.secondary" gutterBottom>
                      Order #{order.order_number || order.order_no || '---'}
                    </Typography>
                    <Stack direction="row" alignItems="flex-start" spacing={0.5}>
                      <LocationIcon sx={{ fontSize: 16, color: 'text.secondary', mt: 0.2 }} />
                      <Typography variant="body2" color="text.secondary">
                        {order.locality}, {order.city}
                      </Typography>
                    </Stack>
                  </Box>
                </Stack>

                <Stack direction="row" spacing={1}>
                  <Button
                    variant="contained"
                    size="small"
                    startIcon={<InfoIcon />}
                    onClick={() => handleViewDetails(order.order_no)}
                    sx={{ 
                      flex: 1,
                      borderRadius: 2,
                      textTransform: 'none',
                      fontWeight: 600
                    }}
                  >
                    View Details
                  </Button>
                  <Button
                    variant="outlined"
                    size="small"
                    startIcon={<MapIcon />}
                    onClick={() => handleNavigateToStore(`${order.locality}, ${order.city}`)}
                    sx={{ 
                      borderRadius: 2,
                      textTransform: 'none'
                    }}
                  >
                    Navigate
                  </Button>
                </Stack>
              </CardContent>
            </Card>
          ))}
        </Stack>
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
          onChange={handleBottomNavChange}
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
            icon={<InventoryIcon />}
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

      {/* Order Details Modal */}
      <OrderDetailsModal
        open={modalOpen}
        orderId={selectedOrderId}
        onClose={handleCloseModal}
        onDeliveryConfirmed={handleDeliveryConfirmed}
      />
    </Box>
  );
};

export default MobileOrders;
