import React from 'react';
import { 
  Box, 
  AppBar, 
  Toolbar, 
  Typography, 
  IconButton, 
  Card, 
  CardContent,
  Chip,
  Button,
  List,
  ListItem,
  ListItemText,
  Avatar,
  Divider
} from '@mui/material';
import { 
  Logout as LogoutIcon, 
  LocalShipping as TruckIcon,
  LocationOn as LocationIcon,
  Assignment as OrdersIcon,
  AccountCircle as ProfileIcon
} from '@mui/icons-material';
import { useAuth } from '../contexts/AuthContext';

const MobileDashboard: React.FC = () => {
  const { currentUser, logout } = useAuth();

  const handleLogout = async () => {
    try {
      await logout();
    } catch (error) {
      console.error('Logout failed:', error);
    }
  };

  // Mock data - in real app this would come from API
  const driverStats = {
    todayOrders: 12,
    completedOrders: 8,
    pendingOrders: 4,
    totalDeliveries: 156
  };

  const recentOrders = [
    { id: 'ORD-001', customer: 'Metro Store Downtown', status: 'completed', time: '10:30 AM' },
    { id: 'ORD-002', customer: 'City Mall Branch', status: 'in-progress', time: '11:45 AM' },
    { id: 'ORD-003', customer: 'Westside Supermarket', status: 'pending', time: '1:15 PM' },
  ];

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed': return 'success';
      case 'in-progress': return 'warning';
      case 'pending': return 'default';
      default: return 'default';
    }
  };

  return (
    <Box sx={{ flexGrow: 1, backgroundColor: '#f5f5f5', minHeight: '100vh' }}>
      {/* Header */}
      <AppBar position="static" sx={{ backgroundColor: '#1976d2' }}>
        <Toolbar>
          <Avatar sx={{ mr: 2, backgroundColor: '#fff', color: '#1976d2' }}>
            <TruckIcon />
          </Avatar>
          <Box sx={{ flexGrow: 1 }}>
            <Typography variant="h6" color="inherit">
              Cologic Driver
            </Typography>
            <Typography variant="caption" color="inherit" sx={{ opacity: 0.9 }}>
              Welcome, {currentUser?.name || 'Driver'}
            </Typography>
          </Box>
          <IconButton color="inherit" onClick={handleLogout}>
            <LogoutIcon />
          </IconButton>
        </Toolbar>
      </AppBar>

      <Box sx={{ p: 2 }}>
        {/* Driver Info Card */}
        <Card sx={{ mb: 2 }}>
          <CardContent>
            <Box display="flex" alignItems="center" mb={2}>
              <Avatar sx={{ mr: 2, width: 56, height: 56 }}>
                <ProfileIcon fontSize="large" />
              </Avatar>
              <Box>
                <Typography variant="h6">{currentUser?.name}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {currentUser?.email}
                </Typography>
                <Chip 
                  label={currentUser?.role || 'Driver'} 
                  size="small" 
                  color="primary" 
                  sx={{ mt: 0.5 }} 
                />
              </Box>
            </Box>
            
            {currentUser?.city && (
              <Box display="flex" alignItems="center" mt={1}>
                <LocationIcon fontSize="small" sx={{ mr: 1, color: 'text.secondary' }} />
                <Typography variant="body2" color="text.secondary">
                  {currentUser.city}
                </Typography>
              </Box>
            )}
          </CardContent>
        </Card>

        {/* Stats Cards */}
        <Box display="flex" gap={1} mb={2} sx={{ overflowX: 'auto' }}>
          <Card sx={{ minWidth: 120, textAlign: 'center' }}>
            <CardContent sx={{ pb: 1 }}>
              <Typography variant="h4" color="primary">
                {driverStats.todayOrders}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Today's Orders
              </Typography>
            </CardContent>
          </Card>
          
          <Card sx={{ minWidth: 120, textAlign: 'center' }}>
            <CardContent sx={{ pb: 1 }}>
              <Typography variant="h4" color="success.main">
                {driverStats.completedOrders}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Completed
              </Typography>
            </CardContent>
          </Card>
          
          <Card sx={{ minWidth: 120, textAlign: 'center' }}>
            <CardContent sx={{ pb: 1 }}>
              <Typography variant="h4" color="warning.main">
                {driverStats.pendingOrders}
              </Typography>
              <Typography variant="caption" color="text.secondary">
                Pending
              </Typography>
            </CardContent>
          </Card>
        </Box>

        {/* Recent Orders */}
        <Card>
          <CardContent>
            <Box display="flex" justifyContent="space-between" alignItems="center" mb={2}>
              <Typography variant="h6" display="flex" alignItems="center">
                <OrdersIcon sx={{ mr: 1 }} />
                Recent Orders
              </Typography>
              <Button size="small" href="/mobile/beats">View All</Button>
            </Box>
            
            <List sx={{ pt: 0 }}>
              {recentOrders.map((order, index) => (
                <React.Fragment key={order.id}>
                  <ListItem sx={{ px: 0 }}>
                    <ListItemText
                      primary={order.customer}
                      secondary={
                        <Box display="flex" justifyContent="space-between" alignItems="center" mt={0.5}>
                          <Typography variant="caption" color="text.secondary">
                            {order.id} • {order.time}
                          </Typography>
                          <Chip 
                            label={order.status.replace('-', ' ')} 
                            size="small" 
                            color={getStatusColor(order.status) as any}
                          />
                        </Box>
                      }
                    />
                  </ListItem>
                  {index < recentOrders.length - 1 && <Divider />}
                </React.Fragment>
              ))}
            </List>
          </CardContent>
        </Card>

        {/* Quick Actions */}
        <Box mt={2} display="flex" gap={1}>
          <Button 
            variant="contained" 
            fullWidth 
            startIcon={<LocationIcon />}
            sx={{ py: 1.5 }}
          >
            View My Beats
          </Button>
          <Button 
            variant="outlined" 
            fullWidth 
            startIcon={<OrdersIcon />}
            sx={{ py: 1.5 }}
          >
            Order History
          </Button>
        </Box>
      </Box>
    </Box>
  );
};

export default MobileDashboard;