import React, { useState } from 'react';
import {
  Box,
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
} from '@mui/icons-material';
import { User } from '../../types/auth';
import SecondaryOrders from '../orders/SecondaryOrders';

const drawerWidth = 280;

interface DashboardProps {
  user: User;
  onLogout: () => void;
}

type MenuState = {
  orderCapture: boolean;
  tripPlanning: boolean;
  inventoryOperations: boolean;
  adminOperations: boolean;
};

const Dashboard: React.FC<DashboardProps> = ({ user, onLogout }) => {
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('md'));
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeView, setActiveView] = useState('secondary-orders');
  const [menuState, setMenuState] = useState<MenuState>({
    orderCapture: true,
    tripPlanning: false,
    inventoryOperations: false,
    adminOperations: false,
  });

  const handleDrawerToggle = () => {
    setMobileOpen(!mobileOpen);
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

  const renderContent = () => {
    switch (activeView) {
      case 'secondary-orders':
        return <SecondaryOrders />;
      case 'primary-orders':
        return (
          <Box sx={{ p: 3 }}>
            <Typography variant="h4">Primary Orders</Typography>
            <Typography>Coming soon...</Typography>
          </Box>
        );
      case 'warehouse-orders':
        return (
          <Box sx={{ p: 3 }}>
            <Typography variant="h4">Warehouse Orders</Typography>
            <Typography>Coming soon...</Typography>
          </Box>
        );
      default:
        return (
          <Box sx={{ p: 3 }}>
            <Typography variant="h4">Dashboard</Typography>
            <Typography>Select an option from the menu</Typography>
          </Box>
        );
    }
  };

  const drawer = (
    <div>
      <Toolbar sx={{ backgroundColor: 'rgba(255,255,255,0.1)', minHeight: '64px !important' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', width: '100%' }}>
          <DashboardIcon sx={{ mr: 2, color: 'white' }} />
          <Typography variant="h6" noWrap component="div" sx={{ fontWeight: 600, color: 'white' }}>
            Cologic ERP
          </Typography>
        </Box>
      </Toolbar>
      <Divider />
      <List>
        {/* Order Capture Section */}
        <ListItem disablePadding>
          <ListItemButton onClick={() => handleMenuToggle('orderCapture')}>
            <ListItemIcon>
              <ShoppingCart />
            </ListItemIcon>
            <ListItemText primary="Order Capture" />
            {menuState.orderCapture ? <ExpandLess /> : <ExpandMore />}
          </ListItemButton>
        </ListItem>
        <Collapse in={menuState.orderCapture} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton 
              sx={{ pl: 4 }} 
              onClick={() => handleMenuItemClick('primary-orders')}
              selected={activeView === 'primary-orders'}
            >
              <ListItemIcon>
                <Assignment />
              </ListItemIcon>
              <ListItemText primary="Primary Orders" />
            </ListItemButton>
            <ListItemButton 
              sx={{ pl: 4 }} 
              onClick={() => handleMenuItemClick('secondary-orders')}
              selected={activeView === 'secondary-orders'}
            >
              <ListItemIcon>
                <Storefront />
              </ListItemIcon>
              <ListItemText primary="Secondary Orders" />
            </ListItemButton>
            <ListItemButton 
              sx={{ pl: 4 }} 
              onClick={() => handleMenuItemClick('warehouse-orders')}
              selected={activeView === 'warehouse-orders'}
            >
              <ListItemIcon>
                <Warehouse />
              </ListItemIcon>
              <ListItemText primary="Warehouse Orders" />
            </ListItemButton>
          </List>
        </Collapse>

        {/* Trip Planning Section */}
        <ListItem disablePadding>
          <ListItemButton onClick={() => handleMenuToggle('tripPlanning')}>
            <ListItemIcon>
              <Route />
            </ListItemIcon>
            <ListItemText primary="Trip Planning" />
            {menuState.tripPlanning ? <ExpandLess /> : <ExpandMore />}
          </ListItemButton>
        </ListItem>
        <Collapse in={menuState.tripPlanning} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton sx={{ pl: 4 }}>
              <ListItemIcon>
                <LocalShipping />
              </ListItemIcon>
              <ListItemText primary="Route Planning" />
            </ListItemButton>
          </List>
        </Collapse>

        {/* Inventory Operations Section */}
        <ListItem disablePadding>
          <ListItemButton onClick={() => handleMenuToggle('inventoryOperations')}>
            <ListItemIcon>
              <Inventory2 />
            </ListItemIcon>
            <ListItemText primary="Inventory Operations" />
            {menuState.inventoryOperations ? <ExpandLess /> : <ExpandMore />}
          </ListItemButton>
        </ListItem>
        <Collapse in={menuState.inventoryOperations} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton sx={{ pl: 4 }}>
              <ListItemIcon>
                <Inventory2 />
              </ListItemIcon>
              <ListItemText primary="Stock Management" />
            </ListItemButton>
          </List>
        </Collapse>

        {/* Admin Operations Section */}
        <ListItem disablePadding>
          <ListItemButton onClick={() => handleMenuToggle('adminOperations')}>
            <ListItemIcon>
              <AdminPanelSettings />
            </ListItemIcon>
            <ListItemText primary="Admin Operations" />
            {menuState.adminOperations ? <ExpandLess /> : <ExpandMore />}
          </ListItemButton>
        </ListItem>
        <Collapse in={menuState.adminOperations} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            <ListItemButton sx={{ pl: 4 }}>
              <ListItemIcon>
                <Business />
              </ListItemIcon>
              <ListItemText primary="Brands" />
            </ListItemButton>
            <ListItemButton sx={{ pl: 4 }}>
              <ListItemIcon>
                <AccountTree />
              </ListItemIcon>
              <ListItemText primary="Distribution Network" />
            </ListItemButton>
            <ListItemButton sx={{ pl: 4 }}>
              <ListItemIcon>
                <People />
              </ListItemIcon>
              <ListItemText primary="Users" />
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
          width: { md: `calc(100% - ${drawerWidth}px)` },
          ml: { md: `${drawerWidth}px` },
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
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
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
        sx={{ width: { md: drawerWidth }, flexShrink: { md: 0 } }}
        aria-label="mailbox folders"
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
            '& .MuiDrawer-paper': { boxSizing: 'border-box', width: drawerWidth },
          }}
        >
          {drawer}
        </Drawer>
        <Drawer
          variant="permanent"
          sx={{
            display: { xs: 'none', md: 'block' },
            '& .MuiDrawer-paper': { boxSizing: 'border-box', width: drawerWidth },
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
          width: { md: `calc(100% - ${drawerWidth}px)` },
        }}
      >
        <Toolbar />
        {renderContent()}
      </Box>
    </Box>
  );
};

export default Dashboard;