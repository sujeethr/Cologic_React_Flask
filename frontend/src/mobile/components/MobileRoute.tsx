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
  Avatar,
  Button,
  Alert,
  CircularProgress,
  BottomNavigation,
  BottomNavigationAction,
  Paper
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  LocationOn as LocationIcon,
  Navigation as NavigationIcon,
  Route as RouteIconMUI,
  Flag as FlagIcon,
  Map as MapIcon,
  Home as HomeIcon,
  Inventory as InventoryIcon,
  Assignment as OrdersIcon
} from '@mui/icons-material';
import { useTripContext } from '../contexts/TripContext';

interface StoreLocation {
  store_id: number;
  store_name: string;
  address: string;
  latitude: number;
  longitude: number;
}

const MobileRoute: React.FC = () => {
  const navigate = useNavigate();
  const { orders, loading, tripInfo } = useTripContext();
  const [storeLocations, setStoreLocations] = useState<StoreLocation[]>([]);
  const [bottomNavValue, setBottomNavValue] = useState(2);

  useEffect(() => {
    if (orders && orders.length > 0) {
      const locations: StoreLocation[] = orders.map((order, index) => ({
        store_id: order.store_id || index,
        store_name: order.store_name || `Store ${index + 1}`,
        address: `${order.locality}, ${order.city}`,
        latitude: 0,
        longitude: 0,
      }));
      setStoreLocations(locations);
    }
  }, [orders]);

  const totalStops = orders.length;
  const completedStops = orders.filter(o => 
    o.order_status === 'Delivered' || o.order_status === 'Completed'
  ).length;

  const handleNavigate = () => {
    if (storeLocations.length === 0) return;
    
    const origin = 'current+location';
    const destination = encodeURIComponent(storeLocations[storeLocations.length - 1].address);
    const waypoints = storeLocations.slice(0, -1).map(loc => 
      encodeURIComponent(loc.address)
    ).join('|');
    
    const mapsUrl = `https://www.google.com/maps/dir/?api=1&origin=${origin}&destination=${destination}&waypoints=${waypoints}&travelmode=driving`;
    window.open(mapsUrl, '_blank');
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
            <Typography variant="h6">Route Navigation</Typography>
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
              icon={<InventoryIcon />}
            />
            <BottomNavigationAction
              label="Route"
              icon={<RouteIconMUI />}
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
            <Typography variant="h6">Route Navigation</Typography>
          </Toolbar>
        </AppBar>
        <Container sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Alert severity="info">
            <Typography variant="h6" gutterBottom>No Active Route</Typography>
            <Typography variant="body2">
              You do not have any orders assigned. Contact your dispatcher for route assignment.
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
              icon={<InventoryIcon />}
            />
            <BottomNavigationAction
              label="Route"
              icon={<RouteIconMUI />}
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
          <NavigationIcon sx={{ mr: 1 }} />
          <Typography variant="h6" sx={{ fontWeight: 600 }}>
            Route Navigation
          </Typography>
        </Toolbar>
      </AppBar>

      <Container sx={{ flex: 1, py: 2, px: 2, pb: 10 }}>
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent>
            <Stack direction="row" alignItems="center" spacing={2} mb={2}>
              <Avatar sx={{ backgroundColor: '#1976d2', width: 48, height: 48 }}>
                <RouteIconMUI />
              </Avatar>
              <Box sx={{ flex: 1 }}>
                <Typography variant="h6" sx={{ fontWeight: 600 }}>
                  {tripInfo?.trip_city || 'Route'}
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Trip #{tripInfo?.trip_id || '---'}
                </Typography>
              </Box>
              <Chip 
                label="Active" 
                color="success"
                sx={{ fontWeight: 500 }}
              />
            </Stack>

            <Box sx={{ 
              display: 'grid', 
              gridTemplateColumns: '1fr 1fr 1fr', 
              gap: 2,
              textAlign: 'center',
              mb: 2
            }}>
              <Box>
                <Typography variant="h4" sx={{ color: '#1976d2', fontWeight: 700 }}>
                  {totalStops}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Total Stops
                </Typography>
              </Box>
              <Box>
                <Typography variant="h4" sx={{ color: '#2e7d32', fontWeight: 700 }}>
                  {completedStops}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Completed
                </Typography>
              </Box>
              <Box>
                <Typography variant="h4" sx={{ color: '#f57c00', fontWeight: 700 }}>
                  {totalStops - completedStops}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Remaining
                </Typography>
              </Box>
            </Box>

            <Button
              variant="contained"
              fullWidth
              size="large"
              startIcon={<NavigationIcon />}
              onClick={handleNavigate}
              disabled={storeLocations.length === 0}
              sx={{ 
                borderRadius: 2,
                py: 1.5,
                fontWeight: 600,
                fontSize: '1rem'
              }}
            >
              Start Navigation
            </Button>
          </CardContent>
        </Card>

        <Card elevation={2} sx={{ borderRadius: 3 }}>
          <CardContent>
            <Typography variant="h6" sx={{ fontWeight: 600, mb: 2 }}>
              Delivery Locations ({storeLocations.length})
            </Typography>
            <Stack spacing={2}>
              {storeLocations.map((location, index) => {
                const order = orders[index];
                const isCompleted = order && (order.order_status === 'Delivered' || order.order_status === 'Completed');
                
                return (
                  <Card 
                    key={location.store_id} 
                    variant="outlined" 
                    sx={{ borderRadius: 2 }}
                  >
                    <CardContent sx={{ py: 1.5 }}>
                      <Stack direction="row" alignItems="center" spacing={2}>
                        <Avatar sx={{ 
                          backgroundColor: isCompleted ? '#2e7d32' : '#1976d2',
                          width: 40,
                          height: 40,
                          fontWeight: 600
                        }}>
                          {isCompleted ? <FlagIcon /> : index + 1}
                        </Avatar>
                        <Box sx={{ flex: 1 }}>
                          <Typography variant="subtitle1" sx={{ fontWeight: 600 }}>
                            {location.store_name}
                          </Typography>
                          <Typography variant="body2" color="text.secondary">
                            <LocationIcon sx={{ fontSize: 14, verticalAlign: 'middle', mr: 0.5 }} />
                            {location.address}
                          </Typography>
                        </Box>
                        <IconButton 
                          size="small"
                          onClick={() => {
                            const mapsUrl = `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(location.address)}`;
                            window.open(mapsUrl, '_blank');
                          }}
                        >
                          <MapIcon />
                        </IconButton>
                      </Stack>
                    </CardContent>
                  </Card>
                );
              })}
            </Stack>
          </CardContent>
        </Card>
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
            icon={<InventoryIcon />}
          />
          <BottomNavigationAction
            label="Route"
            icon={<RouteIconMUI />}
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

export default MobileRoute;
