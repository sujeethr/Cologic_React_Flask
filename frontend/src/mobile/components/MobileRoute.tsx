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
  ListItemIcon,
  ListItemText,
  LinearProgress,
  Avatar,
  Divider,
  Button,
  BottomNavigation,
  BottomNavigationAction,
  Paper,
  Badge,
  Stepper,
  Step,
  StepLabel,
  StepContent,
  Alert,
  AlertTitle
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  LocationOn as LocationIcon,
  PlayArrow as StartIcon,
  Pause as PauseIcon,
  CheckCircle as CompletedIcon,
  Schedule as ScheduleIcon,
  DirectionsCar as CarIcon,
  Navigation as NavigationIcon,
  Phone as PhoneIcon,
  Home as HomeIcon,
  Assignment as OrdersIcon,
  LocalShipping as TruckIcon,
  Route as RouteIcon,
  AccessTime as TimeIcon,
  Person as PersonIcon,
  Flag as FlagIcon,
  Refresh as RefreshIcon,
  Map as MapIcon
} from '@mui/icons-material';
import { useAuth } from '../contexts/AuthContext';

interface RouteStop {
  stop_id: number;
  order_id: string;
  customer_name: string;
  address: string;
  phone?: string;
  status: 'pending' | 'in-transit' | 'delivered' | 'failed';
  estimated_time?: string;
  actual_time?: string;
  delivery_notes?: string;
  priority: 'low' | 'medium' | 'high';
}

interface RouteInfo {
  route_id: number;
  route_name: string;
  driver_id: number;
  driver_name: string;
  status: 'not-started' | 'in-progress' | 'paused' | 'completed';
  start_time?: string;
  estimated_completion?: string;
  total_stops: number;
  completed_stops: number;
  current_stop?: number;
  stops: RouteStop[];
}

const MobileRoute: React.FC = () => {
  const { currentUser } = useAuth();
  const navigate = useNavigate();
  const [route, setRoute] = useState<RouteInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [bottomNavValue, setBottomNavValue] = useState(2); // Route tab

  // Mock data for demonstration
  useEffect(() => {
    const mockRoute: RouteInfo = {
      route_id: 1,
      route_name: 'Downtown Route A',
      driver_id: 1,
      driver_name: 'John Driver',
      status: 'in-progress',
      start_time: '08:30',
      estimated_completion: '14:30',
      total_stops: 8,
      completed_stops: 3,
      current_stop: 4,
      stops: [
        {
          stop_id: 1,
          order_id: 'ORD-2024-001',
          customer_name: 'ABC Electronics',
          address: '123 Main Street, Downtown',
          phone: '+47 123 45 678',
          status: 'delivered',
          estimated_time: '09:00',
          actual_time: '08:55',
          priority: 'high'
        },
        {
          stop_id: 2,
          order_id: 'ORD-2024-002',
          customer_name: 'City Office Supplies',
          address: '456 Oak Avenue, Business District',
          phone: '+47 234 56 789',
          status: 'delivered',
          estimated_time: '09:30',
          actual_time: '09:35',
          priority: 'medium'
        },
        {
          stop_id: 3,
          order_id: 'ORD-2024-003',
          customer_name: 'Tech Solutions AS',
          address: '789 Pine Boulevard, Tech Park',
          phone: '+47 345 67 890',
          status: 'delivered',
          estimated_time: '10:00',
          actual_time: '10:15',
          priority: 'low'
        },
        {
          stop_id: 4,
          order_id: 'ORD-2024-004',
          customer_name: 'Nordic Restaurants Group',
          address: '321 Cedar Street, Restaurant Row',
          phone: '+47 456 78 901',
          status: 'in-transit',
          estimated_time: '10:30',
          priority: 'high'
        },
        {
          stop_id: 5,
          order_id: 'ORD-2024-005',
          customer_name: 'Downtown Pharmacy',
          address: '654 Elm Drive, Medical Center',
          phone: '+47 567 89 012',
          status: 'pending',
          estimated_time: '11:00',
          priority: 'medium'
        },
        {
          stop_id: 6,
          order_id: 'ORD-2024-006',
          customer_name: 'Fashion Boutique',
          address: '987 Maple Lane, Shopping District',
          phone: '+47 678 90 123',
          status: 'pending',
          estimated_time: '11:30',
          priority: 'low'
        },
        {
          stop_id: 7,
          order_id: 'ORD-2024-007',
          customer_name: 'Corporate Headquarters',
          address: '147 Birch Avenue, Business Center',
          phone: '+47 789 01 234',
          status: 'pending',
          estimated_time: '12:00',
          priority: 'high'
        },
        {
          stop_id: 8,
          order_id: 'ORD-2024-008',
          customer_name: 'University Campus Store',
          address: '258 University Road, Campus',
          phone: '+47 890 12 345',
          status: 'pending',
          estimated_time: '12:30',
          priority: 'medium'
        }
      ]
    };

    setRoute(mockRoute);
  }, []);

  const getStatusColor = (status: string) => {
    const colors = {
      'not-started': 'default',
      'in-progress': 'warning',
      'in-transit': 'primary',
      delivered: 'success',
      failed: 'error',
      pending: 'default',
      paused: 'warning',
      completed: 'success'
    };
    return colors[status as keyof typeof colors] || 'default';
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'delivered': return <CompletedIcon sx={{ fontSize: 20, color: '#2e7d32' }} />;
      case 'in-transit': return <CarIcon sx={{ fontSize: 20, color: '#1976d2' }} />;
      case 'pending': return <ScheduleIcon sx={{ fontSize: 20, color: '#757575' }} />;
      case 'failed': return <LocationIcon sx={{ fontSize: 20, color: '#d32f2f' }} />;
      default: return <LocationIcon sx={{ fontSize: 20 }} />;
    }
  };

  const getPriorityColor = (priority: string) => {
    switch (priority) {
      case 'high': return '#d32f2f';
      case 'medium': return '#f57c00';
      case 'low': return '#388e3c';
      default: return '#757575';
    }
  };

  const handleBottomNavChange = (event: React.SyntheticEvent, newValue: number) => {
    setBottomNavValue(newValue);
    const paths = ['dashboard', 'beats', 'route', 'orders'];
    navigate(`/mobile/${paths[newValue]}`);
  };

  const refreshRoute = async () => {
    setLoading(true);
    // Simulate API refresh
    setTimeout(() => setLoading(false), 1000);
  };

  const progressPercentage = route ? (route.completed_stops / route.total_stops) * 100 : 0;

  if (!route) {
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
            <Typography variant="h6">Route Details</Typography>
          </Toolbar>
        </AppBar>
        <Container sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Alert severity="info">
            <AlertTitle>No Active Route</AlertTitle>
            You don't have an active route assigned. Contact your dispatcher for route assignment.
          </Alert>
        </Container>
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
      margin: '0 auto',
      position: 'relative'
    }}>
      {/* Header */}
      <AppBar 
        position="static" 
        elevation={1}
        sx={{ backgroundColor: '#1976d2' }}
      >
        <Toolbar sx={{ minHeight: '64px !important' }}>
          <IconButton 
            edge="start" 
            color="inherit" 
            onClick={() => navigate('/mobile/dashboard')}
            sx={{ 
              mr: 2,
              backgroundColor: 'rgba(255,255,255,0.1)',
              '&:hover': { backgroundColor: 'rgba(255,255,255,0.2)' }
            }}
          >
            <BackIcon />
          </IconButton>
          <Box sx={{ flexGrow: 1, display: 'flex', alignItems: 'center' }}>
            <NavigationIcon sx={{ mr: 1.5 }} />
            <Typography variant="h6" sx={{ fontWeight: 600 }}>
              Route Progress
            </Typography>
          </Box>
          <IconButton 
            color="inherit" 
            onClick={refreshRoute}
            disabled={loading}
            sx={{
              backgroundColor: 'rgba(255,255,255,0.1)',
              '&:hover': { backgroundColor: 'rgba(255,255,255,0.2)' }
            }}
          >
            <RefreshIcon sx={{ 
              animation: loading ? 'spin 1s linear infinite' : 'none',
              '@keyframes spin': {
                '0%': { transform: 'rotate(0deg)' },
                '100%': { transform: 'rotate(360deg)' }
              }
            }} />
          </IconButton>
        </Toolbar>
      </AppBar>

      {/* Main Content */}
      <Container 
        maxWidth="sm" 
        sx={{ 
          flex: 1,
          py: 2,
          px: 2,
          pb: 10 // Space for bottom navigation
        }}
      >
        {/* Route Overview */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent sx={{ p: 3 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="flex-start" mb={3}>
              <Box sx={{ flex: 1 }}>
                <Typography variant="h6" sx={{ fontWeight: 600, mb: 1 }}>
                  {route.route_name}
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                  Driver: {route.driver_name}
                </Typography>
              </Box>
              <Chip 
                label={route.status.replace('-', ' ')}
                color={getStatusColor(route.status) as any}
                sx={{ fontWeight: 500 }}
              />
            </Stack>

            <Box sx={{ mb: 3 }}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1 }}>
                <Typography variant="body2" color="text.secondary" sx={{ fontWeight: 500 }}>
                  Progress: {route.completed_stops} of {route.total_stops} stops
                </Typography>
                <Typography variant="body2" color="primary" sx={{ fontWeight: 600 }}>
                  {Math.round(progressPercentage)}%
                </Typography>
              </Box>
              <LinearProgress 
                variant="determinate" 
                value={progressPercentage}
                sx={{ 
                  height: 8, 
                  borderRadius: 4,
                  backgroundColor: '#e3f2fd',
                  '& .MuiLinearProgress-bar': {
                    borderRadius: 4,
                  }
                }}
              />
            </Box>

            <Box sx={{ 
              display: 'grid', 
              gridTemplateColumns: '1fr 1fr', 
              gap: 2,
              textAlign: 'center' 
            }}>
              <Box>
                <Typography variant="h3" sx={{ 
                  color: '#1976d2', 
                  fontWeight: 700,
                  fontSize: '1.5rem',
                  lineHeight: 1
                }}>
                  {route.start_time || '--:--'}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Started
                </Typography>
              </Box>
              <Box>
                <Typography variant="h3" sx={{ 
                  color: '#f57c00', 
                  fontWeight: 700,
                  fontSize: '1.5rem',
                  lineHeight: 1
                }}>
                  {route.estimated_completion || '--:--'}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Est. Finish
                </Typography>
              </Box>
            </Box>
          </CardContent>
        </Card>

        {/* Current Stop (if any) */}
        {route.status === 'in-progress' && route.current_stop && (
          <Card elevation={2} sx={{ mb: 3, borderRadius: 3, border: '2px solid #1976d2' }}>
            <CardContent sx={{ p: 3 }}>
              <Stack direction="row" alignItems="center" mb={2}>
                <Badge badgeContent="CURRENT" color="primary" sx={{ mr: 2 }}>
                  <Avatar sx={{ 
                    backgroundColor: '#1976d2', 
                    width: 48, 
                    height: 48 
                  }}>
                    <NavigationIcon />
                  </Avatar>
                </Badge>
                <Box sx={{ flex: 1 }}>
                  <Typography variant="h6" sx={{ fontWeight: 600, color: '#1976d2' }}>
                    Next Stop
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    Stop {route.current_stop} of {route.total_stops}
                  </Typography>
                </Box>
              </Stack>

              {route.stops[route.current_stop - 1] && (
                <Box>
                  <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>
                    {route.stops[route.current_stop - 1].customer_name}
                  </Typography>
                  <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                    {route.stops[route.current_stop - 1].address}
                  </Typography>
                  <Stack direction="row" spacing={1}>
                    <Button 
                      variant="contained" 
                      size="small"
                      startIcon={<MapIcon />}
                      sx={{ flex: 1, borderRadius: 2 }}
                    >
                      Navigate
                    </Button>
                    <Button 
                      variant="outlined" 
                      size="small"
                      startIcon={<PhoneIcon />}
                      sx={{ borderRadius: 2 }}
                    >
                      Call
                    </Button>
                  </Stack>
                </Box>
              )}
            </CardContent>
          </Card>
        )}

        {/* Route Steps */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom sx={{ fontWeight: 600, mb: 3 }}>
              All Stops ({route.stops.length})
            </Typography>

            <Stepper 
              orientation="vertical" 
              activeStep={route.completed_stops}
              sx={{
                '& .MuiStepConnector-line': {
                  minHeight: '20px'
                }
              }}
            >
              {route.stops.map((stop, index) => (
                <Step key={stop.stop_id} completed={stop.status === 'delivered'}>
                  <StepLabel 
                    icon={
                      <Box sx={{ 
                        position: 'relative',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center'
                      }}>
                        <Avatar sx={{ 
                          width: 32, 
                          height: 32, 
                          backgroundColor: 
                            stop.status === 'delivered' ? '#2e7d32' :
                            stop.status === 'in-transit' ? '#1976d2' :
                            '#757575',
                          fontSize: '0.875rem',
                          fontWeight: 600
                        }}>
                          {index + 1}
                        </Avatar>
                        <Box sx={{ 
                          position: 'absolute',
                          top: -4,
                          right: -4,
                          width: 12,
                          height: 12,
                          borderRadius: '50%',
                          backgroundColor: getPriorityColor(stop.priority),
                          border: '2px solid white'
                        }} />
                      </Box>
                    }
                    sx={{
                      '& .MuiStepLabel-label': {
                        fontWeight: 500,
                        '&.Mui-completed': {
                          color: 'text.secondary'
                        },
                        '&.Mui-active': {
                          color: '#1976d2',
                          fontWeight: 600
                        }
                      }
                    }}
                  >
                    <Box>
                      <Typography variant="body2" sx={{ fontWeight: 600 }}>
                        {stop.customer_name}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {stop.order_id}
                      </Typography>
                    </Box>
                  </StepLabel>
                  
                  <StepContent>
                    <Box sx={{ pb: 2 }}>
                      <List sx={{ py: 0 }}>
                        <ListItem sx={{ px: 0, py: 0.5 }}>
                          <ListItemIcon sx={{ minWidth: 32 }}>
                            <LocationIcon sx={{ fontSize: 18, color: 'text.secondary' }} />
                          </ListItemIcon>
                          <ListItemText 
                            primary={stop.address}
                            primaryTypographyProps={{ 
                              variant: 'body2',
                              color: 'text.secondary'
                            }}
                          />
                        </ListItem>
                        
                        <ListItem sx={{ px: 0, py: 0.5 }}>
                          <ListItemIcon sx={{ minWidth: 32 }}>
                            <TimeIcon sx={{ fontSize: 18, color: 'text.secondary' }} />
                          </ListItemIcon>
                          <ListItemText 
                            primary={`Est: ${stop.estimated_time || 'TBD'}`}
                            secondary={stop.actual_time ? `Actual: ${stop.actual_time}` : undefined}
                            primaryTypographyProps={{ 
                              variant: 'body2',
                              color: 'text.secondary'
                            }}
                            secondaryTypographyProps={{ 
                              variant: 'caption'
                            }}
                          />
                        </ListItem>

                        {stop.phone && (
                          <ListItem sx={{ px: 0, py: 0.5 }}>
                            <ListItemIcon sx={{ minWidth: 32 }}>
                              <PhoneIcon sx={{ fontSize: 18, color: 'text.secondary' }} />
                            </ListItemIcon>
                            <ListItemText 
                              primary={stop.phone}
                              primaryTypographyProps={{ 
                                variant: 'body2',
                                color: 'text.secondary'
                              }}
                            />
                          </ListItem>
                        )}
                      </List>

                      <Stack direction="row" alignItems="center" spacing={1} mt={1}>
                        <Chip 
                          label={stop.status.replace('-', ' ')}
                          color={getStatusColor(stop.status) as any}
                          size="small"
                          icon={getStatusIcon(stop.status)}
                          sx={{ fontWeight: 500 }}
                        />
                        <Chip 
                          label={`${stop.priority} priority`}
                          size="small"
                          sx={{ 
                            backgroundColor: getPriorityColor(stop.priority),
                            color: 'white',
                            fontWeight: 500,
                            '& .MuiChip-label': { fontSize: '0.7rem' }
                          }}
                        />
                      </Stack>
                    </Box>
                  </StepContent>
                </Step>
              ))}
            </Stepper>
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
          onChange={handleBottomNavChange}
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
                fontSize: '0.7rem'
              }
            }
          }}
        >
          <BottomNavigationAction
            label="Home"
            icon={<HomeIcon />}
          />
          <BottomNavigationAction
            label="My Beats"
            icon={<TruckIcon />}
          />
          <BottomNavigationAction
            label="Routes"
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

export default MobileRoute;