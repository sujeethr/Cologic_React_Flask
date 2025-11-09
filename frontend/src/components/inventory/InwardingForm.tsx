import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  TextField,
  Card,
  CardContent,
  Divider,
  Alert,
  CircularProgress,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
} from '@mui/material';
import {
  Save,
  Cancel,
  ArrowBack,
} from '@mui/icons-material';
import { PrimaryOrder, PrimaryOrderDetail } from '../../types/orders';
import { primaryOrdersApiService } from '../../services/primaryOrdersApi';
import inventoryMovementApiService from '../../services/inventoryMovementApi';

interface InwardingFormProps {
  order: PrimaryOrder;
  onClose: () => void;
  onSave: () => void;
}

/**
 * InwardingForm Component
 * 
 * Form for processing inwarding of a primary order
 * Shows order details with editable "Actual Qty" column
 * Restricts editing of other fields as per requirements
 */
const InwardingForm: React.FC<InwardingFormProps> = ({ order, onClose, onSave }) => {
  const [orderDetails, setOrderDetails] = useState<PrimaryOrderDetail[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showConfirmDialog, setShowConfirmDialog] = useState(false);
  const [showSuccessDialog, setShowSuccessDialog] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string>('');

  useEffect(() => {
    loadOrderDetails();
  }, [order.primary_order_id]);

  const loadOrderDetails = async () => {
    setLoading(true);
    setError(null);
    
    try {
      const response = await primaryOrdersApiService.getPrimaryOrder(order.primary_order_id);
      
      if (response.isSuccess && response.data.details) {
        // Initialize actual_qty with planned_qty so that prefilled values are stored in state
        const detailsWithActualQty = response.data.details.map((detail: PrimaryOrderDetail) => ({
          ...detail,
          actual_qty: detail.actual_qty || detail.planned_qty
        }));
        setOrderDetails(detailsWithActualQty);
      } else {
        setError('Failed to load order details');
      }
    } catch (err) {
      console.error('Error loading order details:', err);
      setError('Error loading order details');
    } finally {
      setLoading(false);
    }
  };

  const handleActualQtyChange = (index: number, value: string) => {
    const numValue = parseInt(value) || 0;
    setOrderDetails(prev => 
      prev.map((detail, i) => 
        i === index ? { ...detail, actual_qty: numValue } : detail
      )
    );
  };

  const handleBatchCodeChange = (index: number, value: string) => {
    setOrderDetails(prev => 
      prev.map((detail, i) => 
        i === index ? { ...detail, batch_code: value } : detail
      )
    );
  };

  const handleMfgDateChange = (index: number, value: string) => {
    setOrderDetails(prev => 
      prev.map((detail, i) => 
        i === index ? { ...detail, manufacturing_date: value, mfg_date: value } : detail
      )
    );
  };

  const handleExpDateChange = (index: number, value: string) => {
    setOrderDetails(prev => 
      prev.map((detail, i) => 
        i === index ? { ...detail, expiry_date: value, exp_date: value } : detail
      )
    );
  };

  const calculateTotalActualQty = () => {
    return orderDetails.reduce((sum, detail) => sum + (detail.actual_qty || 0), 0);
  };

  const calculateTotalPlannedQty = () => {
    return orderDetails.reduce((sum, detail) => sum + (detail.planned_qty || 0), 0);
  };

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    
    try {
      // Validate that we have a destination warehouse
      if (!order.destination_wh_id) {
        throw new Error('Destination warehouse is required for Primary Inwarding');
      }

      // Validate that we have order details with actual quantities
      const validDetails = orderDetails.filter(detail => {
        return (detail.actual_qty || 0) > 0 && detail.product_id;
      });

      if (validDetails.length === 0) {
        throw new Error('Please enter actual quantities for at least one product');
      }

      // Prepare items for inventory movement API
      const movementItems = validDetails.map(detail => ({
        product_id: detail.product_id!,
        quantity: detail.actual_qty || 0,
        batch_code: detail.batch_code || '',
        mfg_date: detail.mfg_date || detail.manufacturing_date,
        exp_date: detail.exp_date || detail.expiry_date
      }));

      // Call the inventory movement API for Primary Inwarding
      const response = await inventoryMovementApiService.processPrimaryInwarding(
        order.order_number || `P-${order.primary_order_id}`,
        order.primary_order_id,  // Pass the actual primary order ID
        order.destination_wh_id,
        movementItems
      );

      if (response.isSuccess) {
        console.log('Primary Inwarding successful:', response.data);
        
        // Show detailed success message with quantity changes
        let message = response.message;
        if (response.data?.quantity_details && response.data.quantity_details.length > 0) {
          message += '\n\nQuantity Changes:\n' + response.data.quantity_details.join('\n');
        }
        
        // Show success dialog instead of alert
        setSuccessMessage(message);
        setShowConfirmDialog(false);
        setShowSuccessDialog(true);
      } else {
        throw new Error(response.message || 'Failed to process Primary Inwarding');
      }
    } catch (err) {
      console.error('Error saving inwarding data:', err);
      setError(err instanceof Error ? err.message : 'Error saving inwarding data');
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmSave = () => {
    setShowConfirmDialog(true);
  };

  return (
    <Box sx={{ p: 3 }}>
      {/* Header */}
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Box>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 600, color: 'text.primary' }}>
            Inward Stock - {order.order_number || `P-${order.primary_order_id}`}
          </Typography>
          <Typography variant="body1" sx={{ color: 'text.secondary', mt: 1 }}>
            Process stock inwarding for primary order
          </Typography>
        </Box>
        <Box display="flex" gap={2}>
          <Button
            variant="outlined"
            startIcon={<ArrowBack />}
            onClick={onClose}
          >
            Back to List
          </Button>
          <Button
            variant="contained"
            startIcon={<Save />}
            onClick={handleConfirmSave}
            disabled={loading || saving}
          >
            Save Inwarding
          </Button>
        </Box>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {error}
        </Alert>
      )}

      {/* Order Information Card */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2, fontWeight: 600 }}>
            Order Information
          </Typography>
          <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 3 }}>
            <Box>
              <Typography variant="body2" color="text.secondary">Order Number</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500 }}>
                {order.order_number || `P-${order.primary_order_id}`}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Brand</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500 }}>
                {order.brand_name}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">City</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500 }}>
                {order.city}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Status</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500 }}>
                {order.primary_order_status}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Planned Date</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500 }}>
                {order.primary_order_planned_date ? 
                  new Date(order.primary_order_planned_date).toLocaleDateString() : 
                  'N/A'
                }
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Total Planned Qty</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500 }}>
                {calculateTotalPlannedQty()}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Total Actual Qty</Typography>
              <Typography variant="body1" sx={{ fontWeight: 500, color: 'primary.main' }}>
                {calculateTotalActualQty()}
              </Typography>
            </Box>
          </Box>
        </CardContent>
      </Card>

      {/* Order Details Table */}
      <Card>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2, fontWeight: 600 }}>
            Order Details
          </Typography>
          
          {loading ? (
            <Box display="flex" justifyContent="center" p={4}>
              <CircularProgress />
            </Box>
          ) : (
            <TableContainer component={Paper} variant="outlined">
              <Table>
                <TableHead>
                  <TableRow sx={{ backgroundColor: 'grey.50' }}>
                    <TableCell sx={{ fontWeight: 600 }}>Line #</TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>Product Name</TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>Planned Qty</TableCell>
                    <TableCell sx={{ fontWeight: 600, color: 'primary.main' }}>
                      Actual Qty *
                    </TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>Batch Code</TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>Mfg Date</TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>Exp Date</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {orderDetails.map((detail, index) => (
                    <TableRow key={detail.primary_order_detail_id || index}>
                      <TableCell>{detail.line_number}</TableCell>
                      <TableCell>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          {detail.product_name}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>
                          {detail.planned_qty}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <TextField
                          type="number"
                          size="small"
                          value={detail.actual_qty || detail.planned_qty || ''}
                          onChange={(e) => handleActualQtyChange(index, e.target.value)}
                          inputProps={{ min: 0, max: detail.planned_qty }}
                          sx={{ 
                            width: 100,
                            '& .MuiOutlinedInput-root': {
                              backgroundColor: 'background.paper'
                            }
                          }}
                        />
                      </TableCell>
                      <TableCell>
                        <TextField
                          size="small"
                          value={detail.batch_code || ''}
                          onChange={(e) => handleBatchCodeChange(index, e.target.value)}
                          placeholder="Enter batch code"
                          sx={{ 
                            width: 140,
                            '& .MuiOutlinedInput-root': {
                              backgroundColor: 'background.paper'
                            }
                          }}
                        />
                      </TableCell>
                      <TableCell>
                        <TextField
                          type="date"
                          size="small"
                          value={detail.manufacturing_date || detail.mfg_date || ''}
                          onChange={(e) => handleMfgDateChange(index, e.target.value)}
                          sx={{ 
                            width: 140,
                            '& .MuiOutlinedInput-root': {
                              backgroundColor: 'background.paper'
                            }
                          }}
                        />
                      </TableCell>
                      <TableCell>
                        <TextField
                          type="date"
                          size="small"
                          value={detail.expiry_date || detail.exp_date || ''}
                          onChange={(e) => handleExpDateChange(index, e.target.value)}
                          sx={{ 
                            width: 140,
                            '& .MuiOutlinedInput-root': {
                              backgroundColor: 'background.paper'
                            }
                          }}
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          )}
          
          <Typography variant="caption" sx={{ mt: 2, display: 'block', color: 'text.secondary' }}>
            * Actual Qty, Batch Code, Manufacturing Date, and Expiry Date can be modified during inwarding.
          </Typography>
        </CardContent>
      </Card>

      {/* Confirmation Dialog */}
      <Dialog open={showConfirmDialog} onClose={() => setShowConfirmDialog(false)}>
        <DialogTitle>Confirm Inwarding</DialogTitle>
        <DialogContent>
          <Typography>
            Are you sure you want to process the inwarding for this order?
          </Typography>
          <Box sx={{ mt: 2, p: 2, backgroundColor: 'grey.50', borderRadius: 1 }}>
            <Typography variant="body2" sx={{ fontWeight: 500 }}>
              Order: {order.order_number || `P-${order.primary_order_id}`}
            </Typography>
            <Typography variant="body2">
              Total Planned Qty: {calculateTotalPlannedQty()}
            </Typography>
            <Typography variant="body2">
              Total Actual Qty: {calculateTotalActualQty()}
            </Typography>
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowConfirmDialog(false)}>Cancel</Button>
          <Button 
            onClick={handleSave} 
            variant="contained" 
            disabled={saving}
            startIcon={saving ? <CircularProgress size={20} /> : <Save />}
          >
            {saving ? 'Processing...' : 'Confirm Inwarding'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Success Dialog */}
      <Dialog open={showSuccessDialog} onClose={() => setShowSuccessDialog(false)}>
        <DialogTitle>Inventory Movement Completed</DialogTitle>
        <DialogContent>
          <Typography component="div" sx={{ whiteSpace: 'pre-line' }}>
            {successMessage}
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowSuccessDialog(false)}>Close</Button>
          <Button 
            onClick={() => {
              setShowSuccessDialog(false);
              onSave();
            }} 
            variant="contained"
          >
            OK
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default InwardingForm;