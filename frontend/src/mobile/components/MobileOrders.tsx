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
  ListItemAvatar,
  ListItemText,
  Avatar,
  Divider,
  Button,
  BottomNavigation,
  BottomNavigationAction,
  Paper,
  TextField,
  InputAdornment,
  Tabs,
  Tab,
  Badge,
  Collapse,
  IconButton as MuiIconButton
} from '@mui/material';
import {
  ArrowBack as BackIcon,
  Search as SearchIcon,
  FilterList as FilterIcon,
  Refresh as RefreshIcon,
  Assignment as OrdersIcon,
  CheckCircle as DeliveredIcon,
  Schedule as PendingIcon,
  LocalShipping as InTransitIcon,
  Cancel as CancelledIcon,
  Person as CustomerIcon,
  LocationOn as LocationIcon,
  Phone as PhoneIcon,
  AccessTime as TimeIcon,
  Euro as EuroIcon,
  ExpandMore as ExpandIcon,
  ExpandLess as CollapseIcon,
  Home as HomeIcon,
  LocalShipping as TruckIcon,
  Route as RouteIcon,
  Info as InfoIcon,
  Star as PriorityIcon
} from '@mui/icons-material';
import { useAuth } from '../contexts/AuthContext';

interface OrderItem {
  item_id: number;
  product_name: string;
  quantity: number;
  unit_price: number;
  total_price: number;
}

interface Order {
  order_id: string;
  customer_name: string;
  customer_phone?: string;
  delivery_address: string;
  status: 'pending' | 'in-transit' | 'delivered' | 'cancelled';
  priority: 'low' | 'medium' | 'high';
  order_date: string;
  delivery_date?: string;
  total_amount: number;
  payment_status: 'pending' | 'paid' | 'refunded';
  delivery_notes?: string;
  items: OrderItem[];
  estimated_delivery_time?: string;
  actual_delivery_time?: string;
}

const MobileOrders: React.FC = () => {
  const { currentUser } = useAuth();
  const navigate = useNavigate();
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedTab, setSelectedTab] = useState(0);
  const [expandedOrders, setExpandedOrders] = useState<Set<string>>(new Set());
  const [bottomNavValue, setBottomNavValue] = useState(3); // Orders tab

  // Tab filters
  const orderFilters = ['all', 'pending', 'in-transit', 'delivered', 'cancelled'];

  // Mock data for demonstration
  useEffect(() => {
    const mockOrders: Order[] = [
      {
        order_id: 'ORD-2024-001',
        customer_name: 'ABC Electronics',
        customer_phone: '+47 123 45 678',
        delivery_address: '123 Main Street, Downtown Oslo',
        status: 'delivered',
        priority: 'high',
        order_date: '2024-01-15',
        delivery_date: '2024-01-15',
        total_amount: 2450.00,
        payment_status: 'paid',
        delivery_notes: 'Delivered to reception desk. Signed by John.',
        estimated_delivery_time: '09:00',
        actual_delivery_time: '08:55',
        items: [
          { item_id: 1, product_name: 'Laptop Computer', quantity: 2, unit_price: 1000.00, total_price: 2000.00 },
          { item_id: 2, product_name: 'Mouse', quantity: 3, unit_price: 150.00, total_price: 450.00 }
        ]
      },
      {
        order_id: 'ORD-2024-002',
        customer_name: 'City Office Supplies',
        customer_phone: '+47 234 56 789',
        delivery_address: '456 Oak Avenue, Business District',
        status: 'in-transit',
        priority: 'medium',
        order_date: '2024-01-15',
        total_amount: 890.50,
        payment_status: 'paid',
        estimated_delivery_time: '10:30',
        items: [
          { item_id: 3, product_name: 'Office Chairs', quantity: 4, unit_price: 200.00, total_price: 800.00 },
          { item_id: 4, product_name: 'Desk Lamp', quantity: 1, unit_price: 90.50, total_price: 90.50 }
        ]
      },
      {
        order_id: 'ORD-2024-003',
        customer_name: 'Tech Solutions AS',
        customer_phone: '+47 345 67 890',
        delivery_address: '789 Pine Boulevard, Tech Park',
        status: 'pending',
        priority: 'low',
        order_date: '2024-01-16',
        total_amount: 1250.75,
        payment_status: 'pending',
        estimated_delivery_time: '14:00',
        items: [
          { item_id: 5, product_name: 'Monitor', quantity: 2, unit_price: 500.00, total_price: 1000.00 },
          { item_id: 6, product_name: 'Keyboard', quantity: 5, unit_price: 50.15, total_price: 250.75 }
        ]
      },
      {
        order_id: 'ORD-2024-004',
        customer_name: 'Nordic Restaurants Group',
        customer_phone: '+47 456 78 901',
        delivery_address: '321 Cedar Street, Restaurant Row',
        status: 'cancelled',
        priority: 'high',
        order_date: '2024-01-14',
        total_amount: 3200.00,
        payment_status: 'refunded',
        delivery_notes: 'Cancelled due to stock shortage.',
        items: [
          { item_id: 7, product_name: 'Industrial Freezer', quantity: 1, unit_price: 3200.00, total_price: 3200.00 }
        ]
      },
      {
        order_id: 'ORD-2024-005',
        customer_name: 'Downtown Pharmacy',
        customer_phone: '+47 567 89 012',
        delivery_address: '654 Elm Drive, Medical Center',
        status: 'delivered',
        priority: 'medium',
        order_date: '2024-01-14',
        delivery_date: '2024-01-15',
        total_amount: 675.25,
        payment_status: 'paid',
        delivery_notes: 'Left with security guard.',
        estimated_delivery_time: '11:00',
        actual_delivery_time: '11:15',
        items: [
          { item_id: 8, product_name: 'Medical Supplies', quantity: 1, unit_price: 675.25, total_price: 675.25 }
        ]
      }
    ];

    setOrders(mockOrders);
  }, []);

  const getStatusColor = (status: string) => {
    const colors = {
      pending: 'warning',
      'in-transit': 'primary',
      delivered: 'success',
      cancelled: 'error'
    };
    return colors[status as keyof typeof colors] || 'default';
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'delivered': return <DeliveredIcon sx={{ fontSize: 20 }} />;
      case 'in-transit': return <InTransitIcon sx={{ fontSize: 20 }} />;
      case 'pending': return <PendingIcon sx={{ fontSize: 20 }} />;
      case 'cancelled': return <CancelledIcon sx={{ fontSize: 20 }} />;
      default: return <OrdersIcon sx={{ fontSize: 20 }} />;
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

  const getPaymentStatusColor = (status: string) => {
    const colors = {
      paid: 'success',
      pending: 'warning',
      refunded: 'info'
    };
    return colors[status as keyof typeof colors] || 'default';
  };

  const handleBottomNavChange = (event: React.SyntheticEvent, newValue: number) => {
    setBottomNavValue(newValue);
    const paths = ['dashboard', 'beats', 'route', 'orders'];
    navigate(`/mobile/${paths[newValue]}`);
  };

  const refreshOrders = async () => {
    setLoading(true);
    // Simulate API refresh
    setTimeout(() => setLoading(false), 1000);
  };

  const toggleOrderExpansion = (orderId: string) => {
    const newExpanded = new Set(expandedOrders);
    if (newExpanded.has(orderId)) {
      newExpanded.delete(orderId);
    } else {
      newExpanded.add(orderId);
    }
    setExpandedOrders(newExpanded);
  };

  // Filter orders based on search and tab
  const filteredOrders = orders.filter(order => {
    const matchesSearch = searchQuery === '' || 
      order.order_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      order.customer_name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      order.delivery_address.toLowerCase().includes(searchQuery.toLowerCase());

    const statusFilter = orderFilters[selectedTab];
    const matchesStatus = statusFilter === 'all' || order.status === statusFilter;

    return matchesSearch && matchesStatus;
  });

  // Statistics for each tab
  const getTabStats = () => {
    return orderFilters.map(filter => {
      if (filter === 'all') return orders.length;
      return orders.filter(order => order.status === filter).length;
    });
  };

  const tabStats = getTabStats();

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
            <OrdersIcon sx={{ mr: 1.5 }} />
            <Typography variant="h6" sx={{ fontWeight: 600 }}>
              Order History
            </Typography>
          </Box>
          <IconButton 
            color="inherit" 
            onClick={refreshOrders}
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

      {/* Search Bar */}
      <Box sx={{ p: 2, backgroundColor: 'white', borderBottom: '1px solid #e5e7eb' }}>
        <TextField
          fullWidth
          placeholder="Search orders, customers, or addresses..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <SearchIcon color="action" />
              </InputAdornment>
            ),
          }}
          sx={{
            '& .MuiOutlinedInput-root': {
              borderRadius: 3,
              backgroundColor: '#f8fafc'
            }
          }}
        />
      </Box>

      {/* Status Tabs */}
      <Box sx={{ backgroundColor: 'white', borderBottom: '1px solid #e5e7eb' }}>
        <Tabs
          value={selectedTab}
          onChange={(e, newValue) => setSelectedTab(newValue)}
          variant="scrollable"
          scrollButtons="auto"
          sx={{
            '& .MuiTab-root': {
              minWidth: 'auto',
              px: 2,
              textTransform: 'none',
              fontWeight: 500
            }
          }}
        >
          {orderFilters.map((filter, index) => (
            <Tab
              key={filter}
              label={
                <Badge badgeContent={tabStats[index]} color="primary">
                  <Typography variant="body2" sx={{ fontWeight: 500 }}>
                    {filter.charAt(0).toUpperCase() + filter.slice(1)}
                  </Typography>
                </Badge>
              }
            />
          ))}
        </Tabs>
      </Box>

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
        {/* Orders Summary */}
        <Card elevation={2} sx={{ mb: 3, borderRadius: 3 }}>
          <CardContent sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom sx={{ fontWeight: 600, mb: 2 }}>
              Summary
            </Typography>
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
                  fontSize: '2rem',
                  lineHeight: 1
                }}>
                  {filteredOrders.length}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Orders Found
                </Typography>
              </Box>
              <Box>
                <Typography variant="h3" sx={{ 
                  color: '#10B981', 
                  fontWeight: 700,
                  fontSize: '2rem',
                  lineHeight: 1
                }}>
                  €{filteredOrders.reduce((sum, order) => sum + order.total_amount, 0).toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ 
                  fontSize: '0.7rem',
                  display: 'block',
                  mt: 0.5
                }}>
                  Total Value
                </Typography>
              </Box>
            </Box>
          </CardContent>
        </Card>

        {/* Orders List */}
        <Stack spacing={2} mb={3}>
          {filteredOrders.map((order) => (
            <Card key={order.order_id} elevation={2} sx={{ borderRadius: 3 }}>
              <CardContent sx={{ p: 3 }}>
                <Stack direction="row" justifyContent="space-between" alignItems="flex-start" mb={2}>
                  <Box sx={{ flex: 1, mr: 2 }}>
                    <Stack direction="row" alignItems="center" spacing={1} mb={1}>
                      <Typography variant="h6" sx={{ fontWeight: 600 }}>
                        {order.order_id}
                      </Typography>
                      <Box sx={{ 
                        width: 8,
                        height: 8,
                        borderRadius: '50%',
                        backgroundColor: getPriorityColor(order.priority)
                      }} />
                    </Stack>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 0.5 }}>
                      {order.customer_name}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {order.order_date}
                    </Typography>
                  </Box>
                  <Stack alignItems="flex-end" spacing={1}>
                    <Chip 
                      label={order.status.replace('-', ' ')}
                      color={getStatusColor(order.status) as any}
                      icon={getStatusIcon(order.status)}
                      size="small"
                      sx={{ fontWeight: 500 }}
                    />
                    <Typography variant="body2" sx={{ fontWeight: 600, color: '#1976d2' }}>
                      €{order.total_amount.toFixed(2)}
                    </Typography>
                  </Stack>
                </Stack>

                <List sx={{ py: 0, mt: 1 }}>
                  <ListItem sx={{ px: 0, py: 0.5 }}>
                    <ListItemAvatar>
                      <Avatar sx={{ 
                        width: 32, 
                        height: 32, 
                        backgroundColor: '#e3f2fd',
                        color: '#1976d2'
                      }}>
                        <LocationIcon sx={{ fontSize: 18 }} />
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText 
                      primary={order.delivery_address}
                      secondary="Delivery Address"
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

                  {order.customer_phone && (
                    <ListItem sx={{ px: 0, py: 0.5 }}>
                      <ListItemAvatar>
                        <Avatar sx={{ 
                          width: 32, 
                          height: 32, 
                          backgroundColor: '#e8f5e8',
                          color: '#2e7d32'
                        }}>
                          <PhoneIcon sx={{ fontSize: 18 }} />
                        </Avatar>
                      </ListItemAvatar>
                      <ListItemText 
                        primary={order.customer_phone}
                        secondary="Contact Number"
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

                  <ListItem sx={{ px: 0, py: 0.5 }}>
                    <ListItemAvatar>
                      <Avatar sx={{ 
                        width: 32, 
                        height: 32, 
                        backgroundColor: '#fff3e0',
                        color: '#f57c00'
                      }}>
                        <TimeIcon sx={{ fontSize: 18 }} />
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText 
                      primary={order.estimated_delivery_time || 'TBD'}
                      secondary={
                        order.actual_delivery_time ? 
                        `Delivered at ${order.actual_delivery_time}` : 
                        'Estimated Delivery'
                      }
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

                  <ListItem sx={{ px: 0, py: 0.5 }}>
                    <ListItemAvatar>
                      <Avatar sx={{ 
                        width: 32, 
                        height: 32, 
                        backgroundColor: '#f3e8ff',
                        color: '#7c3aed'
                      }}>
                        <EuroIcon sx={{ fontSize: 18 }} />
                      </Avatar>
                    </ListItemAvatar>
                    <ListItemText 
                      primary={
                        <Stack direction="row" alignItems="center" spacing={1}>
                          <Typography variant="body2" sx={{ fontWeight: 500 }}>
                            €{order.total_amount.toFixed(2)}
                          </Typography>
                          <Chip 
                            label={order.payment_status}
                            color={getPaymentStatusColor(order.payment_status) as any}
                            size="small"
                            sx={{ 
                              height: 20,
                              '& .MuiChip-label': { fontSize: '0.6rem', px: 1 }
                            }}
                          />
                        </Stack>
                      }
                      secondary="Total Amount"
                      secondaryTypographyProps={{ 
                        variant: 'caption', 
                        fontSize: '0.7rem' 
                      }}
                    />
                  </ListItem>
                </List>

                {/* Expandable Items Section */}
                <Box sx={{ mt: 2 }}>
                  <Button
                    fullWidth
                    variant="text"
                    onClick={() => toggleOrderExpansion(order.order_id)}
                    endIcon={expandedOrders.has(order.order_id) ? <CollapseIcon /> : <ExpandIcon />}
                    sx={{ 
                      fontWeight: 500,
                      borderRadius: 2,
                      justifyContent: 'space-between'
                    }}
                  >
                    View Items ({order.items.length})
                  </Button>
                  
                  <Collapse in={expandedOrders.has(order.order_id)} timeout="auto">
                    <Box sx={{ mt: 2, p: 2, backgroundColor: '#f8fafc', borderRadius: 2 }}>
                      <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 1 }}>
                        Order Items
                      </Typography>
                      {order.items.map((item, index) => (
                        <Box key={item.item_id} sx={{ mb: 1 }}>
                          <Stack direction="row" justifyContent="space-between" alignItems="center">
                            <Box sx={{ flex: 1 }}>
                              <Typography variant="body2" sx={{ fontWeight: 500 }}>
                                {item.product_name}
                              </Typography>
                              <Typography variant="caption" color="text.secondary">
                                Qty: {item.quantity} × €{item.unit_price.toFixed(2)}
                              </Typography>
                            </Box>
                            <Typography variant="body2" sx={{ fontWeight: 600, color: '#1976d2' }}>
                              €{item.total_price.toFixed(2)}
                            </Typography>
                          </Stack>
                          {index < order.items.length - 1 && <Divider sx={{ my: 1 }} />}
                        </Box>
                      ))}

                      {order.delivery_notes && (
                        <Box sx={{ mt: 2, p: 1.5, backgroundColor: 'white', borderRadius: 1 }}>
                          <Typography variant="caption" sx={{ fontWeight: 600, display: 'block', mb: 0.5 }}>
                            Delivery Notes:
                          </Typography>
                          <Typography variant="body2" color="text.secondary">
                            {order.delivery_notes}
                          </Typography>
                        </Box>
                      )}
                    </Box>
                  </Collapse>
                </Box>
              </CardContent>
            </Card>
          ))}

          {filteredOrders.length === 0 && !loading && (
            <Card elevation={2} sx={{ borderRadius: 3 }}>
              <CardContent sx={{ textAlign: 'center', py: 8 }}>
                <OrdersIcon sx={{ 
                  fontSize: 64, 
                  color: 'text.secondary', 
                  mb: 2, 
                  opacity: 0.5 
                }} />
                <Typography variant="h6" color="text.secondary" gutterBottom sx={{ fontWeight: 500 }}>
                  {searchQuery ? 'No orders found' : 'No orders available'}
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  {searchQuery ? 'Try adjusting your search criteria' : 'Orders will appear here once they are created'}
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

export default MobileOrders;