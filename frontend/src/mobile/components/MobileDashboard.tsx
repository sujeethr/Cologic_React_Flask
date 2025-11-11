import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { 
  Box, 
  AppBar, 
  Toolbar, 
  Typography, 
  IconButton, 
  Card, 
  CardContent,
  Avatar,
  Button,
  LinearProgress,
  Container,
  BottomNavigation,
  BottomNavigationAction,
  Paper,
  Stack,
  CircularProgress
} from '@mui/material';
import { 
  Logout as LogoutIcon, 
  LocalShipping as TruckIcon,
  LocationOn as LocationIcon,
  Assignment as OrdersIcon,
  TrendingUp,
  AccessTime as ClockIcon,
  Home as HomeIcon,
  Route as RouteIcon,
  CheckCircle,
  Phone as PhoneIcon
} from '@mui/icons-material';
import { useAuth } from '../contexts/AuthContext';
import { useTripContext } from '../contexts/TripContext';

const MobileDashboard: React.FC = () => {
  const { currentUser, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  
  // Use real trip data from context
  const { stats, loading, error, tripInfo } = useTripContext();

  // Determine current view from URL
  const getCurrentTab = () => {
    const path = location.pathname.split('/').pop();
    switch (path) {
      case 'inventory': return 1;
      case 'route': return 2;
      case 'orders': return 3;
      default: return 0;
    }
  };

  const [bottomNavValue, setBottomNavValue] = useState(getCurrentTab());

  const handleLogout = async () => {
    try {
      await logout();
    } catch (error) {
      console.error('Logout failed:', error);
    }
  };

  const handleBottomNavChange = (event: React.SyntheticEvent, newValue: number) => {
    setBottomNavValue(newValue);
    const paths = ['dashboard', 'inventory', 'route', 'orders'];
    navigate(`/mobile/${paths[newValue]}`);
  };

  const getStatusLabel = (status: string) => {
    const labels = {
      planning: 'Planning',
      loading: 'Loading',
      on_route: 'On Route',
      delivering: 'Delivering',
      completed: 'Completed'
    };
    return labels[status as keyof typeof labels] || 'Unknown';
  };

  // Show loading state
  if (loading) {
    return (
      <Box sx={{ 
        display: 'flex', 
        justifyContent: 'center', 
        alignItems: 'center', 
        minHeight: '100vh',
        backgroundColor: '#f5f5f5'
      }}>
        <Stack alignItems="center" spacing={2}>
          <CircularProgress size={60} />
          <Typography variant="body1" color="text.secondary">
            Loading trip data...
          </Typography>
        </Stack>
      </Box>
    );
  }

  // Show error state
  if (error) {
    return (
      <Box sx={{ 
        display: 'flex', 
        justifyContent: 'center', 
        alignItems: 'center', 
        minHeight: '100vh',
        backgroundColor: '#f5f5f5',
        p: 3
      }}>
        <Card sx={{ maxWidth: 400 }}>
          <CardContent>
            <Typography variant="h6" color="error" gutterBottom>
              Error Loading Trip
            </Typography>
            <Typography variant="body2" color="text.secondary">
              {error}
            </Typography>
            <Button 
              variant="contained" 
              onClick={() => window.location.reload()}
              sx={{ mt: 2 }}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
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
        sx={{ 
          backgroundColor: '#1976d2',
          borderRadius: 0
        }}
      >
        <Toolbar sx={{ minHeight: '64px !important' }}>
          <Avatar sx={{ 
            mr: 2, 
            backgroundColor: 'rgba(255,255,255,0.2)', 
            color: 'white',
            width: 40,
            height: 40
          }}>
            <TruckIcon />
          </Avatar>
          <Box sx={{ flexGrow: 1 }}>
            <Typography variant="h6" sx={{ 
              fontWeight: 600,
              fontSize: '1.1rem'
            }}>
              Cologic Driver
            </Typography>
            <Typography variant="caption" sx={{ 
              opacity: 0.9,
              fontSize: '0.75rem'
            }}>
              Welcome, {currentUser?.name || 'Driver'}
            </Typography>
          </Box>
          <IconButton 
            color="inherit" 
            onClick={handleLogout}
            sx={{ 
              backgroundColor: 'rgba(255,255,255,0.1)',
              '&:hover': { backgroundColor: 'rgba(255,255,255,0.2)' }
            }}
          >
            <LogoutIcon />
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
        {/* Stats Cards Grid */}
        <Box sx={{ 
          display: 'grid', 
          gridTemplateColumns: '1fr 1fr', 
          gap: 2, 
          mb: 3 
        }}>
          <Card elevation={2} sx={{ borderRadius: 3 }}>
            <CardContent sx={{ p: 2.5 }}>
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.7rem' }}>
                    Today's Orders
                  </Typography>
                  <Typography variant="h4" sx={{ 
                    color: '#10B981', 
                    fontWeight: 700,
                    fontSize: '1.75rem',
                    lineHeight: 1.2
                  }}>
                    {stats.todayOrders}
                  </Typography>
                </Box>
                <TrendingUp sx={{ fontSize: 28, color: '#10B981', opacity: 0.8 }} />
              </Stack>
            </CardContent>
          </Card>

          <Card elevation={2} sx={{ borderRadius: 3 }}>
            <CardContent sx={{ p: 2.5 }}>
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.7rem' }}>
                    Target
                  </Typography>
                  <Typography variant="h4" sx={{ 
                    color: '#1976d2', 
                    fontWeight: 700,
                    fontSize: '1.75rem',
                    lineHeight: 1.2
                  }}>
                    {stats.targetOrders}
                  </Typography>
                </Box>
                <OrdersIcon sx={{ fontSize: 28, color: '#1976d2', opacity: 0.8 }} />
              </Stack>
            </CardContent>
          </Card>

          <Card elevation={2} sx={{ borderRadius: 3 }}>
            <CardContent sx={{ p: 2.5 }}>
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.7rem' }}>
                    Completed
                  </Typography>
                  <Typography variant="h4" sx={{ 
                    color: '#7C3AED', 
                    fontWeight: 700,
                    fontSize: '1.75rem',
                    lineHeight: 1.2
                  }}>
                    {stats.completedOrders}
                  </Typography>
                </Box>
                <CheckCircle sx={{ fontSize: 28, color: '#7C3AED', opacity: 0.8 }} />
              </Stack>
            </CardContent>
          </Card>

          <Card elevation={2} sx={{ borderRadius: 3 }}>
            <CardContent sx={{ p: 2.5 }}>
              <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
                <Box>
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: '0.7rem' }}>
                    Achievement
                  </Typography>
                  <Typography variant="h4" sx={{ 
                    color: '#F97316', 
                    fontWeight: 700,
                    fontSize: '1.75rem',
                    lineHeight: 1.2
                  }}>
                    {stats.targetAchievement}%
                  </Typography>
                </Box>
                <ClockIcon sx={{ fontSize: 28, color: '#F97316', opacity: 0.8 }} />
              </Stack>
            </CardContent>
          </Card>
        </Box>

        {/* Progress Bar */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent sx={{ p: 3 }}>
            <Stack direction="row" justifyContent="space-between" alignItems="center" mb={2}>
              <Typography variant="body1" fontWeight={600} color="text.primary">
                Target Progress
              </Typography>
              <Typography variant="body2" color="text.secondary" fontWeight={500}>
                {stats.targetAchievement}%
              </Typography>
            </Stack>
            <LinearProgress
              variant="determinate"
              value={stats.targetAchievement}
              sx={{
                height: 10,
                borderRadius: 5,
                backgroundColor: '#e5e7eb',
                '& .MuiLinearProgress-bar': {
                  borderRadius: 5,
                  background: 'linear-gradient(90deg, #10B981 0%, #1976d2 100%)'
                }
              }}
            />
          </CardContent>
        </Card>

        {/* Current Beat Status */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom sx={{ 
              color: '#1f2937', 
              fontWeight: 600,
              mb: 2
            }}>
              Current Beat
            </Typography>
            <Box sx={{ mb: 3 }}>
              <Typography variant="body1" fontWeight={500} sx={{ mb: 0.5 }}>
                Route: {tripInfo?.trip_city || stats.currentBeat || 'Not assigned'}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Status: {getStatusLabel(stats.routeStatus)}
              </Typography>
              {tripInfo && (
                <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
                  Vehicle: {tripInfo.trip_vehicle_id} | Trip: {tripInfo.trip_id}
                </Typography>
              )}
            </Box>

            {/* Route Status Timeline */}
            <Box sx={{ position: 'relative', mt: 3 }}>
              <Box
                sx={{
                  position: 'absolute',
                  top: '50%',
                  left: 16,
                  right: 16,
                  height: 3,
                  backgroundColor: '#e5e7eb',
                  borderRadius: 1.5,
                  transform: 'translateY(-50%)'
                }}
              />
              
              <Stack direction="row" justifyContent="space-between" alignItems="center" position="relative" zIndex={1}>
                {['Planning', 'Loading', 'On Route', 'Delivering', 'Completed'].map((label, index) => {
                  const statusKeys = ['planning', 'loading', 'on_route', 'delivering', 'completed'];
                  const currentIndex = statusKeys.indexOf(stats.routeStatus);
                  const isCompleted = index < currentIndex;
                  const isActive = index === currentIndex;

                  return (
                    <Box key={label} sx={{ textAlign: 'center', minWidth: 0, flex: 1 }}>
                      <Box
                        sx={{
                          width: 32,
                          height: 32,
                          borderRadius: '50%',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          backgroundColor: isCompleted || isActive ? '#1976d2' : '#e5e7eb',
                          color: isCompleted || isActive ? 'white' : '#9CA3AF',
                          fontSize: '0.75rem',
                          fontWeight: 600,
                          margin: '0 auto',
                          mb: 1
                        }}
                      >
                        {isCompleted ? <CheckCircle sx={{ fontSize: 18 }} /> : index + 1}
                      </Box>
                      <Typography 
                        variant="caption" 
                        sx={{ 
                          color: isCompleted || isActive ? '#1976d2' : '#9CA3AF',
                          fontWeight: isActive ? 600 : 400,
                          fontSize: '0.65rem',
                          display: 'block',
                          lineHeight: 1.2
                        }}
                      >
                        {label}
                      </Typography>
                    </Box>
                  );
                })}
              </Stack>
            </Box>
          </CardContent>
        </Card>

        {/* Quick Actions */}
        <Stack direction="row" spacing={1.5} mb={3}>
          <Button
            variant="contained"
            fullWidth
            size="large"
            startIcon={<LocationIcon />}
            onClick={() => navigate('/mobile/beats')}
            sx={{
              py: 2,
              borderRadius: 3,
              backgroundColor: '#1976d2',
              fontWeight: 600,
              boxShadow: '0 4px 12px rgba(25, 118, 210, 0.3)',
              '&:hover': { 
                backgroundColor: '#1565c0',
                boxShadow: '0 6px 16px rgba(25, 118, 210, 0.4)'
              }
            }}
          >
            View My Beats
          </Button>
          <Button
            variant="outlined"
            fullWidth
            size="large"
            startIcon={<OrdersIcon />}
            onClick={() => navigate('/mobile/orders')}
            sx={{
              py: 2,
              borderRadius: 3,
              borderColor: '#1976d2',
              color: '#1976d2',
              fontWeight: 600,
              borderWidth: 2,
              '&:hover': { 
                backgroundColor: '#e3f2fd',
                borderWidth: 2
              }
            }}
          >
            Order History
          </Button>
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
            label="Inventory"
            icon={<TruckIcon />}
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

export default MobileDashboard;