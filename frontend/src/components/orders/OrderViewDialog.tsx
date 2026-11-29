import React, { useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  Tooltip,
  Typography,
} from '@mui/material';
import {
  Close as CloseIcon,
  Delete as DeleteIcon,
  Download as DownloadIcon,
  Edit as EditIcon,
  InsertDriveFile as FileIcon,
} from '@mui/icons-material';
import SecondaryOrderForm from './SecondaryOrderForm';
import { ChargePanel } from './ChargeInfo';
import { ordersApiService } from '../../services/ordersApi';

interface Attachment {
  attachment_id: number;
  file_name: string | null;
  content_type: string | null;
  available: boolean;
}

interface OrderViewDialogProps {
  open: boolean;
  order: any | null; // full order (header + details) from GET /secondary-orders/<id>
  onClose: () => void;
  onEdit: () => void;
  onDeleted: () => void;
}

/**
 * Order + invoice side by side: the order (read-only) on the left, its attached
 * invoice PDF / scan on the right, with Edit, Download and Delete.
 */
const OrderViewDialog: React.FC<OrderViewDialogProps> = ({ open, order, onClose, onEdit, onDeleted }) => {
  const orderId: number | undefined = order?.order_no ?? order?.id;
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [selected, setSelected] = useState<Attachment | null>(null);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingFile, setLoadingFile] = useState(false);
  const [fileError, setFileError] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');

  const canDelete = !order?.trip_assigned && (order?.status || 'Accepted') === 'Accepted';

  // Load the order's attachment list
  useEffect(() => {
    if (!open || !orderId) return;
    let cancelled = false;
    setAttachments([]);
    setSelected(null);
    setDeleteError('');
    setLoadingList(true);
    ordersApiService
      .getOrderAttachments(orderId)
      .then((res: any) => {
        if (cancelled) return;
        const list: Attachment[] = res.data || [];
        setAttachments(list);
        setSelected(list.find((a) => a.available) || list[0] || null);
      })
      .catch(() => !cancelled && setAttachments([]))
      .finally(() => !cancelled && setLoadingList(false));
    return () => {
      cancelled = true;
    };
  }, [open, orderId]);

  // Load the selected file as a blob URL (the file endpoint needs the auth header)
  useEffect(() => {
    let url: string | null = null;
    let cancelled = false;
    setFileUrl(null);
    setFileError('');
    if (!orderId || !selected || !selected.available) return;
    setLoadingFile(true);
    ordersApiService
      .getOrderAttachmentBlob(orderId, selected.attachment_id)
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setFileUrl(url);
      })
      .catch((e) => !cancelled && setFileError(e.message || 'Could not load the file'))
      .finally(() => !cancelled && setLoadingFile(false));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [orderId, selected]);

  const handleDownload = () => {
    if (!fileUrl || !selected) return;
    const a = document.createElement('a');
    a.href = fileUrl;
    a.download = selected.file_name || `order-${orderId}-attachment`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const handleDelete = async () => {
    if (!orderId) return;
    setDeleting(true);
    setDeleteError('');
    try {
      const res: any = await ordersApiService.deleteSecondaryOrder(orderId);
      if (res.isSuccess) {
        setConfirmDelete(false);
        onDeleted();
      } else {
        setDeleteError(res.message || 'Delete failed');
      }
    } catch (e: any) {
      setDeleteError(e.message || 'Delete failed');
    } finally {
      setDeleting(false);
    }
  };

  const isPdf = selected?.content_type === 'application/pdf';
  const isImage = !!selected?.content_type?.startsWith('image/');

  const renderFile = () => {
    if (loadingList || loadingFile) {
      return (
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%' }}>
          <CircularProgress />
        </Box>
      );
    }
    if (attachments.length === 0) {
      return <Placeholder text="No invoice is attached to this order." />;
    }
    if (selected && !selected.available) {
      return (
        <Placeholder text="This order's invoice is stored only on the live system and hasn't been copied to this database." />
      );
    }
    if (fileError) return <Placeholder text={fileError} />;
    if (!fileUrl) return null;
    if (isPdf) {
      return <iframe title="Invoice" src={fileUrl} style={{ width: '100%', height: '100%', border: 0 }} />;
    }
    if (isImage) {
      return (
        <Box sx={{ height: '100%', overflow: 'auto', textAlign: 'center', bgcolor: 'grey.100' }}>
          <img src={fileUrl} alt={selected?.file_name || 'Invoice'} style={{ maxWidth: '100%' }} />
        </Box>
      );
    }
    return <Placeholder text="This file type can't be shown here; use Download to open it." />;
  };

  return (
    <>
      <Dialog open={open} onClose={onClose} maxWidth="xl" fullWidth PaperProps={{ sx: { height: '92vh' } }}>
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1, py: 1.5, borderBottom: 1, borderColor: 'divider' }}>
          <Typography variant="h6" sx={{ flexGrow: 1 }}>
            {order?.order_number || 'Order'}
            {order?.status && (
              <Chip label={order.status} size="small" variant="outlined" sx={{ ml: 1.5, verticalAlign: 'middle' }} />
            )}
          </Typography>
          <Button startIcon={<EditIcon />} onClick={onEdit} disabled={!order}>
            Edit
          </Button>
          <Button startIcon={<DownloadIcon />} onClick={handleDownload} disabled={!fileUrl}>
            Download
          </Button>
          <Tooltip title={canDelete ? '' : 'Only Accepted orders that are not on a trip can be deleted'}>
            <span>
              <Button
                color="error"
                startIcon={<DeleteIcon />}
                onClick={() => setConfirmDelete(true)}
                disabled={!order || !canDelete}
              >
                Delete
              </Button>
            </span>
          </Tooltip>
          <Button startIcon={<CloseIcon />} onClick={onClose}>
            Close
          </Button>
        </DialogTitle>
        <DialogContent sx={{ p: 0, display: 'flex', flexDirection: { xs: 'column', md: 'row' }, overflow: 'hidden' }}>
          {/* Order (read-only) */}
          <Box sx={{ flex: { md: '0 0 50%' }, overflow: 'auto', borderRight: { md: 1 }, borderColor: 'divider' }}>
            {order?.charge && (
              <Box sx={{ px: 2, pt: 2 }}><ChargePanel charge={order.charge} /></Box>
            )}
            {order && (
              <SecondaryOrderForm
                key={`view-${orderId}`}
                editMode={true}
                viewOnly={true}
                existingOrder={order}
              />
            )}
          </Box>
          {/* Invoice */}
          <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 300 }}>
            {attachments.length > 1 && (
              <Stack direction="row" spacing={1} sx={{ p: 1, borderBottom: 1, borderColor: 'divider', flexWrap: 'wrap' }}>
                {attachments.map((a, i) => (
                  <Chip
                    key={a.attachment_id}
                    icon={<FileIcon />}
                    label={a.file_name || `File ${i + 1} (not in this database)`}
                    color={selected?.attachment_id === a.attachment_id ? 'primary' : 'default'}
                    variant={a.available ? 'filled' : 'outlined'}
                    onClick={() => setSelected(a)}
                    size="small"
                  />
                ))}
              </Stack>
            )}
            <Box sx={{ flex: 1, minHeight: 0 }}>{renderFile()}</Box>
          </Box>
        </DialogContent>
      </Dialog>

      <Dialog open={confirmDelete} onClose={() => !deleting && setConfirmDelete(false)}>
        <DialogTitle>Delete order {order?.order_number}?</DialogTitle>
        <DialogContent>
          <Typography variant="body2">
            The order, its line items and its attachment links will be permanently removed. This can't be undone.
          </Typography>
          {deleteError && (
            <Alert severity="error" sx={{ mt: 2 }}>
              {deleteError}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmDelete(false)} disabled={deleting}>
            Cancel
          </Button>
          <Button
            color="error"
            variant="contained"
            onClick={handleDelete}
            disabled={deleting}
            startIcon={deleting ? <CircularProgress size={16} /> : <DeleteIcon />}
          >
            Delete
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
};

const Placeholder: React.FC<{ text: string }> = ({ text }) => (
  <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', p: 4 }}>
    <Stack alignItems="center" spacing={1}>
      <FileIcon sx={{ fontSize: 48, color: 'grey.400' }} />
      <Typography variant="body2" color="text.secondary" align="center">
        {text}
      </Typography>
    </Stack>
  </Box>
);

export default OrderViewDialog;
