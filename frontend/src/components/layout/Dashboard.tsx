import React, { useState } from 'react';
import {
  Box,
  Card,
  Drawer,
  AppBar,
  Toolbar,
  List,
  Typography,
  Divider,
  IconButton,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Collapse,
  Button,
  useTheme,
  useMediaQuery,
  Tooltip,
} from '@mui/material';
import {
  Menu as MenuIcon,
  Dashboard as DashboardIcon,
  ShoppingCart,
  LocalShipping,
  Inventory2,
  AdminPanelSettings,
  ExpandLess,
  ExpandMore,
  Assignment,
  Storefront,
  Route,
  Warehouse,
  Business,
  People,
  AccountTree,
  Logout,
  Description,
  CloudSync,
  AutoAwesome,
} from '@mui/icons-material';
import AssistantPanel from '../assistant/AssistantPanel';
import TripsPage from '../orders/TripsPage';
import { User } from '../../types/auth';
import SecondaryOrders from '../orders/SecondaryOrders';
import PrimaryOrders from '../orders/PrimaryOrders';
import WarehouseOrders from '../orders/WarehouseOrders';
import TripPlanningPage from '../orders/TripPlanningPage';
import DriverAssignmentPage from '../orders/DriverAssignmentPage';
import VehicleAssignmentPage from '../orders/vehicle-assignment/VehicleAssignmentPage';
import ContractsDashboard from '../contracts/ContractsDashboard';
import WarehouseLoadoutPage from '../warehouse/WarehouseLoadoutPage';
import SyncFromLive from '../admin/SyncFromLive';
import UserManagement from '../admin/UserManagement';
import InwardStock from '../inventory/InwardStock';
import StoresManagement from '../stores/StoresManagement';

const drawerWidth = 280;
const collapsedDrawerWidth = 72;

interface DashboardProps {
  user: User;
  onLogout: () => void;
}

type MenuState = {
  orderCapture: boolean;
  tripPlanning: boolean;
  inventoryOperations: boolean;
  contractManagement: boolean;
  adminOperations: boolean;
};

const Dashboard: React.FC<DashboardProps> = ({ user, onLogout }) => {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));
  const [mobileOpen, setMobileOpen] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [sidebarExpanded, setSidebarExpanded] = useState(false);
  const [activeView, setActiveView] = useState('secondary-orders');
  const [menuState, setMenuState] = useState<MenuState>({
    orderCapture: true,
    tripPlanning: false,
    inventoryOperations: false,
    contractManagement: false,
    adminOperations: false,
  });

  const handleDrawerToggle = () => {
    setMobileOpen(!mobileOpen);
  };

  const handleSidebarEnter = () => {
    setSidebarExpanded(true);
  };

  const handleSidebarLeave = () => {
    setSidebarExpanded(false);
  };

  const handleMenuToggle = (menu: keyof MenuState) => {
    setMenuState(prev => ({
      ...prev,
      [menu]: !prev[menu]
    }));
  };

  const handleMenuItemClick = (view: string) => {
    setActiveView(view);
    if (isMobile) {
      setMobileOpen(false);
    }
  };

  const currentDrawerWidth = sidebarExpanded ? drawerWidth : collapsedDrawerWidth;

  const renderContent = () => {
    switch (activeView) {
      case 'secondary-orders':
        return <SecondaryOrders />;
      case 'primary-orders':
        return <PrimaryOrders />;
      case 'warehouse-orders':
        return <WarehouseOrders />;
      case 'trip-planning':
        return <TripPlanningPage onOpenNewUi={() => setActiveView('vehicle-assignment-new')} />;
      case 'vehicle-assignment-new':
        return <VehicleAssignmentPage onOpenClassic={() => setActiveView('trip-planning')} />;
      case 'trips':
        return <TripsPage />;
      case 'driver-assignment':
        return <DriverAssignmentPage />;
      case 'warehouse-loadout':
        return <WarehouseLoadoutPage />;
      case 'inward-stock':
        return <InwardStock />;
      case 'settle-routes':
        return (
          <Box sx={{ p: 3 }}>
            <Typography variant="h4" component="h1" sx={{ fontWeight: 600, mb: 2 }}>Settle Routes</Typography>
            <Typography variant="body1" sx={{ color: 'text.secondary', mb: 4 }}>
              Manage route settlements and delivery confirmations.
            </Typography>
          </Box>
        );
      case 'contracts':
        return <ContractsDashboard />;
      case 'stores-management':
        return <StoresManagement />;
      case 'user-management':
        return <UserManagement />;
      case 'sync-from-live':
        return <SyncFromLive />;
      default:
        return (
          <Box sx={{ p: 3 }}>
            <Typography variant="h4" component="h1" sx={{ fontWeight: 600, mb: 2 }}>Dashboard</Typography>
            <Typography variant="body1" sx={{ color: 'text.secondary', mb: 4 }}>
              Welcome to Cologic ERP. Use the navigation menu to access different modules.
            </Typography>
            
            {/* Quick stats or widgets can go here */}
            <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: 3 }}>
              <Card sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 1 }}>Order Capture</Typography>
                <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                  Manage primary, secondary, and warehouse orders
                </Typography>
              </Card>
              <Card sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 1 }}>Trip Planning</Typography>
                <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                  Manage trip planning and route optimization
                </Typography>
              </Card>
              <Card sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 1 }}>Inventory Operations</Typography>
                <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                  Manage stock and inventory levels
                </Typography>
              </Card>
              <Card sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 1 }}>Admin Operations</Typography>
                <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                  Configure brands, networks, and users
                </Typography>
              </Card>
            </Box>
          </Box>
        );
    }
  };

  const drawer = (
    <div>
      <Toolbar sx={{ backgroundColor: 'rgba(255,255,255,0.1)', minHeight: '64px !important' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', width: '100%', justifyContent: sidebarExpanded ? 'flex-start' : 'center' }}>
          <DashboardIcon sx={{ mr: sidebarExpanded ? 2 : 0, color: 'white' }} />
          {sidebarExpanded && (
            <Typography variant="h6" noWrap component="div" sx={{ fontWeight: 600, color: 'white' }}>
              Cologic ERP
            </Typography>
          )}
        </Box>
      </Toolbar>
      <Divider />
      <List>
        {/* Order Capture Section */}
        <ListItem disablePadding>
          <Tooltip title={!sidebarExpanded ? "Order Capture" : ""} placement="right">
            <ListItemButton onClick={() => sidebarExpanded && handleMenuToggle('orderCapture')}>
              <ListItemIcon sx={{ minWidth: sidebarExpanded ? 56 : 'auto', justifyContent: 'center' }}>
                <ShoppingCart />
              </ListItemIcon>
              {sidebarExpanded && (
                <>
                  <ListItemText 
                    primary="Order Capture" 
                    primaryTypographyProps={{ 
                      fontWeight: 'bold' 
                    }} 
                  />
                  {menuState.orderCapture ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.orderCapture && sidebarExpanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }} 
              onClick={() => handleMenuItemClick('primary-orders')}
              selected={activeView === 'primary-orders'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <Assignment sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Primary Orders" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }} 
              onClick={() => handleMenuItemClick('secondary-orders')}
              selected={activeView === 'secondary-orders'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <Storefront sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Secondary Orders" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
          </List>
        </Collapse>

        {/* Trip Planning Section */}
        <ListItem disablePadding>
          <Tooltip title={!sidebarExpanded ? "Trip Planning" : ""} placement="right">
            <ListItemButton onClick={() => sidebarExpanded && handleMenuToggle('tripPlanning')}>
              <ListItemIcon sx={{ minWidth: sidebarExpanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Route />
              </ListItemIcon>
              {sidebarExpanded && (
                <>
                  <ListItemText 
                    primary="Trip Planning" 
                    primaryTypographyProps={{ 
                      fontWeight: 'bold' 
                    }} 
                  />
                  {menuState.tripPlanning ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.tripPlanning && sidebarExpanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.35)',
                  },
                },
              }}
              selected={activeView === 'trip-planning' || activeView === 'vehicle-assignment-new'}
              onClick={() => handleMenuItemClick('trip-planning')}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <LocalShipping sx={{ 
                  fontSize: 20,
                  color: '#87CEEB' // Light blue color
                }} />
              </ListItemIcon>
              <ListItemText 
                primary="Vehicle Assignment" 
                primaryTypographyProps={{ 
                  fontSize: '14px',
                  color: activeView === 'trip-planning' || activeView === 'vehicle-assignment-new' ? 'white' : 'rgba(255,255,255,0.9)' 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.35)',
                  },
                },
              }}
              selected={activeView === 'driver-assignment'}
              onClick={() => handleMenuItemClick('driver-assignment')}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <Assignment sx={{ 
                  fontSize: 20,
                  color: '#98FB98' // Light green color
                }} />
              </ListItemIcon>
              <ListItemText
                primary="Driver Assignment"
                primaryTypographyProps={{
                  fontSize: '14px',
                  color: activeView === 'driver-assignment' ? 'white' : 'rgba(255,255,255,0.9)'
                }}
              />
            </ListItemButton>
            <ListItemButton
              sx={{
                pl: 5,
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.35)',
                  },
                },
              }}
              selected={activeView === 'trips'}
              onClick={() => handleMenuItemClick('trips')}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <LocalShipping sx={{
                  fontSize: 20,
                  color: '#87CEEB'
                }} />
              </ListItemIcon>
              <ListItemText
                primary="Trips"
                primaryTypographyProps={{
                  fontSize: '14px',
                  color: activeView === 'trips' ? 'white' : 'rgba(255,255,255,0.9)'
                }}
              />
            </ListItemButton>
          </List>
        </Collapse>

        {/* Inventory Operations Section */}
        <ListItem disablePadding>
          <Tooltip title={!sidebarExpanded ? "Inventory Operations" : ""} placement="right">
            <ListItemButton onClick={() => sidebarExpanded && handleMenuToggle('inventoryOperations')}>
              <ListItemIcon sx={{ minWidth: sidebarExpanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Inventory2 />
              </ListItemIcon>
              {sidebarExpanded && (
                <>
                  <ListItemText 
                    primary="Inventory Operations" 
                    primaryTypographyProps={{ 
                      fontWeight: 'bold' 
                    }} 
                  />
                  {menuState.inventoryOperations ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.inventoryOperations && sidebarExpanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }}
              onClick={() => handleMenuItemClick('warehouse-loadout')}
              selected={activeView === 'warehouse-loadout'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <Inventory2 sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Loadout" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }}
              onClick={() => handleMenuItemClick('inward-stock')}
              selected={activeView === 'inward-stock'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <LocalShipping sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Inward Stock" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }}
              onClick={() => handleMenuItemClick('settle-routes')}
              selected={activeView === 'settle-routes'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <Route sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Settle Routes" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
          </List>
        </Collapse>

        {/* Contract Management Section */}
        <ListItem disablePadding>
          <Tooltip title={!sidebarExpanded ? "Contract Management" : ""} placement="right">
            <ListItemButton onClick={() => handleMenuItemClick('contracts')}>
              <ListItemIcon sx={{ minWidth: sidebarExpanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Description />
              </ListItemIcon>
              {sidebarExpanded && (
                <ListItemText 
                  primary="Contract Management" 
                  primaryTypographyProps={{ 
                    fontWeight: 'bold' 
                  }} 
                />
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>

        {/* Admin Operations Section */}
        <ListItem disablePadding>
          <Tooltip title={!sidebarExpanded ? "Admin Operations" : ""} placement="right">
            <ListItemButton onClick={() => sidebarExpanded && handleMenuToggle('adminOperations')}>
              <ListItemIcon sx={{ minWidth: sidebarExpanded ? 56 : 'auto', justifyContent: 'center' }}>
                <AdminPanelSettings />
              </ListItemIcon>
              {sidebarExpanded && (
                <>
                  <ListItemText 
                    primary="Admin Operations" 
                    primaryTypographyProps={{ 
                      fontWeight: 'bold' 
                    }} 
                  />
                  {menuState.adminOperations ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.adminOperations && sidebarExpanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
              }}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <Business sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Brands" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }}
              onClick={() => handleMenuItemClick('stores-management')}
              selected={activeView === 'stores-management'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <AccountTree sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Distribution Network" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }}
              onClick={() => handleMenuItemClick('user-management')}
              selected={activeView === 'user-management'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <People sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Users" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
            <ListItemButton 
              sx={{ 
                pl: 5, 
                backgroundColor: 'rgba(255,255,255,0.05)',
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.15)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.25)',
                  borderLeft: '3px solid white',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.3)',
                  },
                },
              }} 
              onClick={() => handleMenuItemClick('sync-from-live')}
              selected={activeView === 'sync-from-live'}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <CloudSync sx={{ fontSize: 20 }} />
              </ListItemIcon>
              <ListItemText 
                primary="Sync from Live" 
                primaryTypographyProps={{ 
                  variant: 'body2', 
                  sx: { 
                    fontSize: '0.875rem', 
                    fontWeight: 400, 
                    fontStyle: 'italic',
                    color: '#FFD700' // Yellow color
                  } 
                }} 
              />
            </ListItemButton>
          </List>
        </Collapse>
      </List>
    </div>
  );

  return (
    <Box sx={{ display: 'flex' }}>
      <AppBar
        position="fixed"
        sx={{
          width: { md: `calc(100% - ${currentDrawerWidth}px)` },
          ml: { md: `${currentDrawerWidth}px` },
          transition: theme.transitions.create(['width', 'margin'], {
            easing: theme.transitions.easing.sharp,
            duration: theme.transitions.duration.standard,
          }),
        }}
      >
        <Toolbar sx={{ minHeight: '64px !important' }}>
          <IconButton
            color="inherit"
            aria-label="open drawer"
            edge="start"
            onClick={handleDrawerToggle}
            sx={{ mr: 2, display: { md: 'none' } }}
          >
            <MenuIcon />
          </IconButton>
          <Box sx={{ display: 'flex', alignItems: 'center', flexGrow: 1 }}>
            <DashboardIcon sx={{ mr: 1, color: 'primary.main' }} />
            <Typography variant="h6" noWrap component="div" sx={{ fontWeight: 600 }}>
              Cologic ERP
            </Typography>
          </Box>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
            <Button
              variant="contained"
              size="small"
              startIcon={<AutoAwesome />}
              onClick={() => setAssistantOpen(true)}
              sx={{ textTransform: 'none' }}
            >
              Ask CoLo
            </Button>
            <Typography variant="body2" sx={{ color: 'text.secondary', display: { xs: 'none', sm: 'block' } }}>
              {user.full_name || user.login_email_id}
            </Typography>
            <Button 
              variant="outlined" 
              size="small"
              startIcon={<Logout />}
              onClick={onLogout}
              sx={{ 
                borderColor: 'grey.300',
                color: 'text.secondary',
                '&:hover': {
                  borderColor: 'error.main',
                  color: 'error.main',
                }
              }}
            >
              Logout
            </Button>
          </Box>
        </Toolbar>
      </AppBar>
      <Box
        component="nav"
        sx={{ width: { md: currentDrawerWidth }, flexShrink: { md: 0 } }}
        aria-label="mailbox folders"
        onMouseEnter={handleSidebarEnter}
        onMouseLeave={handleSidebarLeave}
      >
        <Drawer
          variant="temporary"
          open={mobileOpen}
          onClose={handleDrawerToggle}
          ModalProps={{
            keepMounted: true, // Better open performance on mobile.
          }}
          sx={{
            display: { xs: 'block', md: 'none' },
            '& .MuiDrawer-paper': { 
              boxSizing: 'border-box', 
              width: drawerWidth,
              backgroundImage: `linear-gradient(rgba(0,0,0,0.6), rgba(0,0,0,0.6)), url('/assets/sidebar-bg.png')`,
              backgroundSize: 'cover',
              backgroundRepeat: 'no-repeat',
              backgroundPosition: 'center',
              color: 'white',
              '& .MuiListItemIcon-root': {
                color: 'white',
              },
            },
          }}
        >
          {drawer}
        </Drawer>
        <Drawer
          variant="permanent"
          sx={{
            display: { xs: 'none', md: 'block' },
            '& .MuiDrawer-paper': { 
              boxSizing: 'border-box', 
              width: currentDrawerWidth,
              transition: theme.transitions.create('width', {
                easing: theme.transitions.easing.sharp,
                duration: theme.transitions.duration.standard,
              }),
              overflowX: 'hidden',
              backgroundImage: `linear-gradient(rgba(0,0,0,0.6), rgba(0,0,0,0.6)), url('/assets/sidebar-bg.png')`,
              backgroundSize: 'cover',
              backgroundRepeat: 'no-repeat',
              backgroundPosition: 'center',
              color: 'white',
              '& .MuiListItemIcon-root': {
                color: 'white',
              },
              '& .MuiListItemButton-root': {
                '&:hover': {
                  backgroundColor: 'rgba(255,255,255,0.1)',
                },
                '&.Mui-selected': {
                  backgroundColor: 'rgba(255,255,255,0.2)',
                  '&:hover': {
                    backgroundColor: 'rgba(255,255,255,0.25)',
                  },
                },
              },
            },
          }}
          open
        >
          {drawer}
        </Drawer>
      </Box>
      <Box
        component="main"
        sx={{
          flexGrow: 1,
          p: 3,
          width: { md: `calc(100% - ${currentDrawerWidth}px)` },
          transition: theme.transitions.create(['width', 'margin'], {
            easing: theme.transitions.easing.sharp,
            duration: theme.transitions.duration.standard,
          }),
        }}
      >
        <Toolbar />
        {renderContent()}
      </Box>
      <AssistantPanel open={assistantOpen} onClose={() => setAssistantOpen(false)} />
    </Box>
  );
};

export default Dashboard;