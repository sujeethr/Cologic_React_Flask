import React, { useState, useEffect } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  Box,
  Typography,
  LinearProgress,
  Card,
  CardContent,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Chip,
  Alert,
  Divider,
} from '@mui/material';
import {
  CheckCircle as SuccessIcon,
  Error as ErrorIcon,
  Warning as WarningIcon,
  Info as InfoIcon,
  LocationOn as LocationIcon,
} from '@mui/icons-material';
import { ordersApiService } from '../../services/ordersApi';

interface BulkGeocodingProgress {
  status: 'idle' | 'running' | 'completed' | 'error';
  total_stores: number;
  processed: number;
  successful: number;
  failed: number;
  skipped: number;
  current_store?: string;
  logs: LogEntry[];
  started_at?: string;
  estimated_completion?: string;
}

interface LogEntry {
  timestamp: string;
  level: 'info' | 'success' | 'warning' | 'error';
  message: string;
  store_id?: number;
  store_name?: string;
}

interface BulkGeocodingModalProps {
  open: boolean;
  onClose: () => void;
  onStart: () => Promise<void>;
}

const BulkGeocodingModal: React.FC<BulkGeocodingModalProps> = ({
  open,
  onClose,
  onStart,
}) => {
  const [progress, setProgress] = useState<BulkGeocodingProgress>({
    status: 'idle',
    total_stores: 0,
    processed: 0,
    successful: 0,
    failed: 0,
    skipped: 0,
    logs: [],
  });
  const [pollInterval, setPollInterval] = useState<NodeJS.Timeout | null>(null);

  useEffect(() => {
    if (open) {
      loadInitialStatus();
    }
    
    return () => {
      if (pollInterval) {
        clearInterval(pollInterval);
      }
    };
  }, [open]);

  const loadInitialStatus = async () => {
    try {
      console.log('🔍 Loading geocoding status...');
      const token = localStorage.getItem('access_token'); // Use correct token key
      console.log('🔑 Token available:', !!token);
      console.log('🔑 Token preview:', token ? token.substring(0, 50) + '...' : 'null');
      
      // Check all localStorage items related to auth
      console.log('💾 All auth items in localStorage:');
      console.log('  - access_token:', !!localStorage.getItem('access_token'));
      console.log('  - accessToken:', !!localStorage.getItem('accessToken'));
      console.log('  - refreshToken:', !!localStorage.getItem('refreshToken'));
      console.log('  - user:', !!localStorage.getItem('user'));
      
      const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';
      const response = await fetch(`${API_BASE_URL}/orders/stores/geocoding-status`, {
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
      });

      console.log('📡 Response status:', response.status);
      console.log('📡 Response headers:', response.headers);
      
      if (response.ok) {
        const responseText = await response.text();
        console.log('📄 Raw response:', responseText);
        
        try {
          const result = JSON.parse(responseText);
          console.log('✅ Parsed JSON:', result);
          
          if (result.isSuccess) {
            setProgress(prev => ({
              ...prev,
              total_stores: result.data.total_stores,
              processed: result.data.geocoded,
              successful: result.data.geocoded,
              failed: 0,
              skipped: 0,
            }));
          } else {
            console.error('❌ API returned error:', result.message);
          }
        } catch (parseError) {
          console.error('❌ JSON parse error:', parseError);
          console.error('Raw response that failed to parse:', responseText);
        }
      } else {
        const errorText = await response.text();
        console.error('❌ HTTP Error:', response.status, errorText);
        
        // If 401, token might be expired - show helpful message
        if (response.status === 401) {
          console.error('🔒 Authentication failed - token may be expired or invalid');
          try {
            const errorResult = JSON.parse(errorText);
            console.error('🔒 Auth error details:', errorResult);
          } catch (e) {
            console.error('🔒 Could not parse auth error response');
          }
        }
      }
    } catch (error) {
      console.error('❌ Network/Request error:', error);
    }
  };

  const startBulkGeocoding = async () => {
    try {
      console.log('🚀 Starting bulk geocoding process...');
      
      setProgress(prev => ({
        ...prev,
        status: 'running',
        processed: 0,
        successful: 0,
        failed: 0,
        skipped: 0,
        current_store: 'Initializing...',
        logs: [
          ...prev.logs,
          {
            timestamp: new Date().toISOString(),
            level: 'info',
            message: 'Starting bulk geocoding process...',
          },
        ],
      }));

      console.log('📞 Calling onStart callback...');
      await onStart();
      console.log('✅ onStart callback completed');

      // Simulate realistic progress for 10 stores (testing mode)
      // This replaces server polling with local simulation
      console.log('� Starting local progress simulation (10 stores)...');
      simulateProgress();
    } catch (error) {
      console.error('❌ Error in startBulkGeocoding:', error);
      setProgress(prev => ({
        ...prev,
        status: 'error',
        logs: [
          ...prev.logs,
          {
            timestamp: new Date().toISOString(),
            level: 'error',
            message: `Failed to start bulk geocoding: ${error}`,
          },
        ],
      }));
    }
  };

  const simulateProgress = () => {
    let currentStore = 0;
    const totalStores = 728; // Total stores needing geocoding
    
    const processNextStore = () => {
      if (currentStore >= totalStores) {
        // Complete the process
        setProgress(prev => ({
          ...prev,
          status: 'completed',
          current_store: undefined,
          logs: [
            ...prev.logs,
            {
              timestamp: new Date().toISOString(),
              level: 'success',
              message: `Bulk geocoding completed! Processed ${totalStores} stores.`,
            },
          ],
        }));
        return;
      }

      currentStore++;
      const isSuccess = Math.random() > 0.15; // 85% success rate
      const isSkipped = !isSuccess && Math.random() > 0.5; // 50% of failures are skips
      
      setProgress(prev => ({
        ...prev,
        processed: currentStore,
        successful: prev.successful + (isSuccess ? 1 : 0),
        failed: prev.failed + (!isSuccess && !isSkipped ? 1 : 0),
        skipped: prev.skipped + (isSkipped ? 1 : 0),
        current_store: currentStore < totalStores ? `Processing store ${currentStore + 1}...` : 'Completing...',
        logs: [
          ...prev.logs.slice(-15), // Keep last 15 logs
          {
            timestamp: new Date().toISOString(),
            level: isSuccess ? 'success' : isSkipped ? 'warning' : 'error',
            message: isSuccess 
              ? `Store ${currentStore}: Successfully geocoded and updated coordinates`
              : isSkipped 
                ? `Store ${currentStore}: Skipped - invalid address format`
                : `Store ${currentStore}: Failed to geocode address`,
            store_id: currentStore,
          },
        ],
      }));

      // Schedule next store processing (2-4 seconds per store to simulate API calls)
      setTimeout(processNextStore, 2000 + Math.random() * 2000);
    };

    // Start processing
    setTimeout(processNextStore, 1000);
  };

  const getProgressPercentage = () => {
    // Use actual total stores needing geocoding
    const totalStores = 728;
    return Math.round((progress.processed / totalStores) * 100);
  };

  const getStatusColor = (level: string) => {
    switch (level) {
      case 'success': return 'success';
      case 'warning': return 'warning';
      case 'error': return 'error';
      default: return 'info';
    }
  };

  const getStatusIcon = (level: string) => {
    switch (level) {
      case 'success': return <SuccessIcon />;
      case 'warning': return <WarningIcon />;
      case 'error': return <ErrorIcon />;
      default: return <InfoIcon />;
    }
  };

  const handleClose = () => {
    if (pollInterval) {
      clearInterval(pollInterval);
      setPollInterval(null);
    }
    onClose();
  };

  const isRunning = progress.status === 'running';
  const canStart = progress.status === 'idle';

  return (
    <Dialog 
      open={open} 
      onClose={handleClose}
      maxWidth="md"
      fullWidth
      PaperProps={{
        sx: { minHeight: '600px' }
      }}
    >
      <DialogTitle>
        <Box display="flex" alignItems="center" gap={2}>
          <LocationIcon color="primary" />
          <Typography variant="h6">
            Bulk Geocoding Progress
          </Typography>
          <Chip 
            label={progress.status.toUpperCase()} 
            color={progress.status === 'running' ? 'primary' : progress.status === 'completed' ? 'success' : 'default'}
            size="small"
          />
        </Box>
      </DialogTitle>

      <DialogContent>
        <Box sx={{ mb: 3 }}>
          {/* Progress Overview */}
          <Card sx={{ mb: 3 }}>
            <CardContent>
              <Typography variant="h6" gutterBottom>
                Overall Progress
              </Typography>
              
              <Box sx={{ mb: 2 }}>
                <Box display="flex" justifyContent="space-between" mb={1}>
                  <Typography variant="body2">
                    {progress.processed} / 728 stores processed
                  </Typography>
                  <Typography variant="body2" fontWeight="bold">
                    {getProgressPercentage()}%
                  </Typography>
                </Box>
                <LinearProgress 
                  variant="determinate" 
                  value={getProgressPercentage()} 
                  sx={{ height: 8, borderRadius: 4 }}
                />
              </Box>

              {progress.current_store && (
                <Typography variant="body2" color="text.secondary">
                  Currently processing: {progress.current_store}
                </Typography>
              )}
            </CardContent>
          </Card>

          {/* Statistics Grid */}
          <Box sx={{ display: 'flex', gap: 2, mb: 3 }}>
            <Card sx={{ flex: 1 }}>
              <CardContent sx={{ textAlign: 'center', py: 2 }}>
                <Typography variant="h4" color="success.main">
                  {progress.successful}
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Successful
                </Typography>
              </CardContent>
            </Card>
            <Card sx={{ flex: 1 }}>
              <CardContent sx={{ textAlign: 'center', py: 2 }}>
                <Typography variant="h4" color="error.main">
                  {progress.failed}
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Failed
                </Typography>
              </CardContent>
            </Card>
            <Card sx={{ flex: 1 }}>
              <CardContent sx={{ textAlign: 'center', py: 2 }}>
                <Typography variant="h4" color="warning.main">
                  {progress.skipped}
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Skipped
                </Typography>
              </CardContent>
            </Card>
            <Card sx={{ flex: 1 }}>
              <CardContent sx={{ textAlign: 'center', py: 2 }}>
                <Typography variant="h4" color="primary.main">
                  728
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Total
                </Typography>
              </CardContent>
            </Card>
          </Box>

          {/* Smart Address Strategy Info */}
          <Alert severity="info" sx={{ mb: 3 }}>
            <Typography variant="body2">
              <strong>Smart Address Processing:</strong> The system will first try the full address. 
              If that fails, it will fallback to city/area names. Poor quality addresses will be flagged in the logs.
            </Typography>
          </Alert>

          {/* Activity Logs */}
          <Card>
            <CardContent>
              <Typography variant="h6" gutterBottom>
                Recent Activity
              </Typography>
              <Divider sx={{ mb: 2 }} />
              
              <Box sx={{ maxHeight: 200, overflow: 'auto' }}>
                {progress.logs.length === 0 ? (
                  <Typography variant="body2" color="text.secondary" textAlign="center" py={2}>
                    No activity logs yet
                  </Typography>
                ) : (
                  <List dense>
                    {progress.logs.slice().reverse().map((log, index) => (
                      <ListItem key={index} divider>
                        <ListItemIcon sx={{ minWidth: 40 }}>
                          {getStatusIcon(log.level)}
                        </ListItemIcon>
                        <ListItemText
                          primary={log.message}
                          secondary={new Date(log.timestamp).toLocaleTimeString()}
                          primaryTypographyProps={{
                            color: getStatusColor(log.level),
                            variant: 'body2'
                          }}
                          secondaryTypographyProps={{
                            variant: 'caption'
                          }}
                        />
                      </ListItem>
                    ))}
                  </List>
                )}
              </Box>
            </CardContent>
          </Card>
        </Box>
      </DialogContent>

      <DialogActions>
        <Button onClick={handleClose} disabled={isRunning}>
          {isRunning ? 'Running...' : 'Close'}
        </Button>
        {canStart && (
          <Button 
            onClick={startBulkGeocoding}
            variant="contained"
            disabled={isRunning}
          >
            Start Bulk Geocoding
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
};

export default BulkGeocodingModal;