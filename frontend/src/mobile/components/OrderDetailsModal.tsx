import React, { useState, useEffect } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Box,
  Typography,
  Button,
  TextField,
  Stack,
  Divider,
  Card,
  CardContent,
  Chip,
  IconButton,
  Alert,
  CircularProgress,
  Avatar
} from '@mui/material';
import {
  Close as CloseIcon,
  LocalShipping as DeliveryIcon,
  Inventory as InventoryIcon,
  Store as StoreIcon,
  Check as CheckIcon
} from '@mui/icons-material';
import { mobileApi } from '../services/mobileApi';

interface OrderItem {
  order_detail_no: number;
  product_id: number;
  product_name: string;
  qty: number;
  actual_qty: number;
  unit_price: number;
  batch_code: string;
  mfg_date: string | null;
  exp_date: string | null;
}

interface OrderDetails {
  order_no: number;
  order_number: string;
  order_status: string;
  booking_date: string;
  delivery_reqd_date: string;
  brand_name: string;
  store_id: number;
  store_name: string;
  store_address: string;
  store_locality: string;
  order_city: string;
  invoice_id: string;
  invoice_amount: number;
  items: OrderItem[];
  total_items: number;
  total_qty: number;
}

interface OrderDetailsModalProps {
  open: boolean;
  orderId: number | null;
  onClose: () => void;
  onDeliveryConfirmed: (orderId: number) => void;
}

const OrderDetailsModal: React.FC<OrderDetailsModalProps> = ({
  open,
  orderId,
  onClose,
  onDeliveryConfirmed
}) => {
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [orderDetails, setOrderDetails] = useState<OrderDetails | null>(null);
  const [editedQuantities, setEditedQuantities] = useState<{ [key: number]: number }>({});
  const [notes, setNotes] = useState('');

  // Load order details when modal opens
  useEffect(() => {
    if (open && orderId) {
      loadOrderDetails();
    } else {
      // Reset state when modal closes
      setOrderDetails(null);
      setEditedQuantities({});
      setNotes('');
      setError(null);
    }
  }, [open, orderId]);

  const loadOrderDetails = async () => {
    if (!orderId) return;

    setLoading(true);
    setError(null);

    try {
      const response = await mobileApi.getOrderDetails(orderId);
      
      if (response.isSuccess && response.data) {
        setOrderDetails(response.data);
        
        // Initialize edited quantities with actual_qty from backend
        const initialQty: { [key: number]: number } = {};
        response.data.items.forEach((item: OrderItem) => {
          initialQty[item.order_detail_no] = item.actual_qty;
        });
        setEditedQuantities(initialQty);
      } else {
        setError(response.message || 'Failed to load order details');
      }
    } catch (err: any) {
      console.error('Error loading order details:', err);
      setError(err.response?.data?.message || 'Failed to load order details');
    } finally {
      setLoading(false);
    }
  };

  const handleQuantityChange = (detailNo: number, value: string) => {
    const numValue = parseInt(value) || 0;
    setEditedQuantities(prev => ({
      ...prev,
      [detailNo]: numValue
    }));
  };

  const handleConfirmDelivery = async () => {
    if (!orderId || !orderDetails) return;

    setSubmitting(true);
    setError(null);

    try {
      // Build items array for API
      const items = orderDetails.items.map(item => ({
        order_detail_no: item.order_detail_no,
        actual_qty: editedQuantities[item.order_detail_no] ?? item.actual_qty
      }));

      const response = await mobileApi.deliverOrder(orderId, items, notes);

      if (response.isSuccess) {
        // Notify parent component
        onDeliveryConfirmed(orderId);
        onClose();
      } else {
        setError(response.message || 'Failed to confirm delivery');
      }
    } catch (err: any) {
      console.error('Error confirming delivery:', err);
      setError(err.response?.data?.message || 'Failed to confirm delivery');
    } finally {
      setSubmitting(false);
    }
  };

  const getTotalActualQty = () => {
    if (!orderDetails) return 0;
    return orderDetails.items.reduce((sum, item) => {
      return sum + (editedQuantities[item.order_detail_no] ?? item.actual_qty);
    }, 0);
  };

  return (
    <Dialog 
      open={open} 
      onClose={onClose}
      maxWidth="sm"
      fullWidth
      fullScreen
      PaperProps={{
        sx: {
          maxWidth: '480px',
          margin: '0 auto',
          backgroundColor: '#f5f5f5'
        }
      }}
    >
      {/* Header */}
      <DialogTitle sx={{ 
        backgroundColor: '#1976d2', 
        color: 'white',
        py: 2
      }}>
        <Stack direction="row" alignItems="center" spacing={2}>
          <IconButton
            edge="start"
            color="inherit"
            onClick={onClose}
            disabled={submitting}
          >
            <CloseIcon />
          </IconButton>
          <Box sx={{ flex: 1 }}>
            <Typography variant="h6" sx={{ fontWeight: 600 }}>
              Order Details
            </Typography>
            {orderDetails && (
              <Typography variant="caption" sx={{ opacity: 0.9 }}>
                Invoice: {orderDetails.order_number}
              </Typography>
            )}
          </Box>
          {orderDetails && (
            <Chip
              label={orderDetails.order_status}
              size="small"
              sx={{
                backgroundColor: 'rgba(255,255,255,0.2)',
                color: 'white',
                fontWeight: 600
              }}
            />
          )}
        </Stack>
      </DialogTitle>

      <DialogContent sx={{ p: 0 }}>
        {/* Loading State */}
        {loading && (
          <Box sx={{ textAlign: 'center', py: 4 }}>
            <CircularProgress />
            <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
              Loading order details...
            </Typography>
          </Box>
        )}

        {/* Error State */}
        {error && (
          <Box sx={{ p: 2 }}>
            <Alert severity="error" onClose={() => setError(null)}>
              {error}
            </Alert>
          </Box>
        )}

        {/* Order Details */}
        {!loading && orderDetails && (
          <Box sx={{ pb: 2 }}>
            {/* Store Information */}
            <Card elevation={0} sx={{ mb: 2, borderRadius: 0 }}>
              <CardContent>
                <Stack direction="row" alignItems="center" spacing={2} sx={{ mb: 2 }}>
                  <Avatar sx={{ backgroundColor: '#1976d2' }}>
                    <StoreIcon />
                  </Avatar>
                  <Box sx={{ flex: 1 }}>
                    <Typography variant="subtitle1" fontWeight={600}>
                      {orderDetails.store_name}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      {orderDetails.store_locality}, {orderDetails.order_city}
                    </Typography>
                  </Box>
                </Stack>
                <Divider sx={{ my: 1 }} />
                <Stack spacing={0.5}>
                  <Stack direction="row" justifyContent="space-between">
                    <Typography variant="body2" color="text.secondary">Brand:</Typography>
                    <Typography variant="body2" fontWeight={500}>{orderDetails.brand_name}</Typography>
                  </Stack>
                  <Stack direction="row" justifyContent="space-between">
                    <Typography variant="body2" color="text.secondary">Invoice Amount:</Typography>
                    <Typography variant="body2" fontWeight={500} color="primary">
                      ₹{orderDetails.invoice_amount.toLocaleString()}
                    </Typography>
                  </Stack>
                  <Stack direction="row" justifyContent="space-between">
                    <Typography variant="body2" color="text.secondary">Delivery Date:</Typography>
                    <Typography variant="body2" fontWeight={500}>
                      {orderDetails.delivery_reqd_date}
                    </Typography>
                  </Stack>
                </Stack>
              </CardContent>
            </Card>

            {/* Summary */}
            <Box sx={{ px: 2, mb: 2 }}>
              <Stack direction="row" spacing={2} justifyContent="space-around">
                <Box sx={{ textAlign: 'center' }}>
                  <Typography variant="h5" color="primary" fontWeight={700}>
                    {orderDetails.total_items}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Products
                  </Typography>
                </Box>
                <Box sx={{ textAlign: 'center' }}>
                  <Typography variant="h5" color="text.secondary" fontWeight={700}>
                    {orderDetails.total_qty}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Planned Qty
                  </Typography>
                </Box>
                <Box sx={{ textAlign: 'center' }}>
                  <Typography variant="h5" color="success.main" fontWeight={700}>
                    {getTotalActualQty()}
                  </Typography>
                  <Typography variant="caption" color="text.secondary">
                    Actual Qty
                  </Typography>
                </Box>
              </Stack>
            </Box>

            {/* Products List */}
            <Box sx={{ px: 2 }}>
              <Typography variant="subtitle2" fontWeight={600} sx={{ mb: 1 }}>
                Products
              </Typography>
              <Stack spacing={1.5}>
                {orderDetails.items.map((item) => (
                  <Card key={item.order_detail_no} elevation={2} sx={{ borderRadius: 2 }}>
                    <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
                      <Stack spacing={1.5}>
                        <Box>
                          <Typography variant="body1" fontWeight={500}>
                            {item.product_name}
                          </Typography>
                          <Stack direction="row" spacing={1} sx={{ mt: 0.5 }}>
                            {item.batch_code && (
                              <Chip
                                label={`Batch: ${item.batch_code}`}
                                size="small"
                                variant="outlined"
                                sx={{ height: 20, fontSize: '0.7rem' }}
                              />
                            )}
                            {item.exp_date && (
                              <Chip
                                label={`Exp: ${item.exp_date}`}
                                size="small"
                                variant="outlined"
                                sx={{ height: 20, fontSize: '0.7rem' }}
                              />
                            )}
                          </Stack>
                        </Box>

                        <Stack direction="row" spacing={2} alignItems="center">
                          <Box sx={{ flex: 1 }}>
                            <Typography variant="caption" color="text.secondary">
                              Planned Qty
                            </Typography>
                            <Typography variant="h6" fontWeight={600}>
                              {item.qty}
                            </Typography>
                          </Box>

                          <Box sx={{ flex: 1 }}>
                            <Typography variant="caption" color="text.secondary">
                              Actual Qty *
                            </Typography>
                            <TextField
                              type="number"
                              size="small"
                              value={editedQuantities[item.order_detail_no] ?? item.actual_qty}
                              onChange={(e) => handleQuantityChange(item.order_detail_no, e.target.value)}
                              disabled={submitting || orderDetails.order_status === 'Delivered'}
                              inputProps={{ min: 0 }}
                              sx={{
                                '& .MuiOutlinedInput-root': {
                                  fontWeight: 600,
                                  fontSize: '1.25rem'
                                }
                              }}
                            />
                          </Box>

                          <Box sx={{ flex: 1, textAlign: 'right' }}>
                            <Typography variant="caption" color="text.secondary">
                              Amount
                            </Typography>
                            <Typography variant="body1" fontWeight={600}>
                              ₹{(item.unit_price * (editedQuantities[item.order_detail_no] ?? item.actual_qty)).toFixed(2)}
                            </Typography>
                          </Box>
                        </Stack>
                      </Stack>
                    </CardContent>
                  </Card>
                ))}
              </Stack>
            </Box>

            {/* Delivery Notes */}
            {orderDetails.order_status !== 'Delivered' && (
              <Box sx={{ px: 2, mt: 2 }}>
                <TextField
                  label="Delivery Notes (Optional)"
                  multiline
                  rows={3}
                  fullWidth
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  disabled={submitting}
                  placeholder="Add any comments or remarks about this delivery..."
                  sx={{ backgroundColor: 'white' }}
                />
              </Box>
            )}
          </Box>
        )}
      </DialogContent>

      {/* Actions */}
      {!loading && orderDetails && orderDetails.order_status !== 'Delivered' && (
        <DialogActions sx={{ p: 2, backgroundColor: 'white', borderTop: '1px solid #e0e0e0' }}>
          <Button
            onClick={onClose}
            disabled={submitting}
            sx={{ flex: 1 }}
          >
            Cancel
          </Button>
          <Button
            variant="contained"
            onClick={handleConfirmDelivery}
            disabled={submitting}
            startIcon={submitting ? <CircularProgress size={20} /> : <CheckIcon />}
            sx={{ flex: 2 }}
          >
            {submitting ? 'Confirming...' : 'Confirm Delivery'}
          </Button>
        </DialogActions>
      )}
    </Dialog>
  );
};

export default OrderDetailsModal;
