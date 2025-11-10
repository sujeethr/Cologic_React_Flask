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
  Assignment as AssignmentIcon
} from '@mui/icons-material';

import { beatManagementService } from '../../services/beatManagementService';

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
    role: 'All',
    city: 'All',
    is_active: 'true'
  });
  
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
  
  const [beatFilters, setBeatFilters] = useState({
    search: '',
    status: 'All',
    city: 'All',
    assignment_date: tomorrowStr
  });
  
  // Available resources for beat assignment
  const [availableResources, setAvailableResources] = useState<any>({
    available_users: [],
    available_trips: [],
    available_vehicles: []
  });
  
  // Modal states
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [beatModalOpen, setBeatModalOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<any>(null);
  const [currentBeat, setCurrentBeat] = useState<any>(null);
  
  // Form states
  const [userForm, setUserForm] = useState({
    name: '',
    email: '',
    role: 'driver',
    city: '',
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
      
      setBeats(response.beats);
      setBeatsPagination(response.pagination);
    } catch (err: any) {
      setError(`Failed to load beat assignments: ${err.message}`);
    } finally {
      setBeatsLoading(false);
    }
  }, [beatFilters, beatsPagination.per_page]);
  
  // Load available resources for beat assignment
  const loadAvailableResources = useCallback(async () => {
    try {
      const response = await beatManagementService.getAvailableResources({
        assignment_date: beatFilters.assignment_date,
        city: beatFilters.city !== 'All' ? beatFilters.city : undefined
      });
      setAvailableResources(response);
    } catch (err: any) {
      console.error('Error loading available resources:', err);
    }
  }, [beatFilters.assignment_date, beatFilters.city]);
  
  // Initial data load
  useEffect(() => {
    if (tabValue === 0) {
      loadUsers();
    } else if (tabValue === 1) {
      loadBeats();
      loadAvailableResources();
    }
  }, [tabValue, loadUsers, loadBeats, loadAvailableResources]);
  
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
      phone: '',
      warehouse_id: undefined
    });
  };
  
  // Handle beat operations
  const handleBeatSave = async () => {
    try {
      if (currentBeat) {
        await beatManagementService.updateBeat(currentBeat.assignment_id, beatForm as any);
        setSuccess('Beat assignment updated successfully');
      } else {
        await beatManagementService.createBeat(beatForm as any);
        setSuccess('Beat assignment created successfully');
      }
      
      setBeatModalOpen(false);
      loadBeats();
      loadAvailableResources();
      resetBeatForm();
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
        loadAvailableResources();
      } catch (err: any) {
        setError(`Failed to delete beat assignment: ${err.message}`);
      }
    }
  };
  
  const handleBeatEdit = (beat: any) => {
    setCurrentBeat(beat);
    setBeatForm({
      trip_id: beat.trip_id,
      user_id: beat.user_id,
      vehicle_id: beat.vehicle_id,
      assignment_date: beat.assignment_date,
      status: beat.status,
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
                sx={{ width: 200 }}
                InputProps={{
                  startAdornment: <SearchIcon sx={{ mr: 1, color: 'text.secondary' }} />
                }}
              />
              <FormControl size="small" sx={{ minWidth: 120 }}>
                <InputLabel>Role</InputLabel>
                <Select
                  value={userFilters.role}
                  label="Role"
                  onChange={(e) => setUserFilters({...userFilters, role: e.target.value})}
                >
                  <MenuItem value="All">All Roles</MenuItem>
                  <MenuItem value="admin">Admin</MenuItem>
                  <MenuItem value="warehouse_manager">Warehouse Manager</MenuItem>
                  <MenuItem value="driver">Driver</MenuItem>
                  <MenuItem value="salesman">Salesman</MenuItem>
                </Select>
              </FormControl>
              <FormControl size="small" sx={{ minWidth: 120 }}>
                <InputLabel>Status</InputLabel>
                <Select
                  value={userFilters.is_active}
                  label="Status"
                  onChange={(e) => setUserFilters({...userFilters, is_active: e.target.value})}
                >
                  <MenuItem value="true">Active</MenuItem>
                  <MenuItem value="false">Inactive</MenuItem>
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
            <Stack direction="row" spacing={2} alignItems="center">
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
              <TextField
                label="Assignment Date"
                type="date"
                size="small"
                value={beatFilters.assignment_date}
                onChange={(e) => setBeatFilters({...beatFilters, assignment_date: e.target.value})}
                InputLabelProps={{ shrink: true }}
                sx={{ width: 160 }}
              />
              <FormControl size="small" sx={{ minWidth: 120 }}>
                <InputLabel>Status</InputLabel>
                <Select
                  value={beatFilters.status}
                  label="Status"
                  onChange={(e) => setBeatFilters({...beatFilters, status: e.target.value})}
                >
                  <MenuItem value="All">All Status</MenuItem>
                  <MenuItem value="assigned">Assigned</MenuItem>
                  <MenuItem value="accepted">Accepted</MenuItem>
                  <MenuItem value="in_progress">In Progress</MenuItem>
                  <MenuItem value="completed">Completed</MenuItem>
                  <MenuItem value="cancelled">Cancelled</MenuItem>
                </Select>
              </FormControl>
            </Stack>
            <Stack direction="row" spacing={2}>
              <Button
                variant="contained"
                startIcon={<AddIcon />}
                onClick={() => {
                  resetBeatForm();
                  setBeatModalOpen(true);
                }}
              >
                Create Assignment
              </Button>
              <Button
                variant="outlined"
                startIcon={<RefreshIcon />}
                onClick={() => {
                  loadBeats();
                  loadAvailableResources();
                }}
                disabled={beatsLoading}
              >
                Refresh
              </Button>
            </Stack>
          </Stack>

          {/* Available Resources Summary */}
          <Accordion sx={{ mb: 2 }}>
            <AccordionSummary expandIcon={<ExpandMoreIcon />}>
              <Typography variant="h6">
                Available Resources for {new Date(beatFilters.assignment_date).toLocaleDateString()}
              </Typography>
            </AccordionSummary>
            <AccordionDetails>
              <Stack direction="row" spacing={2}>
                <Card variant="outlined" sx={{ flex: 1 }}>
                  <CardContent>
                    <Typography variant="h6" color="primary">
                      <PersonIcon sx={{ mr: 1 }} />
                      Available Users ({availableResources.available_users.length})
                    </Typography>
                    <Box sx={{ mt: 1, maxHeight: 150, overflow: 'auto' }}>
                      {availableResources.available_users.slice(0, 5).map((user: any) => (
                        <Typography key={user.user_id} variant="body2">
                          • {user.name} ({user.role})
                        </Typography>
                      ))}
                      {availableResources.available_users.length > 5 && (
                        <Typography variant="body2" color="text.secondary">
                          ... and {availableResources.available_users.length - 5} more
                        </Typography>
                      )}
                    </Box>
                  </CardContent>
                </Card>
                <Card variant="outlined" sx={{ flex: 1 }}>
                  <CardContent>
                    <Typography variant="h6" color="primary">
                      <RouteIcon sx={{ mr: 1 }} />
                      Available Trips ({availableResources.available_trips.length})
                    </Typography>
                    <Box sx={{ mt: 1, maxHeight: 150, overflow: 'auto' }}>
                      {availableResources.available_trips.slice(0, 5).map((trip: any) => (
                        <Typography key={trip.trip_id} variant="body2">
                          • {trip.trip_city} ({trip.trip_type})
                        </Typography>
                      ))}
                      {availableResources.available_trips.length > 5 && (
                        <Typography variant="body2" color="text.secondary">
                          ... and {availableResources.available_trips.length - 5} more
                        </Typography>
                      )}
                    </Box>
                  </CardContent>
                </Card>
                <Card variant="outlined" sx={{ flex: 1 }}>
                  <CardContent>
                    <Typography variant="h6" color="primary">
                      <VehicleIcon sx={{ mr: 1 }} />
                      Available Vehicles ({availableResources.available_vehicles.length})
                    </Typography>
                    <Box sx={{ mt: 1, maxHeight: 150, overflow: 'auto' }}>
                      {availableResources.available_vehicles.slice(0, 5).map((vehicle: any) => (
                        <Typography key={vehicle.vehicleiid} variant="body2">
                          • {vehicle.vehiclename} ({vehicle.vehicleid})
                        </Typography>
                      ))}
                      {availableResources.available_vehicles.length > 5 && (
                        <Typography variant="body2" color="text.secondary">
                          ... and {availableResources.available_vehicles.length - 5} more
                        </Typography>
                      )}
                    </Box>
                  </CardContent>
                </Card>
              </Stack>
            </AccordionDetails>
          </Accordion>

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
                    <TableCell>Date</TableCell>
                    <TableCell>User</TableCell>
                    <TableCell>Trip</TableCell>
                    <TableCell>Vehicle</TableCell>
                    <TableCell>Status</TableCell>
                    <TableCell>Notes</TableCell>
                    <TableCell>Actions</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {beats.map((beat) => (
                    <TableRow key={beat.assignment_id}>
                      <TableCell>
                        {new Date(beat.assignment_date).toLocaleDateString()}
                      </TableCell>
                      <TableCell>{beat.user_name}</TableCell>
                      <TableCell>
                        {beat.trip_city} ({beat.trip_type})
                      </TableCell>
                      <TableCell>
                        {beat.vehicle_name || 'No Vehicle'}
                      </TableCell>
                      <TableCell>
                        {renderStatusChip(beat.status)}
                      </TableCell>
                      <TableCell>
                        {beat.notes ? (
                          <Box sx={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {beat.notes}
                          </Box>
                        ) : '-'}
                      </TableCell>
                      <TableCell>
                        <IconButton 
                          size="small" 
                          onClick={() => handleBeatEdit(beat)}
                          title="Edit Assignment"
                        >
                          <EditIcon />
                        </IconButton>
                        <IconButton 
                          size="small" 
                          onClick={() => handleBeatDelete(beat.assignment_id)}
                          title="Delete Assignment"
                          color="error"
                          disabled={beat.status === 'in_progress' || beat.status === 'completed'}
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
            <TextField
              fullWidth
              label="City"
              value={userForm.city}
              onChange={(e) => setUserForm({...userForm, city: e.target.value})}
            />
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
      <Dialog open={beatModalOpen} onClose={() => setBeatModalOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>
          {currentBeat ? 'Edit Beat Assignment' : 'Create New Beat Assignment'}
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <TextField
              fullWidth
              label="Assignment Date"
              type="date"
              value={beatForm.assignment_date}
              onChange={(e) => setBeatForm({...beatForm, assignment_date: e.target.value})}
              InputLabelProps={{ shrink: true }}
              required
            />
            <FormControl fullWidth required>
              <InputLabel>User</InputLabel>
              <Select
                value={beatForm.user_id || ''}
                label="User"
                onChange={(e) => setBeatForm({...beatForm, user_id: Number(e.target.value)})}
              >
                {availableResources.available_users.map((user: any) => (
                  <MenuItem key={user.user_id} value={user.user_id}>
                    {user.name} ({user.role})
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl fullWidth required>
              <InputLabel>Trip</InputLabel>
              <Select
                value={beatForm.trip_id || ''}
                label="Trip"
                onChange={(e) => setBeatForm({...beatForm, trip_id: Number(e.target.value)})}
              >
                {availableResources.available_trips.map((trip: any) => (
                  <MenuItem key={trip.trip_id} value={trip.trip_id}>
                    {trip.trip_city} ({trip.trip_type})
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl fullWidth>
              <InputLabel>Vehicle (Optional)</InputLabel>
              <Select
                value={beatForm.vehicle_id || ''}
                label="Vehicle (Optional)"
                onChange={(e) => setBeatForm({...beatForm, vehicle_id: Number(e.target.value) || undefined})}
              >
                <MenuItem value="">No Vehicle</MenuItem>
                {availableResources.available_vehicles.map((vehicle: any) => (
                  <MenuItem key={vehicle.vehicleiid} value={vehicle.vehicleiid}>
                    {vehicle.vehiclename} ({vehicle.vehicleid})
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl fullWidth>
              <InputLabel>Status</InputLabel>
              <Select
                value={beatForm.status}
                label="Status"
                onChange={(e) => setBeatForm({...beatForm, status: e.target.value})}
              >
                <MenuItem value="assigned">Assigned</MenuItem>
                <MenuItem value="accepted">Accepted</MenuItem>
                <MenuItem value="in_progress">In Progress</MenuItem>
                <MenuItem value="completed">Completed</MenuItem>
                <MenuItem value="cancelled">Cancelled</MenuItem>
              </Select>
            </FormControl>
            <TextField
              fullWidth
              label="Notes"
              multiline
              rows={3}
              value={beatForm.notes}
              onChange={(e) => setBeatForm({...beatForm, notes: e.target.value})}
              placeholder="Optional notes about this assignment..."
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setBeatModalOpen(false)}>Cancel</Button>
          <Button onClick={handleBeatSave} variant="contained">
            {currentBeat ? 'Update' : 'Create'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default DriverAssignmentPage;