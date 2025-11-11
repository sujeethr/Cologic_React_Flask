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
  CardActions,
  Button,
  Chip,
  Container,
  Avatar,
  Stack,
  List,
  ListItem,
  ListItemAvatar,
  ListItemText,
  BottomNavigation,
  BottomNavigationAction,
  Paper,
  Fab,
  Divider
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  Add as AddIcon,
  LocationOn as LocationIcon,
  Person as PersonIcon,
  AccessTime as TimeIcon,
  Refresh as RefreshIcon,
  Assignment as OrdersIcon,
  LocalShipping as TruckIcon,
  Home as HomeIcon,
  Route as RouteIcon,
  CheckCircle,
  PlayArrow as StartIcon,
  Visibility as ViewIcon,
  AssignmentInd as AssignIcon
} from '@mui/icons-material';
import { useAuth } from '../contexts/AuthContext';

interface Beat {
  beat_id: number;
  beat_name: string;
  description?: string;
  driver_id?: number;
  driver_name?: string;
  status: 'active' | 'inactive' | 'in-progress' | 'completed';
  assigned_date?: string;
  orders_count: number;
  estimated_duration?: string;
  route_info?: string;
}

const MobileBeats: React.FC = () => {
  const { currentUser } = useAuth();
  const navigate = useNavigate();
  const [beats, setBeats] = useState<Beat[]>([]);
  const [loading, setLoading] = useState(false);
  const [bottomNavValue, setBottomNavValue] = useState(1); // Beats tab

  // Mock data for demonstration
  useEffect(() => {
    const mockBeats: Beat[] = [
      {
        beat_id: 1,
        beat_name: 'Downtown Route A',
        description: 'Central business district delivery route',
        driver_id: 1,
        driver_name: 'John Driver',
        status: 'in-progress',
        assigned_date: '2024-01-15',
        orders_count: 8,
        estimated_duration: '4 hours',
        route_info: 'Main St → Oak Ave → Pine Blvd'
      },
      {
        beat_id: 2,
        beat_name: 'Westside Route B',
        description: 'Residential area deliveries',
        status: 'active',
        orders_count: 12,
        estimated_duration: '5 hours',
        route_info: 'West End → Maple Dr → Cedar St'
      },
      {
        beat_id: 3,
        beat_name: 'Industrial Zone C',
        description: 'Commercial and industrial deliveries',
        driver_id: 2,
        driver_name: 'Sarah Wilson',
        status: 'completed',
        assigned_date: '2024-01-15',
        orders_count: 6,
        estimated_duration: '3 hours',
        route_info: 'Industrial Rd → Commerce Dr'
      }
    ];

    setBeats(mockBeats);
  }, []);

  const getStatusColor = (status: string) => {
    const colors = {
      active: 'primary',
      'in-progress': 'warning',
      completed: 'success',
      inactive: 'default'
    };
    return colors[status as keyof typeof colors] || 'default';
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'in-progress': return <TruckIcon sx={{ fontSize: 20 }} />;
      case 'completed': return <CheckCircle sx={{ fontSize: 20 }} />;
      default: return <LocationIcon sx={{ fontSize: 20 }} />;
    }
  };

  const refreshBeats = async () => {
    setLoading(true);
    // Simulate API refresh
    setTimeout(() => setLoading(false), 1000);
  };

  const handleBottomNavChange = (event: React.SyntheticEvent, newValue: number) => {
    setBottomNavValue(newValue);
    const paths = ['dashboard', 'beats', 'route', 'orders'];
    navigate(`/mobile/${paths[newValue]}`);
  };

  const totalActiveBeats = beats.filter(b => b.status === 'active' || b.status === 'in-progress').length;
  const totalCompleted = beats.filter(b => b.status === 'completed').length;
  const totalOrders = beats.reduce((sum, beat) => sum + beat.orders_count, 0);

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
            <TruckIcon sx={{ mr: 1.5 }} />
            <Typography variant="h6" sx={{ fontWeight: 600 }}>
              My Delivery Beats
            </Typography>
          </Box>
          <IconButton 
            color="inherit" 
            onClick={refreshBeats}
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
        {/* Stats Summary */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom sx={{ fontWeight: 600, mb: 2 }}>
              Today's Summary
            </Typography>
            <Box sx={{ 
              display: 'grid', 
              gridTemplateColumns: '1fr 1fr 1fr', 
              gap: 2, 
              textAlign: 'center' 
            }}>
              <Box>
                <Typography variant="h3" sx={{ 
                  color: '#1976d2', 
                  fontWeight: 700,
                  fontSize: '2rem',
                  lineHeight: 1
                }}>
                  {totalActiveBeats}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Active Beats
                </Typography>
              </Box>
              <Box>
                <Typography variant="h3" sx={{ 
                  color: '#10B981', 
                  fontWeight: 700,
                  fontSize: '2rem',
                  lineHeight: 1
                }}>
                  {totalCompleted}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Completed
                </Typography>
              </Box>
              <Box>
                <Typography variant="h3" sx={{ 
                  color: '#F97316', 
                  fontWeight: 700,
                  fontSize: '2rem',
                  lineHeight: 1
                }}>
                  {totalOrders}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Total Orders
                </Typography>
              </Box>
            </Box>
          </CardContent>
        </Card>

        {/* Beats List */}
        <Stack spacing={2} mb={3}>
          {beats.map((beat) => (
            <Card key={beat.beat_id} elevation={2} sx={{ borderRadius: 3 }}>
              <CardContent sx={{ p: 3, pb: 2 }}>
                <Stack direction="row" justifyContent="space-between" alignItems="flex-start" mb={2}>
                  <Box sx={{ flex: 1, mr: 2 }}>
                    <Typography variant="h6" sx={{ fontWeight: 600, mb: 0.5 }}>
                      {beat.beat_name}
                    </Typography>
                    {beat.description && (
                      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                        {beat.description}
                      </Typography>
                    )}
                  </Box>
                  <Chip 
                    label={beat.status.replace('-', ' ')}
                    color={getStatusColor(beat.status) as any}
                    icon={getStatusIcon(beat.status)}
                    size="small"
                    sx={{ 
                      fontWeight: 500,
                      '& .MuiChip-icon': { fontSize: 16 }
                    }}
                  />
                </Stack>

                <List sx={{ py: 0, mt: 1 }}>
                  {beat.driver_name && (
                    <ListItem sx={{ px: 0, py: 1 }}>
                      <ListItemAvatar>
                        <Avatar sx={{ 
                          width: 36, 
                          height: 36, 
                          backgroundColor: '#e3f2fd',
                          color: '#1976d2'
                        }}>
                          <PersonIcon sx={{ fontSize: 20 }} />
                        </Avatar>
                      </ListItemAvatar>
                      <ListItemText 
                        primary={beat.driver_name}
                        secondary="Assigned Driver"
                        primaryTypographyProps={{ 
                          variant: 'body2', 
                          fontWeight: 500 
                        }}
                        secondaryTypographyProps={{ 
                          variant: 'caption', 
                          fontSize: '0.7rem' 
                        }}
                      />
                    </ListItem>
                  )}
                  
                  <ListItem sx={{ px: 0, py: 1 }}>
                    <ListItemAvatar>
                      <Avatar sx={{ 
                        width: 36, 
                        height: 36, 
                        backgroundColor: '#e8f5e8',
                        color: '#2e7d32'
                      }}>
                        <OrdersIcon sx={{ fontSize: 20 }} />
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText 
                      primary={`${beat.orders_count} orders`}
                      secondary={beat.estimated_duration ? `Est. ${beat.estimated_duration}` : 'Duration TBD'}
                      primaryTypographyProps={{ 
                        variant: 'body2', 
                        fontWeight: 500 
                      }}
                      secondaryTypographyProps={{ 
                        variant: 'caption', 
                        fontSize: '0.7rem' 
                      }}
                    />
                  </ListItem>

                  {beat.route_info && (
                    <ListItem sx={{ px: 0, py: 1 }}>
                      <ListItemAvatar>
                        <Avatar sx={{ 
                          width: 36, 
                          height: 36, 
                          backgroundColor: '#fff3e0',
                          color: '#f57c00'
                        }}>
                          <LocationIcon sx={{ fontSize: 20 }} />
                        </Avatar>
                      </ListItemAvatar>
                      <ListItemText 
                        primary={beat.route_info}
                        secondary="Route Information"
                        primaryTypographyProps={{ 
                          variant: 'body2', 
                          fontWeight: 500 
                        }}
                        secondaryTypographyProps={{ 
                          variant: 'caption', 
                          fontSize: '0.7rem' 
                        }}
                      />
                    </ListItem>
                  )}

                  {beat.assigned_date && (
                    <ListItem sx={{ px: 0, py: 1 }}>
                      <ListItemAvatar>
                        <Avatar sx={{ 
                          width: 36, 
                          height: 36, 
                          backgroundColor: '#f3e8ff',
                          color: '#7c3aed'
                        }}>
                          <TimeIcon sx={{ fontSize: 20 }} />
                        </Avatar>
                      </ListItemAvatar>
                      <ListItemText 
                        primary={beat.assigned_date}
                        secondary="Assigned Date"
                        primaryTypographyProps={{ 
                          variant: 'body2', 
                          fontWeight: 500 
                        }}
                        secondaryTypographyProps={{ 
                          variant: 'caption', 
                          fontSize: '0.7rem' 
                        }}
                      />
                    </ListItem>
                  )}
                </List>
              </CardContent>

              <CardActions sx={{ px: 3, pb: 2 }}>
                <Stack direction="row" spacing={1} width="100%">
                  {beat.status === 'active' && (
                    <Button 
                      variant="contained" 
                      size="small" 
                      startIcon={<StartIcon />}
                      sx={{ 
                        flex: 1,
                        fontWeight: 500,
                        borderRadius: 2
                      }}
                    >
                      Start Route
                    </Button>
                  )}
                  {beat.status === 'in-progress' && (
                    <Button 
                      variant="outlined" 
                      size="small" 
                      color="warning"
                      startIcon={<ViewIcon />}
                      sx={{ 
                        flex: 1,
                        fontWeight: 500,
                        borderRadius: 2
                      }}
                    >
                      View Progress
                    </Button>
                  )}
                  {(currentUser?.role === 'admin' || currentUser?.role === 'warehouse_manager') && (
                    <Button 
                      variant="text"
                      size="small"
                      startIcon={<AssignIcon />}
                      sx={{ 
                        fontWeight: 500,
                        borderRadius: 2
                      }}
                    >
                      {beat.driver_id ? 'Reassign' : 'Assign'}
                    </Button>
                  )}
                </Stack>
              </CardActions>
            </Card>
          ))}

          {beats.length === 0 && !loading && (
            <Card elevation={2} sx={{ borderRadius: 3 }}>
              <CardContent sx={{ textAlign: 'center', py: 8 }}>
                <LocationIcon sx={{ 
                  fontSize: 64, 
                  color: 'text.secondary', 
                  mb: 2, 
                  opacity: 0.5 
                }} />
                <Typography variant="h6" color="text.secondary" gutterBottom sx={{ fontWeight: 500 }}>
                  No beats available
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Check back later for new delivery routes
                </Typography>
              </CardContent>
            </Card>
          )}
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

export default MobileBeats;