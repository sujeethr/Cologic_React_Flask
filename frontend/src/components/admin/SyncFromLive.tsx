import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Button,
  Alert,
  CircularProgress,
  Chip,
  Paper,
  Divider,
  Snackbar,
  TextField,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from '@mui/material';
import {
  CloudSync as SyncIcon,
  Preview as PreviewIcon,
  Warning as WarningIcon,
  CheckCircle as SuccessIcon,
  SyncAlt as TotalSyncIcon,
} from '@mui/icons-material';
import { apiService } from '../../services/api';



interface SyncResult {
  synced_orders: number;
  synced_order_details: number;
  sync_date: string;
  order_state: string;
  errors?: string[];
}

interface SyncPreview {
  last_local_order_no: number;
  sync_criteria: {
    date: string;
    state: string;
    from_order_no: number;
  };
  total_orders: number;
  total_order_details: number;
  sample_orders: Array<{
    order_no: number;
    order_number: string;
    booking_date: string;
    city: string;
    qty: number;
  }>;
}

interface TotalSyncPreview {
  append_tables: Array<{
    table: string;
    local_max_id: number;
    new_records: number;
    action: string;
    error?: string;
  }>;
  rebuild_tables: Array<{
    table: string;
    total_records: number;
    action: string;
    error?: string;
  }>;
  estimated_duration: string;
  warnings: string[];
}

interface TotalSyncResult {
  completed_tables: Array<{
    table: string;
    action: string;
    records_synced: number;
    local_max_id_before?: number;
  }>;
  failed_tables: Array<{
    table: string;
    action: string;
    error: string;
  }>;
  start_time: string;
  end_time: string;
  total_records_synced: number;
}

const SyncFromLive: React.FC = () => {
  const [selectedDate, setSelectedDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [selectedState, setSelectedState] = useState<string>('');
  const [availableStates, setAvailableStates] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const [syncResult, setSyncResult] = useState<SyncResult | null>(null);
  const [error, setError] = useState<string>('');
  const [showSuccess, setShowSuccess] = useState(false);
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [syncPreview, setSyncPreview] = useState<SyncPreview | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);

  // Total Sync State
  const [showTotalSyncModal, setShowTotalSyncModal] = useState(false);
  const [totalSyncPreview, setTotalSyncPreview] = useState<TotalSyncPreview | null>(null);
  const [totalSyncResult, setTotalSyncResult] = useState<TotalSyncResult | null>(null);
  const [isLoadingTotalSync, setIsLoadingTotalSync] = useState(false);
  const [isTotalSyncing, setIsTotalSyncing] = useState(false);

  // Load available states on component mount
  useEffect(() => {
    loadAvailableStates();
  }, []);

  const loadAvailableStates = async () => {
    try {
      const response: any = await apiService.get('/sync/states');
      if (response.isSuccess) {
        setAvailableStates(response.data.states);
        // Set default state to first option
        if (response.data.states.length > 0) {
          setSelectedState(response.data.states[0]);
        }
      }
    } catch (error: any) {
      console.error('Failed to load available states:', error);
      setError('Failed to load available order states');
    }
  };



  const handlePreviewSync = async () => {
    if (!selectedDate || !selectedState) {
      setError('Please select both date and order state');
      return;
    }



    setIsLoadingPreview(true);
    setError('');
    setSyncPreview(null);

    try {
      const response: any = await apiService.post('/sync/preview-sync', {
        date: selectedDate,
        state: selectedState,
      });

      if (response.isSuccess) {
        setSyncPreview(response.data);
        setShowConfirmModal(true);
      } else {
        setError(response.message || 'Preview failed');
      }
    } catch (error: any) {
      const errorMsg = error.response?.data?.message || 'Preview failed';
      setError(errorMsg);
    } finally {
      setIsLoadingPreview(false);
    }
  };

  const handleConfirmedSync = async () => {
    setShowConfirmModal(false);
    setIsLoading(true);
    setError('');
    setSyncResult(null);

    try {
      const response: any = await apiService.post('/sync/from-live', {
        date: selectedDate,
        state: selectedState,
      });

      if (response.isSuccess) {
        setSyncResult(response.data);
        setShowSuccess(true);
      } else {
        setError(response.message || 'Sync operation failed');
      }
    } catch (error: any) {
      const errorMsg = error.response?.data?.message || 'Sync operation failed';
      setError(errorMsg);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCancelSync = () => {
    setShowConfirmModal(false);
    setSyncPreview(null);
  };

  // Total Sync Handlers
  const handleTotalSyncPreview = async () => {
    setIsLoadingTotalSync(true);
    setError('');
    setTotalSyncPreview(null);

    try {
      console.log('🔄 Calling total sync preview API...');
      // Use longer timeout for total sync operations (60 seconds)
      const response: any = await apiService.post('/sync/total-sync/preview', {}, { timeout: 60000 });
      console.log('📥 Total sync preview response:', response);

      if (response.isSuccess) {
        console.log('✅ Total sync preview successful, setting modal data');
        setTotalSyncPreview(response.data);
        setShowTotalSyncModal(true);
      } else {
        console.log('❌ Total sync preview failed with response:', response);
        setError(response.message || 'Total sync preview failed');
      }
    } catch (error: any) {
      console.error('💥 Total sync preview error:', error);
      const errorMsg = error.response?.data?.message || error.message || 'Total sync preview failed';
      setError(errorMsg);
    } finally {
      setIsLoadingTotalSync(false);
    }
  };

  const handleConfirmedTotalSync = async () => {
    setShowTotalSyncModal(false);
    setIsTotalSyncing(true);
    setError('');
    setTotalSyncResult(null);

    try {
      // Use much longer timeout for actual sync (20 minutes)
      const response: any = await apiService.post('/sync/total-sync/execute', {}, { timeout: 1200000 });

      if (response.isSuccess) {
        setTotalSyncResult(response.data);
        setShowSuccess(true);
      } else {
        setError(response.message || 'Total sync operation failed');
        setTotalSyncResult(response.data); // May contain partial results
      }
    } catch (error: any) {
      const errorMsg = error.response?.data?.message || 'Total sync operation failed';
      setError(errorMsg);
    } finally {
      setIsTotalSyncing(false);
    }
  };

  const handleCancelTotalSync = () => {
    setShowTotalSyncModal(false);
    setTotalSyncPreview(null);
  };

  return (
    <Box sx={{ p: 3, maxWidth: '800px', mx: 'auto' }}>
      <Typography variant="h4" sx={{ mb: 3, display: 'flex', alignItems: 'center', gap: 2 }}>
        <SyncIcon color="primary" />
        Sync from Live Database
      </Typography>

      <Typography variant="body1" sx={{ mb: 3, color: 'text.secondary' }}>
        Sync data from the live database to your development environment. Select a date and order state to synchronize specific records.
      </Typography>



      {/* Sync Configuration Section */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 3 }}>
            Sync Configuration
          </Typography>

          <Box sx={{ display: 'flex', gap: 3, flexDirection: { xs: 'column', md: 'row' } }}>
            <TextField
              label="Select Date"
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              fullWidth
              variant="outlined"
              InputLabelProps={{
                shrink: true,
              }}
            />

            <FormControl fullWidth variant="outlined">
              <InputLabel>Order State</InputLabel>
              <Select
                value={selectedState}
                onChange={(e) => setSelectedState(e.target.value)}
                label="Order State"
              >
                {availableStates.map((state) => (
                  <MenuItem key={state} value={state}>
                    {state}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Box>

          <Divider sx={{ my: 3 }} />

          <Box sx={{ display: 'flex', gap: 2, alignItems: 'center' }}>
            <Button
              variant="contained"
              onClick={handlePreviewSync}
              disabled={isLoadingPreview || isLoading || !selectedDate || !selectedState}
              startIcon={isLoadingPreview ? <CircularProgress size={20} /> : <PreviewIcon />}
              size="large"
            >
              {isLoadingPreview ? 'Loading Preview...' : 'Preview Sync'}
            </Button>

            {(isLoadingPreview || isLoading) && (
              <Typography variant="caption" color="text.secondary">
                {isLoadingPreview ? 'Loading preview...' : 'Sync in progress...'}
              </Typography>
            )}
          </Box>
        </CardContent>
      </Card>

      {/* Total Sync Section */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
            <TotalSyncIcon color="secondary" />
            Total Database Sync
          </Typography>
          
          <Typography variant="body2" sx={{ mb: 3, color: 'text.secondary' }}>
            Sync ALL data from live database. This includes 13 append tables and 3 rebuild tables. 
            <strong> Use with caution - this operation cannot be undone.</strong>
          </Typography>

          <Alert severity="warning" sx={{ mb: 3 }}>
            <strong>Warning:</strong> Total sync will sync all tables and may take 5-15 minutes. 
            The operation is resilient and can resume if interrupted, but will lock your <strong>local development database</strong> during sync.
            The live database will only be read from and remains unaffected.
          </Alert>

          <Box sx={{ display: 'flex', gap: 2, alignItems: 'center' }}>
            <Button
              variant="outlined"
              color="secondary"
              onClick={handleTotalSyncPreview}
              disabled={isLoadingTotalSync || isTotalSyncing || isLoading}
              startIcon={isLoadingTotalSync ? <CircularProgress size={20} /> : <TotalSyncIcon />}
              size="large"
            >
              {isLoadingTotalSync ? 'Loading...' : 'Total Sync'}
            </Button>

            {(isLoadingTotalSync || isTotalSyncing) && (
              <Typography variant="caption" color="text.secondary">
                {isLoadingTotalSync ? 'Loading total sync preview...' : 'Total sync in progress...'}
              </Typography>
            )}
          </Box>
        </CardContent>
      </Card>

      {/* Sync Results Section */}
      {syncResult && (
        <Card>
          <CardContent>
            <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
              <SuccessIcon color="success" />
              Sync Results
            </Typography>

            <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, 1fr)', md: 'repeat(4, 1fr)' }, gap: 2 }}>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: 'primary.light', color: 'primary.contrastText' }}>
                <Typography variant="h4">{syncResult.synced_orders}</Typography>
                <Typography variant="body2">Orders Synced</Typography>
              </Paper>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: 'secondary.light', color: 'secondary.contrastText' }}>
                <Typography variant="h4">{syncResult.synced_order_details}</Typography>
                <Typography variant="body2">Order Details</Typography>
              </Paper>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: 'info.light', color: 'info.contrastText' }}>
                <Typography variant="body1">{syncResult.sync_date}</Typography>
                <Typography variant="body2">Sync Date</Typography>
              </Paper>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: 'success.light', color: 'success.contrastText' }}>
                <Typography variant="body1">{syncResult.order_state}</Typography>
                <Typography variant="body2">Order State</Typography>
              </Paper>
            </Box>

            {syncResult.errors && syncResult.errors.length > 0 && (
              <Alert severity="warning" sx={{ mt: 2 }}>
                <Typography variant="subtitle2">Sync completed with warnings:</Typography>
                <ul style={{ margin: '8px 0 0 0' }}>
                  {syncResult.errors.map((error, index) => (
                    <li key={index}>{error}</li>
                  ))}
                </ul>
              </Alert>
            )}
          </CardContent>
        </Card>
      )}

      {/* Confirmation Modal */}
      <Dialog 
        open={showConfirmModal} 
        onClose={handleCancelSync}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <WarningIcon color="warning" />
          Confirm Data Sync
        </DialogTitle>
        <DialogContent>
          {syncPreview && (
            <Box sx={{ mt: 1 }}>
              <Alert severity="info" sx={{ mb: 3 }}>
                You are about to sync <strong>{syncPreview.total_orders} orders</strong> and{' '}
                <strong>{syncPreview.total_order_details} order details</strong> from the live database.
              </Alert>

              <Typography variant="h6" gutterBottom>
                Sync Summary
              </Typography>
              <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 2, mb: 3 }}>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="body2" color="text.secondary">Last Local Order</Typography>
                  <Typography variant="h6">#{syncPreview.last_local_order_no}</Typography>
                </Paper>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="body2" color="text.secondary">Starting From</Typography>
                  <Typography variant="h6">#{syncPreview.sync_criteria.from_order_no}</Typography>
                </Paper>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="body2" color="text.secondary">Total Orders</Typography>
                  <Typography variant="h6" color="primary.main">{syncPreview.total_orders}</Typography>
                </Paper>
                <Paper sx={{ p: 2 }}>
                  <Typography variant="body2" color="text.secondary">Total Details</Typography>
                  <Typography variant="h6" color="secondary.main">{syncPreview.total_order_details}</Typography>
                </Paper>
              </Box>

              {syncPreview.sample_orders.length > 0 && (
                <>
                  <Typography variant="h6" gutterBottom>
                    Sample Orders (First 5)
                  </Typography>
                  <TableContainer component={Paper} sx={{ mb: 2 }}>
                    <Table size="small">
                      <TableHead>
                        <TableRow>
                          <TableCell>Order No</TableCell>
                          <TableCell>Order Number</TableCell>
                          <TableCell>Date</TableCell>
                          <TableCell>City</TableCell>
                          <TableCell align="right">Qty</TableCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {syncPreview.sample_orders.map((order) => (
                          <TableRow key={order.order_no}>
                            <TableCell>#{order.order_no}</TableCell>
                            <TableCell>{order.order_number}</TableCell>
                            <TableCell>{order.booking_date}</TableCell>
                            <TableCell>{order.city}</TableCell>
                            <TableCell align="right">{order.qty}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </TableContainer>
                </>
              )}

              <Alert severity="warning" sx={{ mt: 2 }}>
                <Typography variant="subtitle2" gutterBottom>
                  Important: This action will:
                </Typography>
                <ul style={{ margin: '8px 0 0 20px', paddingLeft: 0 }}>
                  <li>Import {syncPreview.total_orders} new orders as "{selectedState}" state</li>
                  <li>Set order_status to "planned" for all imported orders</li>
                  <li>Set actual_qty to 0 for all order details (delivery pending)</li>
                  <li>This action cannot be easily undone</li>
                </ul>
              </Alert>
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ p: 2 }}>
          <Button onClick={handleCancelSync} variant="outlined">
            Cancel
          </Button>
          <Button 
            onClick={handleConfirmedSync} 
            variant="contained" 
            color="primary"
            disabled={isLoading}
            startIcon={isLoading ? <CircularProgress size={20} /> : <SyncIcon />}
          >
            {isLoading ? 'Syncing...' : 'Confirm & Sync'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Total Sync Results Section */}
      {totalSyncResult && (
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
              <SuccessIcon color="success" />
              Total Sync Results
            </Typography>

            <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, 1fr)', md: 'repeat(3, 1fr)' }, gap: 2, mb: 3 }}>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: 'primary.light', color: 'primary.contrastText' }}>
                <Typography variant="h4">{totalSyncResult.total_records_synced}</Typography>
                <Typography variant="body2">Total Records Synced</Typography>
              </Paper>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: 'success.light', color: 'success.contrastText' }}>
                <Typography variant="h4">{totalSyncResult.completed_tables.length}</Typography>
                <Typography variant="body2">Tables Completed</Typography>
              </Paper>
              <Paper sx={{ p: 2, textAlign: 'center', backgroundColor: totalSyncResult.failed_tables.length > 0 ? 'error.light' : 'info.light', color: totalSyncResult.failed_tables.length > 0 ? 'error.contrastText' : 'info.contrastText' }}>
                <Typography variant="h4">{totalSyncResult.failed_tables.length}</Typography>
                <Typography variant="body2">Tables Failed</Typography>
              </Paper>
            </Box>

            {/* Completed Tables */}
            {totalSyncResult.completed_tables.length > 0 && (
              <Box sx={{ mb: 3 }}>
                <Typography variant="subtitle1" sx={{ mb: 1, color: 'success.main' }}>
                  ✅ Successfully Synced Tables
                </Typography>
                <TableContainer component={Paper} variant="outlined">
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Table Name</TableCell>
                        <TableCell>Action</TableCell>
                        <TableCell align="right">Records Synced</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {totalSyncResult.completed_tables.map((table, index) => (
                        <TableRow key={index}>
                          <TableCell>{table.table}</TableCell>
                          <TableCell>
                            <Chip 
                              label={table.action} 
                              color={table.action === 'append' ? 'primary' : 'secondary'} 
                              size="small"
                            />
                          </TableCell>
                          <TableCell align="right">{table.records_synced.toLocaleString()}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              </Box>
            )}

            {/* Failed Tables */}
            {totalSyncResult.failed_tables.length > 0 && (
              <Box sx={{ mb: 3 }}>
                <Typography variant="subtitle1" sx={{ mb: 1, color: 'error.main' }}>
                  ❌ Failed Tables
                </Typography>
                <TableContainer component={Paper} variant="outlined">
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Table Name</TableCell>
                        <TableCell>Action</TableCell>
                        <TableCell>Error</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {totalSyncResult.failed_tables.map((table, index) => (
                        <TableRow key={index}>
                          <TableCell>{table.table}</TableCell>
                          <TableCell>
                            <Chip 
                              label={table.action} 
                              color="error" 
                              size="small"
                            />
                          </TableCell>
                          <TableCell>{table.error}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              </Box>
            )}

            <Typography variant="caption" color="text.secondary">
              Sync Duration: {new Date(totalSyncResult.start_time).toLocaleString()} - {new Date(totalSyncResult.end_time).toLocaleString()}
            </Typography>
          </CardContent>
        </Card>
      )}

      {/* Total Sync Confirmation Modal */}
      <Dialog 
        open={showTotalSyncModal} 
        onClose={handleCancelTotalSync}
        maxWidth="lg"
        fullWidth
      >
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <WarningIcon color="error" />
          Confirm Total Database Sync
        </DialogTitle>
        <DialogContent>
          {totalSyncPreview && (
            <Box sx={{ mt: 1 }}>
              <Alert severity="error" sx={{ mb: 3 }}>
                <strong>⚠️ CRITICAL WARNING:</strong> This will sync ALL tables from the live database to your local development database. 
                This operation is <strong>irreversible</strong> and will take {totalSyncPreview.estimated_duration}.
                Your live database remains safe and unmodified.
              </Alert>

              <Typography variant="h6" sx={{ mb: 2 }}>Sync Overview</Typography>
              
              {/* Warnings */}
              <Alert severity="warning" sx={{ mb: 3 }}>
                <Typography variant="subtitle2" gutterBottom>Before proceeding, note that:</Typography>
                <ul style={{ margin: '8px 0 0 20px', paddingLeft: 0 }}>
                  {totalSyncPreview.warnings.map((warning, index) => (
                    <li key={index}>{warning}</li>
                  ))}
                  <li>Live database will only be read from (no modifications)</li>
                  <li>Local development database will be locked during sync</li>
                </ul>
              </Alert>

              {/* Append Tables */}
              <Typography variant="subtitle1" sx={{ mb: 2, color: 'primary.main' }}>
                📋 Append Tables ({totalSyncPreview.append_tables.length})
              </Typography>
              <TableContainer component={Paper} variant="outlined" sx={{ mb: 3 }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Table Name</TableCell>
                      <TableCell align="right">Local Max ID</TableCell>
                      <TableCell align="right">New Records</TableCell>
                      <TableCell>Status</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {totalSyncPreview.append_tables.map((table, index) => (
                      <TableRow key={index}>
                        <TableCell>{table.table}</TableCell>
                        <TableCell align="right">{table.error ? 'Error' : table.local_max_id.toLocaleString()}</TableCell>
                        <TableCell align="right">{table.error ? 'Error' : table.new_records.toLocaleString()}</TableCell>
                        <TableCell>
                          {table.error ? (
                            <Chip label="Error" color="error" size="small" />
                          ) : table.new_records > 0 ? (
                            <Chip label="Has Updates" color="success" size="small" />
                          ) : (
                            <Chip label="Up to Date" color="default" size="small" />
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>

              {/* Rebuild Tables */}
              <Typography variant="subtitle1" sx={{ mb: 2, color: 'secondary.main' }}>
                🗑️ Rebuild Tables ({totalSyncPreview.rebuild_tables.length})
              </Typography>
              <TableContainer component={Paper} variant="outlined" sx={{ mb: 3 }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Table Name</TableCell>
                      <TableCell align="right">Total Records</TableCell>
                      <TableCell>Action</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {totalSyncPreview.rebuild_tables.map((table, index) => (
                      <TableRow key={index}>
                        <TableCell>{table.table}</TableCell>
                        <TableCell align="right">{table.error ? 'Error' : table.total_records.toLocaleString()}</TableCell>
                        <TableCell>
                          {table.error ? (
                            <Chip label="Error" color="error" size="small" />
                          ) : (
                            <Chip label="Truncate & Rebuild" color="warning" size="small" />
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ p: 2 }}>
          <Button onClick={handleCancelTotalSync} variant="outlined">
            Cancel
          </Button>
          <Button 
            onClick={handleConfirmedTotalSync} 
            variant="contained" 
            color="error"
            disabled={isTotalSyncing}
            startIcon={isTotalSyncing ? <CircularProgress size={20} /> : <TotalSyncIcon />}
          >
            {isTotalSyncing ? 'Syncing All Tables...' : 'Confirm Total Sync'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Error Display */}
      {error && (
        <Alert severity="error" sx={{ mt: 2 }} onClose={() => setError('')}>
          {error}
        </Alert>
      )}

      {/* Success Snackbar */}
      <Snackbar
        open={showSuccess}
        autoHideDuration={6000}
        onClose={() => setShowSuccess(false)}
        anchorOrigin={{ vertical: 'top', horizontal: 'right' }}
      >
        <Alert onClose={() => setShowSuccess(false)} severity="success">
          Data sync completed successfully!
        </Alert>
      </Snackbar>
    </Box>
  );
};

export default SyncFromLive;