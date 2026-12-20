import React, { useEffect, useMemo, useState } from 'react';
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
  CloudSync,
  AutoAwesome,
  LocationCity,
  MenuBook,
  Handshake,
  Moving,
  RequestQuote,
  ViewKanban,
  FactCheck,
  ReceiptLong,
  Insights,
  Tune,
  Payments, MoveToInbox, QueryStats,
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
import CitiesWarehousesPage from '../admin/pricebook/CitiesWarehousesPage';
import DistributionWarehousesPage from '../admin/pricebook/DistributionWarehousesPage';
import VehiclesPage from '../admin/pricebook/VehiclesPage';
import AgreementsPage from '../admin/pricebook/AgreementsPage';
import PriceBookPage from '../admin/pricebook/PriceBookPage';
import PartiesPage from '../admin/pricebook/PartiesPage';
import WarehouseLoadoutPage from '../warehouse/WarehouseLoadoutPage';
import SyncFromLive from '../admin/SyncFromLive';
import UserManagement from '../admin/UserManagement';
import InwardStock from '../inventory/InwardStock';
import StoresManagement from '../stores/StoresManagement';
import QuotesPage from '../transport/QuotesPage';
import TripBoardPage from '../transport/TripBoardPage';
import RateApprovalsPage from '../transport/RateApprovalsPage';
import TransportBillingPage from '../transport/TransportBillingPage';
import SalesDashboardPage from '../transport/SalesDashboardPage';
import TransportSettingsPage from '../transport/TransportSettingsPage';
import BillingTransactionsPage from '../billing/BillingTransactionsPage';
import MovementsPage from '../billing/MovementsPage';
import RevenuePage from '../billing/RevenuePage';
import UsagePage from '../billing/UsagePage';
import InvoicesPage from '../billing/InvoicesPage';
import AccountsPage from '../billing/AccountsPage';
import VendorBillsPage from '../billing/VendorBillsPage';
import VendorAccountsPage from '../billing/VendorAccountsPage';

const drawerWidth = 280;
const collapsedDrawerWidth = 72;

/** Admin Operations menu: the price book form's tabs (rebuilt in CoLo) plus stores, users and sync. */
const ADMIN_ITEMS: { view: string; label: string; Icon: React.ElementType }[] = [
  { view: 'admin-customers', label: 'Customers & Vendors', Icon: Business },
  { view: 'admin-cities', label: 'Cities & Warehouses', Icon: LocationCity },
  { view: 'admin-pricebook', label: 'Price Book', Icon: MenuBook },
  { view: 'admin-agreements', label: 'Agmt & Contracts', Icon: Handshake },
  { view: 'admin-vehicles', label: 'Vehicles', Icon: LocalShipping },
  { view: 'stores-management', label: 'Distribution – Stores', Icon: AccountTree },
  { view: 'distribution-warehouses', label: 'Distribution – Warehouses', Icon: Warehouse },
  { view: 'user-management', label: 'Users', Icon: People },
  { view: 'sync-from-live', label: 'Sync from Live', Icon: CloudSync },
];

/** Transport menu: point-to-point trucks for customers, quote -> trip -> bill (backend/transport_api.py). Separate from
 * Trip Planning, which plans multi-drop distribution trips for secondary orders. */
const TRANSPORT_ITEMS: { view: string; label: string; Icon: React.ElementType }[] = [
  { view: 'transport-dashboard', label: 'Sales Dashboard', Icon: Insights },
  { view: 'transport-quotes', label: 'Quotes', Icon: RequestQuote },
  { view: 'transport-trips', label: 'Trip Board', Icon: ViewKanban },
  { view: 'transport-approvals', label: 'Rate Approvals', Icon: FactCheck },
  { view: 'transport-billing', label: 'Transport Billing', Icon: ReceiptLong },
  { view: 'transport-settings', label: 'Transport Settings', Icon: Tune },
];
// Billing stage 1: transaction records (contract months, trips, storage), inward / outward, revenue (backend/billing_api.py)
const BILLING_ITEMS: { view: string; label: string; Icon: React.ElementType }[] = [
  { view: 'billing-usage', label: 'Usage', Icon: Payments },          // contracting v2 (044)
  { view: 'billing-invoices', label: 'Invoices', Icon: ReceiptLong },  // v2 (045)
  { view: 'billing-accounts', label: 'Customer accounts', Icon: QueryStats },
  { view: 'billing-vendor-bills', label: 'Vendor bills', Icon: ReceiptLong },   // v2 (046)
  { view: 'billing-vendor-accounts', label: 'Vendor accounts', Icon: QueryStats },
  { view: 'billing-revenue', label: 'Revenue Dashboard', Icon: QueryStats },
  { view: 'billing-transactions', label: 'Transactions', Icon: Payments },
  { view: 'billing-movements', label: 'Inward / Outward', Icon: MoveToInbox },
];


interface DashboardProps {
  user: User;
  onLogout: () => void;
}

type MenuState = {
  orderCapture: boolean;
  tripPlanning: boolean;
  transport: boolean;
  billing: boolean;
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
  // the open screen is in the address (#trips, #admin-agreements …) so it survives a reload and can be linked
  const [activeView, setActiveViewState] = useState(() => window.location.hash.replace(/^#/, '') || 'secondary-orders');
  const setActiveView = (view: string) => {
    setActiveViewState(view);
    if (window.location.hash.replace(/^#/, '') !== view) window.history.replaceState(null, '', '#' + view);
  };
  useEffect(() => {
    const onHash = () => setActiveViewState(window.location.hash.replace(/^#/, '') || 'secondary-orders');
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const [menuState, setMenuState] = useState<MenuState>({
    orderCapture: true,
    tripPlanning: false,
    transport: window.location.hash.startsWith('#transport-'),
    billing: window.location.hash.startsWith('#billing-'),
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
    switch (activeView.split(':')[0]) {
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
      case 'transport-dashboard':
        return <Box sx={{ p: 3 }}><SalesDashboardPage /></Box>;
      case 'transport-quotes':
        return <Box sx={{ p: 3 }}><QuotesPage /></Box>;
      case 'transport-trips':
        return <Box sx={{ p: 3 }}><TripBoardPage /></Box>;
      case 'transport-approvals':
        return <Box sx={{ p: 3 }}><RateApprovalsPage /></Box>;
      case 'transport-billing':
        return <Box sx={{ p: 3 }}><TransportBillingPage /></Box>;
      case 'transport-settings':
        return <Box sx={{ p: 3 }}><TransportSettingsPage /></Box>;
      case 'billing-invoices':
        return <Box sx={{ p: 3 }}><InvoicesPage /></Box>;
      case 'billing-vendor-bills':
        return <Box sx={{ p: 3 }}><VendorBillsPage /></Box>;
      case 'billing-vendor-accounts':
        return <Box sx={{ p: 3 }}><VendorAccountsPage /></Box>;
      case 'billing-accounts':
        return <Box sx={{ p: 3 }}><AccountsPage /></Box>;
      case 'billing-usage':
        return <Box sx={{ p: 3 }}><UsagePage /></Box>;
      case 'billing-revenue':
        return <Box sx={{ p: 3 }}><RevenuePage /></Box>;
      case 'billing-transactions':
        return <Box sx={{ p: 3 }}><BillingTransactionsPage /></Box>;
      case 'billing-movements':
        return <Box sx={{ p: 3 }}><MovementsPage /></Box>;
      case 'admin-customers':
        return <Box sx={{ p: 3 }}><PartiesPage /></Box>;
      case 'admin-pricebook':
        return <Box sx={{ p: 3 }}><PriceBookPage /></Box>;
      case 'admin-agreements':
        return <Box sx={{ p: 3 }}><AgreementsPage /></Box>;
      case 'admin-vehicles':
        return <Box sx={{ p: 3 }}><VehiclesPage /></Box>;
      case 'admin-cities':
        return <Box sx={{ p: 3 }}><CitiesWarehousesPage /></Box>;
      case 'stores-management':
        return <StoresManagement />;
      case 'distribution-warehouses':
        return <Box sx={{ p: 3 }}><DistributionWarehousesPage /></Box>;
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

  // The open screen is built only when the screen changes, not when the sidebar opens or closes on hover
  // (re-rendering a big screen such as Agreements froze the page for ~0.8 s on every hover).
  const content = useMemo(() => renderContent(), [activeView]); // eslint-disable-line react-hooks/exhaustive-deps

  // The narrow-window menu (☰) is always shown in full; the wide sidebar only while hovered
  const expanded = sidebarExpanded || mobileOpen;
  const drawer = (
    <div>
      <Toolbar sx={{ backgroundColor: 'rgba(255,255,255,0.1)', minHeight: '64px !important' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', width: '100%', justifyContent: expanded ? 'flex-start' : 'center' }}>
          <DashboardIcon sx={{ mr: expanded ? 2 : 0, color: 'white' }} />
          {expanded && (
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
          <Tooltip title={!expanded ? "Order Capture" : ""} placement="right">
            <ListItemButton onClick={() => expanded && handleMenuToggle('orderCapture')}>
              <ListItemIcon sx={{ minWidth: expanded ? 56 : 'auto', justifyContent: 'center' }}>
                <ShoppingCart />
              </ListItemIcon>
              {expanded && (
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
        <Collapse in={menuState.orderCapture && expanded} timeout="auto" unmountOnExit>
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
          <Tooltip title={!expanded ? "Trip Planning" : ""} placement="right">
            <ListItemButton onClick={() => expanded && handleMenuToggle('tripPlanning')}>
              <ListItemIcon sx={{ minWidth: expanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Route />
              </ListItemIcon>
              {expanded && (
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
        <Collapse in={menuState.tripPlanning && expanded} timeout="auto" unmountOnExit>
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

        {/* Transport Section (customers' point-to-point trucks: quote -> trip -> bill) */}
        <ListItem disablePadding>
          <Tooltip title={!expanded ? "Transport" : ""} placement="right">
            <ListItemButton onClick={() => expanded && handleMenuToggle('transport')}>
              <ListItemIcon sx={{ minWidth: expanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Moving />
              </ListItemIcon>
              {expanded && (
                <>
                  <ListItemText primary="Transport" primaryTypographyProps={{ fontWeight: 'bold' }} />
                  {menuState.transport ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.transport && expanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            {TRANSPORT_ITEMS.map(({ view, label, Icon }) => (
              <ListItemButton
                key={view}
                sx={{
                  pl: 5,
                  backgroundColor: 'rgba(255,255,255,0.05)',
                  '&:hover': { backgroundColor: 'rgba(255,255,255,0.15)' },
                  '&.Mui-selected': {
                    backgroundColor: 'rgba(255,255,255,0.25)',
                    borderLeft: '3px solid white',
                    '&:hover': { backgroundColor: 'rgba(255,255,255,0.3)' },
                  },
                }}
                onClick={() => handleMenuItemClick(view)}
                selected={activeView.split(':')[0] === view}
              >
                <ListItemIcon sx={{ minWidth: 40 }}>
                  <Icon sx={{ fontSize: 20, color: '#FFB74D' }} />
                </ListItemIcon>
                <ListItemText primary={label} primaryTypographyProps={{ fontSize: '14px', color: activeView === view ? 'white' : 'rgba(255,255,255,0.9)' }} />
              </ListItemButton>
            ))}
          </List>
        </Collapse>

        {/* Billing Section (transaction records, inward / outward, revenue) */}
        <ListItem disablePadding>
          <Tooltip title={!expanded ? "Billing" : ""} placement="right">
            <ListItemButton onClick={() => expanded && handleMenuToggle('billing')}>
              <ListItemIcon sx={{ minWidth: expanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Payments />
              </ListItemIcon>
              {expanded && (
                <>
                  <ListItemText primary="Billing" primaryTypographyProps={{ fontWeight: 'bold' }} />
                  {menuState.billing ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.billing && expanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            {BILLING_ITEMS.map(({ view, label, Icon }) => (
              <ListItemButton
                key={view}
                sx={{
                  pl: 5,
                  backgroundColor: 'rgba(255,255,255,0.05)',
                  '&:hover': { backgroundColor: 'rgba(255,255,255,0.15)' },
                  '&.Mui-selected': {
                    backgroundColor: 'rgba(255,255,255,0.25)',
                    borderLeft: '3px solid white',
                    '&:hover': { backgroundColor: 'rgba(255,255,255,0.3)' },
                  },
                }}
                onClick={() => handleMenuItemClick(view)}
                selected={activeView.split(':')[0] === view}
              >
                <ListItemIcon sx={{ minWidth: 40 }}>
                  <Icon sx={{ fontSize: 20, color: '#81C784' }} />
                </ListItemIcon>
                <ListItemText primary={label} primaryTypographyProps={{ fontSize: '14px', color: activeView === view ? 'white' : 'rgba(255,255,255,0.9)' }} />
              </ListItemButton>
            ))}
          </List>
        </Collapse>

        {/* Inventory Operations Section */}
        <ListItem disablePadding>
          <Tooltip title={!expanded ? "Inventory Operations" : ""} placement="right">
            <ListItemButton onClick={() => expanded && handleMenuToggle('inventoryOperations')}>
              <ListItemIcon sx={{ minWidth: expanded ? 56 : 'auto', justifyContent: 'center' }}>
                <Inventory2 />
              </ListItemIcon>
              {expanded && (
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
        <Collapse in={menuState.inventoryOperations && expanded} timeout="auto" unmountOnExit>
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

        {/* Admin Operations Section (the price book form's tabs live here now) */}
        <ListItem disablePadding>
          <Tooltip title={!expanded ? "Admin Operations" : ""} placement="right">
            <ListItemButton onClick={() => expanded && handleMenuToggle('adminOperations')}>
              <ListItemIcon sx={{ minWidth: expanded ? 56 : 'auto', justifyContent: 'center' }}>
                <AdminPanelSettings />
              </ListItemIcon>
              {expanded && (
                <>
                  <ListItemText primary="Admin Operations" primaryTypographyProps={{ fontWeight: 'bold' }} />
                  {menuState.adminOperations ? <ExpandLess /> : <ExpandMore />}
                </>
              )}
            </ListItemButton>
          </Tooltip>
        </ListItem>
        <Collapse in={menuState.adminOperations && expanded} timeout="auto" unmountOnExit>
          <List component="div" disablePadding>
            {ADMIN_ITEMS.map(({ view, label, Icon }) => (
              <ListItemButton
                key={view}
                sx={{
                  pl: 5,
                  backgroundColor: 'rgba(255,255,255,0.05)',
                  '&:hover': { backgroundColor: 'rgba(255,255,255,0.15)' },
                  '&.Mui-selected': {
                    backgroundColor: 'rgba(255,255,255,0.25)',
                    borderLeft: '3px solid white',
                    '&:hover': { backgroundColor: 'rgba(255,255,255,0.3)' },
                  },
                }}
                onClick={() => handleMenuItemClick(view)}
                selected={activeView.split(':')[0] === view}
              >
                <ListItemIcon sx={{ minWidth: 40 }}>
                  <Icon sx={{ fontSize: 20 }} />
                </ListItemIcon>
                <ListItemText
                  primary={label}
                  primaryTypographyProps={{ variant: 'body2', sx: { fontSize: '0.875rem', fontWeight: 400, fontStyle: 'italic', color: '#FFD700' } }}
                />
              </ListItemButton>
            ))}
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
          // fixed width: the sidebar opens over the page, so hovering it never re-lays out the page
          width: { md: `calc(100% - ${collapsedDrawerWidth}px)` },
          ml: { md: `${collapsedDrawerWidth}px` },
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
              AiCoLo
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
        sx={{ width: { md: collapsedDrawerWidth }, flexShrink: { md: 0 } }}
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
              boxShadow: sidebarExpanded ? '4px 0 16px rgba(0,0,0,0.25)' : 'none',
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
          width: { md: `calc(100% - ${collapsedDrawerWidth}px)` },
        }}
      >
        <Toolbar />
        {content}
      </Box>
      <AssistantPanel open={assistantOpen} onClose={() => setAssistantOpen(false)} />
    </Box>
  );
};

export default Dashboard;