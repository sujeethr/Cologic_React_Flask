import React, { useState, useEffect } from 'react';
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
  Fab,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  Avatar,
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
  LocalShipping as TruckIcon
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

interface Driver {
  user_id: number;
  name: string;
  email: string;
  phone?: string;
  city?: string;
}

const MobileBeats: React.FC = () => {
  const { currentUser } = useAuth();
  const [beats, setBeats] = useState<Beat[]>([]);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [selectedBeat, setSelectedBeat] = useState<Beat | null>(null);
  const [assignDriverId, setAssignDriverId] = useState<number | ''>('');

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

    const mockDrivers: Driver[] = [
      { user_id: 1, name: 'John Driver', email: 'john@cologic.com', phone: '555-0101', city: 'Oslo' },
      { user_id: 2, name: 'Sarah Wilson', email: 'sarah@cologic.com', phone: '555-0102', city: 'Oslo' },
      { user_id: 3, name: 'Mike Johnson', email: 'mike@cologic.com', phone: '555-0103', city: 'Oslo' }
    ];

    setBeats(mockBeats);
    setDrivers(mockDrivers);
    setLoading(false);
  }, []);

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'active': return 'primary';
      case 'in-progress': return 'warning';
      case 'completed': return 'success';
      case 'inactive': return 'default';
      default: return 'default';
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'in-progress': return <TruckIcon fontSize="small" />;
      case 'completed': return <OrdersIcon fontSize="small" />;
      default: return <LocationIcon fontSize="small" />;
    }
  };

  const handleAssignDriver = (beat: Beat) => {
    setSelectedBeat(beat);
    setAssignDriverId(beat.driver_id || '');
    setDialogOpen(true);
  };

  const handleSaveAssignment = async () => {
    if (!selectedBeat || assignDriverId === '') return;

    try {
      // Here you would call the API to assign the driver
      const response = await fetch(`http://localhost:8000/api/v1/beats/${selectedBeat.beat_id}/assign`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          driver_id: assignDriverId,
          assigned_by: currentUser?.user_id
        })
      });

      if (response.ok) {
        const selectedDriver = drivers.find(d => d.user_id === assignDriverId);
        
        setBeats(prev => prev.map(beat => 
          beat.beat_id === selectedBeat.beat_id 
            ? { 
                ...beat, 
                driver_id: assignDriverId as number,
                driver_name: selectedDriver?.name,
                status: 'active' as const,
                assigned_date: new Date().toISOString().split('T')[0]
              }
            : beat
        ));
        
        setDialogOpen(false);
        setSelectedBeat(null);
        setAssignDriverId('');
      }
    } catch (error) {
      console.error('Assignment failed:', error);
    }
  };

  const refreshBeats = async () => {
    setLoading(true);
    // In real app, this would refresh from API
    setTimeout(() => setLoading(false), 1000);
  };

  return (
    <Box sx={{ flexGrow: 1, backgroundColor: '#f5f5f5', minHeight: '100vh' }}>
      {/* Header */}
      <AppBar position="static" sx={{ backgroundColor: '#1976d2' }}>
        <Toolbar>
          <IconButton 
            edge="start" 
            color="inherit" 
            onClick={() => window.history.back()}
            sx={{ mr: 2 }}
          >
            <BackIcon />
          </IconButton>
          <Typography variant="h6" sx={{ flexGrow: 1 }}>
            My Delivery Beats
          </Typography>
          <IconButton color="inherit" onClick={refreshBeats}>
            <RefreshIcon />
          </IconButton>
        </Toolbar>
      </AppBar>

      <Box sx={{ p: 2 }}>
        {/* Stats Summary */}
        <Card sx={{ mb: 2 }}>
          <CardContent>
            <Typography variant="h6" gutterBottom>
              Today's Summary
            </Typography>
            <Box display="flex" justifyContent="space-around" textAlign="center">
              <Box>
                <Typography variant="h4" color="primary">
                  {beats.filter(b => b.status === 'active' || b.status === 'in-progress').length}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Active Beats
                </Typography>
              </Box>
              <Box>
                <Typography variant="h4" color="success.main">
                  {beats.filter(b => b.status === 'completed').length}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Completed
                </Typography>
              </Box>
              <Box>
                <Typography variant="h4" color="warning.main">
                  {beats.reduce((sum, beat) => sum + beat.orders_count, 0)}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  Total Orders
                </Typography>
              </Box>
            </Box>
          </CardContent>
        </Card>

        {/* Beats List */}
        {beats.map((beat) => (
          <Card key={beat.beat_id} sx={{ mb: 2 }}>
            <CardContent>
              <Box display="flex" justifyContent="space-between" alignItems="flex-start" mb={2}>
                <Box>
                  <Typography variant="h6">{beat.beat_name}</Typography>
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    {beat.description}
                  </Typography>
                </Box>
                <Chip 
                  label={beat.status.replace('-', ' ')}
                  color={getStatusColor(beat.status) as any}
                  icon={getStatusIcon(beat.status)}
                  size="small"
                />
              </Box>

              <List sx={{ py: 0 }}>
                {beat.driver_name && (
                  <ListItem sx={{ px: 0, py: 1 }}>
                    <Avatar sx={{ mr: 2, width: 32, height: 32 }}>
                      <PersonIcon fontSize="small" />
                    </Avatar>
                    <ListItemText 
                      primary={beat.driver_name}
                      secondary="Assigned Driver"
                    />
                  </ListItem>
                )}
                
                <ListItem sx={{ px: 0, py: 1 }}>
                  <Avatar sx={{ mr: 2, width: 32, height: 32, backgroundColor: '#e3f2fd' }}>
                    <OrdersIcon fontSize="small" color="primary" />
                  </Avatar>
                  <ListItemText 
                    primary={`${beat.orders_count} orders`}
                    secondary={beat.estimated_duration ? `Est. ${beat.estimated_duration}` : 'Duration TBD'}
                  />
                </ListItem>

                {beat.route_info && (
                  <ListItem sx={{ px: 0, py: 1 }}>
                    <Avatar sx={{ mr: 2, width: 32, height: 32, backgroundColor: '#e8f5e8' }}>
                      <LocationIcon fontSize="small" color="success" />
                    </Avatar>
                    <ListItemText 
                      primary={beat.route_info}
                      secondary="Route Information"
                    />
                  </ListItem>
                )}

                {beat.assigned_date && (
                  <ListItem sx={{ px: 0, py: 1 }}>
                    <Avatar sx={{ mr: 2, width: 32, height: 32, backgroundColor: '#fff3e0' }}>
                      <TimeIcon fontSize="small" color="warning" />
                    </Avatar>
                    <ListItemText 
                      primary={beat.assigned_date}
                      secondary="Assigned Date"
                    />
                  </ListItem>
                )}
              </List>
            </CardContent>

            <CardActions>
              {beat.status === 'active' && (
                <Button size="small" variant="contained" color="primary">
                  Start Route
                </Button>
              )}
              {beat.status === 'in-progress' && (
                <Button size="small" variant="outlined" color="warning">
                  View Progress
                </Button>
              )}
              {currentUser?.role === 'admin' || currentUser?.role === 'warehouse_manager' ? (
                <Button 
                  size="small" 
                  onClick={() => handleAssignDriver(beat)}
                >
                  {beat.driver_id ? 'Reassign' : 'Assign Driver'}
                </Button>
              ) : null}
            </CardActions>
          </Card>
        ))}

        {beats.length === 0 && !loading && (
          <Card>
            <CardContent sx={{ textAlign: 'center', py: 4 }}>
              <LocationIcon sx={{ fontSize: 64, color: 'text.secondary', mb: 2 }} />
              <Typography variant="h6" color="text.secondary" gutterBottom>
                No beats available
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Check back later for new delivery routes
              </Typography>
            </CardContent>
          </Card>
        )}
      </Box>

      {/* Assignment Dialog */}
      <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>
          Assign Driver to {selectedBeat?.beat_name}
        </DialogTitle>
        <DialogContent>
          <FormControl fullWidth sx={{ mt: 2 }}>
            <InputLabel>Select Driver</InputLabel>
            <Select
              value={assignDriverId}
              label="Select Driver"
              onChange={(e) => setAssignDriverId(e.target.value as number)}
            >
              <MenuItem value="">
                <em>No driver assigned</em>
              </MenuItem>
              {drivers.map((driver) => (
                <MenuItem key={driver.user_id} value={driver.user_id}>
                  {driver.name} ({driver.email})
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDialogOpen(false)}>Cancel</Button>
          <Button onClick={handleSaveAssignment} variant="contained">
            Assign
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default MobileBeats;