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
  Stack
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Refresh as RefreshIcon,
  Search as SearchIcon,
} from '@mui/icons-material';

import { beatManagementService } from '../../services/beatManagementService';

const UserManagement: React.FC = () => {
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
  
  // Modal states
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<any>(null);
  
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
  
  // Initial data load
  useEffect(() => {
    loadCitiesDropdown();
    loadUsers();
  }, [loadUsers, loadCitiesDropdown]);
  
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
  
  return (
    <Box sx={{ p: 3 }}>
      {/* Header */}
      <Stack direction="row" justifyContent="space-between" alignItems="center" mb={3}>
        <Box>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 600, color: 'text.primary' }}>
            User Management
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
            Manage users, drivers, and staff members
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
        <Box sx={{ p: 3 }}>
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
        </Box>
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
    </Box>
  );
};

export default UserManagement;
