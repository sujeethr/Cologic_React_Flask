import React, { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Paper,
  Typography,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Button,
  Chip,
  Alert,
  CircularProgress,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  Card,
  CardContent,
  Tab,
  Tabs,
  Stack
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Refresh as RefreshIcon,
  DirectionsCar as VehicleIcon,
  Person as PersonIcon,
  Route as RouteIcon,
  ExpandMore as ExpandMoreIcon,
  Search as SearchIcon,
  Assignment as AssignmentIcon,
  Visibility as VisibilityIcon
} from '@mui/icons-material';
import { Switch, FormControlLabel } from '@mui/material';

import { beatManagementService } from '../../services/beatManagementService';
import RouteOptimizationModal from './RouteOptimizationModal';

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

function TabPanel(props: TabPanelProps) {
  const { children, value, index, ...other } = props;
  return (
    <div
      role="tabpanel"
      hidden={value !== index}
      id={`beat-tabpanel-${index}`}
      aria-labelledby={`beat-tab-${index}`}
      {...other}
    >
      {value === index && <Box sx={{ p: 3 }}>{children}</Box>}
    </div>
  );
}

const DriverAssignmentPage: React.FC = () => {
  const [tabValue, setTabValue] = useState(0);
  
  // State for users management
  const [users, setUsers] = useState<any[]>([]);
  const [usersLoading, setUsersLoading] = useState(true);
  const [usersPagination, setUsersPagination] = useState({
    page: 1,
    pages: 1,
    per_page: 25,
    total: 0
  });
  const [userFilters, setUserFilters] = useState({
    search: '',
    city: 'All'
  });
  const [availableCities, setAvailableCities] = useState<string[]>([]);
  const [citiesDropdown, setCitiesDropdown] = useState<Array<{city_id: number, city_name: string}>>([]);
  
  // State for beat assignments
  const [beats, setBeats] = useState<any[]>([]);
  const [beatsLoading, setBeatsLoading] = useState(true);
  const [beatsPagination, setBeatsPagination] = useState({
    page: 1,
    pages: 1,
    per_page: 25,
    total: 0
  });
  
  // Get tomorrow's date in YYYY-MM-DD format
  const today = new Date();
  const tomorrow = new Date(today);
  tomorrow.setDate(today.getDate() + 1);
  const tomorrowStr = tomorrow.toISOString().split('T')[0];
  const todayStr = today.toISOString().split('T')[0];
  
  const [beatFilters, setBeatFilters] = useState({
    search: '',
    status: 'All',
    city: 'All',
    dateFrom: todayStr,
    dateTo: tomorrowStr
  });
  
  // Toggle for showing unassigned vs all trips
  const [showOnlyUnassigned, setShowOnlyUnassigned] = useState(true);
  
  // Available resources for beat assignment
  const [availableDrivers, setAvailableDrivers] = useState<any[]>([]);
  const [availableTrips, setAvailableTrips] = useState<any[]>([]);
  const [selectedCity, setSelectedCity] = useState<string>('');
  
  // Modal states
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [beatModalOpen, setBeatModalOpen] = useState(false);
  const [routeModalOpen, setRouteModalOpen] = useState(false);
  const [selectedTripId, setSelectedTripId] = useState<number | null>(null);
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [currentBeat, setCurrentBeat] = useState<any>(null);
  
  // Form states
  const [userForm, setUserForm] = useState({
    name: '',
    email: '',
    role: 'driver',
    city: '',
    city_id: undefined as number | undefined,
    phone: '',
    warehouse_id: undefined as number | undefined
  });
  
  const [beatForm, setBeatForm] = useState({
    trip_id: undefined as number | undefined,
    user_id: undefined as number | undefined,
    vehicle_id: undefined as number | undefined,
    assignment_date: tomorrowStr,
    status: 'assigned',
    notes: ''
  });
  
  // Error and success states
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  
  // Load users data
  const loadUsers = useCallback(async (page = 1) => {
    try {
      setUsersLoading(true);
      setError(null);
      
      const response = await beatManagementService.getUsers({
        page,
        per_page: usersPagination.per_page,
        ...userFilters
      });
      
      setUsers(response.users);
      setUsersPagination(response.pagination);
      
      // Update available cities for filter dropdown
      if (response.filters && response.filters.cities) {
        setAvailableCities(response.filters.cities);
      }
    } catch (err: any) {
      setError(`Failed to load users: ${err.message}`);
    } finally {
      setUsersLoading(false);
    }
  }, [userFilters, usersPagination.per_page]);
  
  // Load beats data
  const loadBeats = useCallback(async (page = 1) => {
    try {
      setBeatsLoading(true);
      setError(null);
      
      const response = await beatManagementService.getBeats({
        page,
        per_page: beatsPagination.per_page,
        ...beatFilters
      });
      
      // Store all beats from backend
      setBeats(response.beats);
      setBeatsPagination(response.pagination);
    } catch (err: any) {
      setError(`Failed to load beat assignments: ${err.message}`);
    } finally {
      setBeatsLoading(false);
    }
  }, [beatFilters, beatsPagination.per_page]);
  
  // Load cities dropdown for user form
  const loadCitiesDropdown = useCallback(async () => {
    try {
      const response = await fetch('http://localhost:8000/api/v1/orders/dropdown/cities', {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('access_token')}`
        }
      });
      const data = await response.json();
      if (data.isSuccess && data.data) {
        setCitiesDropdown(data.data.map((item: any) => ({
          city_id: parseInt(item.Key),
          city_name: item.Value
        })));
      }
    } catch (err: any) {
      console.error('Failed to load cities:', err);
    }
  }, []);
  
  // Load available trips for a specific city
  const loadTripsByCity = useCallback(async (city: string) => {
    if (!city) {
      setAvailableTrips([]);
      return;
    }
    try {
      const response = await beatManagementService.getTripsByCity(city);
      // Backend returns {success: true, trips: [...]}
      setAvailableTrips((response as any).trips || []);
    } catch (err: any) {
      console.error('Failed to load trips:', err);
      setAvailableTrips([]);
    }
  }, []);

  // Load available drivers for a specific city
  const loadDriversByCity = useCallback(async (city: string) => {
    if (!city) {
      setAvailableDrivers([]);
      return;
    }
    try {
      const response = await beatManagementService.getUsers({
        city: city,
        per_page: 100  // Get all drivers for the city
      });
      // Filter only drivers and salesmen who are active
      const drivers = response.users.filter((user: any) => 
        (user.role === 'driver' || user.role === 'salesman') && user.is_active
      );
      setAvailableDrivers(drivers);
    } catch (err: any) {
      console.error('Error loading drivers:', err);
      setAvailableDrivers([]);
    }
  }, []);
  
  // Initial data load
  useEffect(() => {
    loadCitiesDropdown(); // Load cities dropdown on mount
    if (tabValue === 0) {
      loadUsers();
    } else if (tabValue === 1) {
      loadBeats();
    }
  }, [tabValue, loadUsers, loadBeats, loadCitiesDropdown]);
  
  // Handle tab change
  const handleTabChange = (event: React.SyntheticEvent, newValue: number) => {
    setTabValue(newValue);
  };
  
  // Handle user operations
  const handleUserSave = async () => {
    try {
      if (currentUser) {
        await beatManagementService.updateUser(currentUser.user_id, userForm as any);
        setSuccess('User updated successfully');
      } else {
        await beatManagementService.createUser(userForm as any);
        setSuccess('User created successfully');
      }
      
      setUserModalOpen(false);
      loadUsers();
      resetUserForm();
    } catch (err: any) {
      setError(`Failed to save user: ${err.message}`);
    }
  };
  
  const handleUserDelete = async (userId: number) => {
    if (window.confirm('Are you sure you want to deactivate this user?')) {
      try {
        await beatManagementService.deleteUser(userId);
        setSuccess('User deactivated successfully');
        loadUsers();
      } catch (err: any) {
        setError(`Failed to deactivate user: ${err.message}`);
      }
    }
  };
  
  const handleUserEdit = (user: any) => {
    setCurrentUser(user);
    setUserForm({
      name: user.name,
      email: user.email,
      role: user.role,
      city: user.city || '',
      city_id: user.city_id,
      phone: user.phone || '',
      warehouse_id: user.warehouse_id
    });
    setUserModalOpen(true);
  };
  
  const resetUserForm = () => {
    setCurrentUser(null);
    setUserForm({
      name: '',
      email: '',
      role: 'driver',
      city: '',
      city_id: undefined,
      phone: '',
      warehouse_id: undefined
    });
  };
  
  // Handle beat operations
  const handleBeatSave = async () => {
    try {
      // Validate required fields
      if (!beatForm.trip_id) {
        setError('Please select a trip');
        return;
      }
      if (!beatForm.user_id) {
        setError('Please select a driver');
        return;
      }

      // Assign driver to trip
      await beatManagementService.assignDriverToTrip(beatForm.trip_id, beatForm.user_id);
      setSuccess(currentBeat ? 'Driver assignment updated successfully' : 'Driver assigned to trip successfully');
      
      handleCloseBeatModal();
      loadBeats();
    } catch (err: any) {
      setError(`Failed to save beat assignment: ${err.message}`);
    }
  };
  
  const handleBeatDelete = async (assignmentId: number) => {
    if (window.confirm('Are you sure you want to delete this beat assignment?')) {
      try {
        await beatManagementService.deleteBeat(assignmentId);
        setSuccess('Beat assignment deleted successfully');
        loadBeats();
      } catch (err: any) {
        setError(`Failed to delete beat assignment: ${err.message}`);
      }
    }
  };
  
  const handleBeatEdit = (beat: any) => {
    setCurrentBeat(beat);
    
    // Set the city for filtering drivers
    if (beat.trip_city) {
      setSelectedCity(beat.trip_city);
      loadDriversByCity(beat.trip_city);
    }
    
    setBeatForm({
      trip_id: beat.trip_id,
      user_id: beat.assigned_driver,
      vehicle_id: beat.vehicle_id,
      assignment_date: beat.trip_date,
      status: beat.trip_status,
      notes: beat.notes || ''
    });
    setBeatModalOpen(true);
  };
  
  const resetBeatForm = () => {
    setCurrentBeat(null);
    setBeatForm({
      trip_id: undefined,
      user_id: undefined,
      vehicle_id: undefined,
      assignment_date: tomorrowStr,
      status: 'assigned',
      notes: ''
    });
  };

  const handleCloseBeatModal = () => {
    setBeatModalOpen(false);
    resetBeatForm();
    setSelectedCity('');
    setAvailableDrivers([]);
    setAvailableTrips([]);
  };

  const handleViewTrip = (tripId: number) => {
    setSelectedTripId(tripId);
    setRouteModalOpen(true);
  };

  const handleCloseRouteModal = () => {
    setRouteModalOpen(false);
    setSelectedTripId(null);
  };
  
  // Render status chip
  const renderStatusChip = (status: string) => {
    const statusConfig = {
      assigned: { color: 'primary' as const, label: 'Assigned' },
      accepted: { color: 'info' as const, label: 'Accepted' },
      in_progress: { color: 'warning' as const, label: 'In Progress' },
      completed: { color: 'success' as const, label: 'Completed' },
      cancelled: { color: 'error' as const, label: 'Cancelled' }
    };
    
    const config = statusConfig[status as keyof typeof statusConfig] || 
                  { color: 'default' as const, label: status };
    
    return <Chip color={config.color} label={config.label} size="small" />;
  };

  return (
    <Box sx={{ p: 3 }}>
      {/* Header */}
      <Stack direction="row" justifyContent="space-between" alignItems="center" mb={3}>
        <Box>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 600, color: 'text.primary' }}>
            Driver Assignment Management
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
            Manage users and beat assignments for trip planning
          </Typography>
        </Box>
      </Stack>

      {/* Alerts */}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {success && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setSuccess(null)}>
          {success}
        </Alert>
      )}

      <Paper sx={{ width: '100%', mb: 2 }}>
        {/* Tabs */}
        <Box sx={{ borderBottom: 1, borderColor: 'divider' }}>
          <Tabs value={tabValue} onChange={handleTabChange}>
            <Tab
              icon={<PersonIcon />}
              label="User Management"
              id="beat-tab-0"
              aria-controls="beat-tabpanel-0"
            />
            <Tab
              icon={<AssignmentIcon />}
              label="Beat Assignments"
              id="beat-tab-1"
              aria-controls="beat-tabpanel-1"
            />
          </Tabs>
        </Box>

        {/* User Management Tab */}
        <TabPanel value={tabValue} index={0}>
          {/* Filters */}
          <Stack direction="row" justifyContent="space-between" alignItems="center" mb={3}>
            <Stack direction="row" spacing={2} alignItems="center">
              <TextField
                size="small"
                placeholder="Search users..."
                value={userFilters.search}
                onChange={(e) => setUserFilters({...userFilters, search: e.target.value})}
                sx={{ width: 250 }}
                InputProps={{
                  startAdornment: <SearchIcon sx={{ mr: 1, color: 'text.secondary' }} />
                }}
              />
              <FormControl size="small" sx={{ minWidth: 150 }}>
                <InputLabel>City</InputLabel>
                <Select
                  value={userFilters.city}
                  label="City"
                  onChange={(e) => setUserFilters({...userFilters, city: e.target.value})}
                >
                  <MenuItem value="All">All Cities</MenuItem>
                  {availableCities.map((city) => (
                    <MenuItem key={city} value={city}>{city}</MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Stack>
            <Stack direction="row" spacing={2}>
              <Button
                variant="contained"
                startIcon={<AddIcon />}
                onClick={() => {
                  resetUserForm();
                  setUserModalOpen(true);
                }}
              >
                Add User
              </Button>
              <Button
                variant="outlined"
                startIcon={<RefreshIcon />}
                onClick={() => loadUsers()}
                disabled={usersLoading}
              >
                Refresh
              </Button>
            </Stack>
          </Stack>

          {/* Users Table */}
          {usersLoading ? (
            <Box display="flex" justifyContent="center" p={3}>
              <CircularProgress />
            </Box>
          ) : (
            <TableContainer>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableCell>Name</TableCell>
                    <TableCell>Email</TableCell>
                    <TableCell>Role</TableCell>
                    <TableCell>City</TableCell>
                    <TableCell>Phone</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {users.map((user) => (
                    <TableRow key={user.user_id}>
                      <TableCell>{user.name}</TableCell>
                      <TableCell>{user.email}</TableCell>
                      <TableCell>
                        <Chip 
                          label={user.role.replace('_', ' ')}
                          color={user.role === 'admin' ? 'secondary' : 'default'}
                          size="small"
                        />
                      </TableCell>
                      <TableCell>{user.city || '-'}</TableCell>
                      <TableCell>{user.phone || '-'}</TableCell>
                      <TableCell>
                        <Chip 
                          label={user.is_active ? 'Active' : 'Inactive'}
                          color={user.is_active ? 'success' : 'error'}
                          size="small"
                        />
                      </TableCell>
                      <TableCell>
                        <IconButton 
                          size="small" 
                          onClick={() => handleUserEdit(user)}
                          title="Edit User"
                        >
                          <EditIcon />
                        </IconButton>
                        <IconButton 
                          size="small" 
                          onClick={() => handleUserDelete(user.user_id)}
                          title="Deactivate User"
                          color="error"
                        >
                          <DeleteIcon />
                        </IconButton>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          )}
        </TabPanel>

        {/* Beat Assignments Tab */}
        <TabPanel value={tabValue} index={1}>
          {/* Filters */}
          <Stack direction="row" justifyContent="space-between" alignItems="center" mb={3}>
            <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap">
              <TextField
                size="small"
                label="From Date"
                type="date"
                value={beatFilters.dateFrom}
                onChange={(e) => setBeatFilters({...beatFilters, dateFrom: e.target.value})}
                InputLabelProps={{ shrink: true }}
                sx={{ width: 160 }}
              />
              <TextField
                size="small"
                label="To Date"
                type="date"
                value={beatFilters.dateTo}
                onChange={(e) => setBeatFilters({...beatFilters, dateTo: e.target.value})}
                InputLabelProps={{ shrink: true }}
                sx={{ width: 160 }}
              />
              <TextField
                size="small"
                placeholder="Search assignments..."
                value={beatFilters.search}
                onChange={(e) => setBeatFilters({...beatFilters, search: e.target.value})}
                sx={{ width: 200 }}
                InputProps={{
                  startAdornment: <SearchIcon sx={{ mr: 1, color: 'text.secondary' }} />
                }}
              />
              <FormControl size="small" sx={{ minWidth: 150 }}>
                <Select
                  value={beatFilters.city}
                  onChange={(e) => setBeatFilters({...beatFilters, city: e.target.value})}
                  displayEmpty
                >
                  <MenuItem value="All">All Cities</MenuItem>
                  {citiesDropdown.map((city) => (
                    <MenuItem key={city.city_id} value={city.city_name}>
                      {city.city_name}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
              <FormControl size="small" sx={{ minWidth: 180 }}>
                <Select
                  value={beatFilters.status}
                  onChange={(e) => setBeatFilters({...beatFilters, status: e.target.value})}
                  displayEmpty
                >
                  <MenuItem value="All">All Statuses</MenuItem>
                  <MenuItem value="planned">Planned</MenuItem>
                  <MenuItem value="assigned">Assigned</MenuItem>
                  <MenuItem value="on-route">On Route</MenuItem>
                  <MenuItem value="ready_for_settlement">Ready for Settlement</MenuItem>
                  <MenuItem value="settled">Settled</MenuItem>
                  <MenuItem value="cancelled">Cancelled</MenuItem>
                </Select>
              </FormControl>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                <Typography variant="body2" color="text.secondary">Unassigned Only</Typography>
                <Switch
                  checked={!showOnlyUnassigned}
                  onChange={(e) => setShowOnlyUnassigned(!e.target.checked)}
                  color="primary"
                />
                <Typography variant="body2" color="text.secondary">All Trips</Typography>
              </Box>
            </Stack>
            <Stack direction="row" spacing={2}>
              <Button
                variant="outlined"
                startIcon={<RefreshIcon />}
                onClick={() => loadBeats()}
                disabled={beatsLoading}
              >
                Refresh
              </Button>
            </Stack>
          </Stack>

          {/* Beats Table */}
          {beatsLoading ? (
            <Box display="flex" justifyContent="center" p={3}>
              <CircularProgress />
            </Box>
          ) : (
            <TableContainer>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableCell>Trip ID</TableCell>
                    <TableCell>Trip Date</TableCell>
                    <TableCell>City</TableCell>
                    <TableCell>Type</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Assigned Driver</TableCell>
                    <TableCell>Driver Phone</TableCell>
                    <TableCell>Vehicle</TableCell>
                    <TableCell>Orders</TableCell>
                    <TableCell align="center">Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(() => {
                    // Filter trips based on toggle
                    const filteredBeats = showOnlyUnassigned 
                      ? beats.filter(beat => !beat.assigned_driver)
                      : beats;
                    
                    if (filteredBeats.length === 0) {
                      return (
                        <TableRow>
                          <TableCell colSpan={10} align="center" sx={{ py: 3 }}>
                            {showOnlyUnassigned 
                              ? 'No unassigned trips found for the selected date range.'
                              : 'No trips found for the selected date range.'}
                          </TableCell>
                        </TableRow>
                      );
                    }
                    
                    return filteredBeats.map((beat: any) => {
                      const canEdit = beat.trip_status !== 'on-route' && 
                                     beat.trip_status !== 'ready_for_settlement' && 
                                     beat.trip_status !== 'settled' && 
                                     beat.trip_status !== 'cancelled';
                      return (
                        <TableRow key={beat.trip_id}>
                          <TableCell>#{beat.trip_id}</TableCell>
                          <TableCell>
                            {beat.trip_date ? new Date(beat.trip_date).toLocaleDateString() : '-'}
                          </TableCell>
                          <TableCell>{beat.trip_city || '-'}</TableCell>
                          <TableCell>{beat.trip_type || '-'}</TableCell>
                          <TableCell>
                            <Chip 
                              label={beat.trip_status || 'planned'} 
                              size="small"
                              color={
                                beat.trip_status === 'settled' ? 'success' :
                                beat.trip_status === 'on-route' ? 'primary' :
                                beat.trip_status === 'ready_for_settlement' ? 'warning' :
                                beat.trip_status === 'cancelled' ? 'error' :
                                'default'
                              }
                            />
                          </TableCell>
                          <TableCell>{beat.driver_name || 'Unassigned'}</TableCell>
                          <TableCell>{beat.driver_phone || '-'}</TableCell>
                          <TableCell>{beat.trip_vehicle_id || 'No Vehicle'}</TableCell>
                          <TableCell>{beat.orders_count || 0}</TableCell>
                          <TableCell align="center">
                            <Stack direction="row" spacing={1} justifyContent="center">
                              {canEdit && (
                                <IconButton 
                                  size="small" 
                                  color="primary"
                                  onClick={() => handleBeatEdit(beat)}
                                  title="Edit assignment"
                                >
                                  <EditIcon fontSize="small" />
                                </IconButton>
                              )}
                              <IconButton 
                                size="small" 
                                color="info"
                                onClick={() => handleViewTrip(beat.trip_id)}
                                title="View route"
                              >
                                <VisibilityIcon fontSize="small" />
                              </IconButton>
                            </Stack>
                          </TableCell>
                        </TableRow>
                      );
                    });
                  })()}
                </TableBody>
              </Table>
            </TableContainer>
          )}
        </TabPanel>
      </Paper>

      {/* User Modal */}
      <Dialog open={userModalOpen} onClose={() => setUserModalOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>
          {currentUser ? 'Edit User' : 'Create New User'}
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField
              fullWidth
              label="Name"
              value={userForm.name}
              onChange={(e) => setUserForm({...userForm, name: e.target.value})}
              required
            />
            <TextField
              fullWidth
              label="Email"
              type="email"
              value={userForm.email}
              onChange={(e) => setUserForm({...userForm, email: e.target.value})}
              required
              disabled={!!currentUser}
            />
            <FormControl fullWidth required>
              <InputLabel>Role</InputLabel>
              <Select
                value={userForm.role}
                label="Role"
                onChange={(e) => setUserForm({...userForm, role: e.target.value})}
              >
                <MenuItem value="admin">Admin</MenuItem>
                <MenuItem value="warehouse_manager">Warehouse Manager</MenuItem>
                <MenuItem value="driver">Driver</MenuItem>
                <MenuItem value="salesman">Salesman</MenuItem>
              </Select>
            </FormControl>
            <FormControl fullWidth>
              <InputLabel>City</InputLabel>
              <Select
                value={userForm.city_id || ''}
                label="City"
                onChange={(e) => {
                  const selectedCityId = e.target.value as number;
                  const selectedCity = citiesDropdown.find(c => c.city_id === selectedCityId);
                  setUserForm({
                    ...userForm, 
                    city_id: selectedCityId,
                    city: selectedCity?.city_name || ''
                  });
                }}
              >
                <MenuItem value="">
                  <em>Select a city</em>
                </MenuItem>
                {citiesDropdown.map((city) => (
                  <MenuItem key={city.city_id} value={city.city_id}>
                    {city.city_name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <TextField
              fullWidth
              label="Phone"
              value={userForm.phone}
              onChange={(e) => setUserForm({...userForm, phone: e.target.value})}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setUserModalOpen(false)}>Cancel</Button>
          <Button onClick={handleUserSave} variant="contained">
            {currentUser ? 'Update' : 'Create'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Beat Assignment Modal */}
      <Dialog open={beatModalOpen} onClose={handleCloseBeatModal} maxWidth="sm" fullWidth>
        <DialogTitle>
          {currentBeat ? 'Edit Trip Assignment' : 'Assign Driver to Trip'}
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {/* City - Read-only if editing */}
            {currentBeat ? (
              <TextField
                fullWidth
                label="City"
                value={currentBeat.trip_city || ''}
                InputProps={{ readOnly: true }}
                disabled
              />
            ) : (
              <FormControl fullWidth required>
                <InputLabel>City</InputLabel>
                <Select
                  value={selectedCity}
                  label="City"
                  onChange={(e) => {
                    const city = e.target.value;
                    setSelectedCity(city);
                    loadDriversByCity(city);
                    loadTripsByCity(city);
                    setBeatForm({...beatForm, user_id: undefined, trip_id: undefined});
                  }}
                >
                  <MenuItem value="">
                    <em>Select a city</em>
                  </MenuItem>
                  {citiesDropdown.map((city) => (
                    <MenuItem key={city.city_id} value={city.city_name}>
                      {city.city_name}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}

            {/* Trip - Read-only if editing */}
            {currentBeat ? (
              <TextField
                fullWidth
                label="Trip"
                value={`Trip #${currentBeat.trip_id} - ${currentBeat.trip_date ? new Date(currentBeat.trip_date).toLocaleDateString() : ''}`}
                InputProps={{ readOnly: true }}
                disabled
              />
            ) : (
              <FormControl fullWidth required disabled={!selectedCity}>
                <InputLabel>Trip</InputLabel>
                <Select
                  value={beatForm.trip_id || ''}
                  label="Trip"
                  onChange={(e) => setBeatForm({...beatForm, trip_id: Number(e.target.value)})}
                >
                  {!selectedCity && (
                    <MenuItem value="">
                      <em>Please select a city first</em>
                    </MenuItem>
                  )}
                  {selectedCity && availableTrips.length === 0 && (
                    <MenuItem value="">
                      <em>No trips available in this city</em>
                    </MenuItem>
                  )}
                  {availableTrips.map((trip: any) => (
                    <MenuItem key={trip.trip_id} value={trip.trip_id}>
                      Trip #{trip.trip_id} - {trip.trip_date} 
                      {trip.assigned_driver && ' (Already assigned)'}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}

            {/* Vehicle - Read-only, shows vehicle assigned to trip */}
            {currentBeat && (
              <TextField
                fullWidth
                label="Vehicle"
                value={currentBeat.trip_vehicle_id || 'No vehicle assigned'}
                InputProps={{ readOnly: true }}
                disabled
              />
            )}

            {/* Driver - Editable */}
            <FormControl fullWidth required disabled={!selectedCity && !currentBeat}>
              <InputLabel>Driver *</InputLabel>
              <Select
                value={beatForm.user_id || ''}
                label="Driver *"
                onChange={(e) => setBeatForm({...beatForm, user_id: Number(e.target.value)})}
              >
                {!selectedCity && !currentBeat && (
                  <MenuItem value="">
                    <em>Please select a city first</em>
                  </MenuItem>
                )}
                {(selectedCity || currentBeat) && availableDrivers.length === 0 && (
                  <MenuItem value="">
                    <em>No active drivers in this city</em>
                  </MenuItem>
                )}
                {availableDrivers.map((user: any) => (
                  <MenuItem key={user.user_id} value={user.user_id}>
                    {user.name} ({user.role}) {user.phone && `- ${user.phone}`}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={handleCloseBeatModal}>Cancel</Button>
          <Button onClick={handleBeatSave} variant="contained">
            {currentBeat ? 'Update Assignment' : 'Assign Driver'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Route Optimization Modal */}
      <RouteOptimizationModal
        open={routeModalOpen}
        tripId={selectedTripId}
        onClose={handleCloseRouteModal}
      />
    </Box>
  );
};

export default DriverAssignmentPage;