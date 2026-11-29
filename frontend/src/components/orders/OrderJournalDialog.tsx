import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  CircularProgress,
  Dialog,
  DialogContent,
  DialogTitle,
  IconButton,
  InputAdornment,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from '@mui/material';
import { Close as CloseIcon, History as JournalIcon, Search as SearchIcon } from '@mui/icons-material';
import { ordersApiService } from '../../services/ordersApi';

export interface JournalTarget {
  orderType: 'Secondary' | 'Primary';
  orderNo: number; // internal order no (secondary) or primary_order_id (primary)
  orderNumber?: string; // display number, e.g. S-11-2026-8620
}

interface JournalEntry {
  journal_no: number;
  date_time: string | null;
  description: string;
}

const formatDate = (iso: string | null) => {
  if (!iso) return '-';
  const d = new Date(iso);
  return d.toLocaleString('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
  });
};

/** Order traceability: the order's journal (booked, trip assigned, dispatched, delivered, ...), as in the live system. */
const OrderJournalDialog: React.FC<{ target: JournalTarget | null; onClose: () => void }> = ({ target, onClose }) => {
  const [entries, setEntries] = useState<JournalEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');

  useEffect(() => {
    if (!target) return;
    let cancelled = false;
    setEntries([]);
    setError('');
    setSearch('');
    setLoading(true);
    ordersApiService
      .getOrderJournal(target.orderType, target.orderNo)
      .then((res: any) => !cancelled && setEntries(res.data || []))
      .catch((e: any) => !cancelled && setError(e.message || 'Could not load the journal'))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [target]);

  const shown = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) => `${formatDate(e.date_time)} ${e.description}`.toLowerCase().includes(q));
  }, [entries, search]);

  return (
    <Dialog open={!!target} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1, pr: 1 }}>
        <JournalIcon color="primary" />
        <Box sx={{ flexGrow: 1 }}>
          Order Journal
          <Typography variant="body2" color="text.secondary">
            {target?.orderType} order {target?.orderNumber || target?.orderNo}
          </Typography>
        </Box>
        <IconButton onClick={onClose} aria-label="Close journal">
          <CloseIcon />
        </IconButton>
      </DialogTitle>
      <DialogContent dividers>
        <TextField
          size="small"
          fullWidth
          placeholder="Search…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          sx={{ mb: 2 }}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <SearchIcon fontSize="small" />
              </InputAdornment>
            ),
          }}
        />
        {loading ? (
          <Box sx={{ textAlign: 'center', py: 4 }}>
            <CircularProgress size={28} />
          </Box>
        ) : error ? (
          <Alert severity="error">{error}</Alert>
        ) : entries.length === 0 ? (
          <Alert severity="info">No journal entries for this order.</Alert>
        ) : (
          <TableContainer sx={{ border: 1, borderColor: 'divider', borderRadius: 1 }}>
            <Table size="small">
              <TableHead>
                <TableRow sx={{ bgcolor: 'primary.50' }}>
                  <TableCell sx={{ fontWeight: 600, width: 210 }}>Date</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>Description</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {shown.map((e) => (
                  <TableRow key={e.journal_no} hover>
                    <TableCell sx={{ whiteSpace: 'nowrap', fontSize: '0.8rem' }}>{formatDate(e.date_time)}</TableCell>
                    <TableCell sx={{ fontSize: '0.85rem' }}>{e.description}</TableCell>
                  </TableRow>
                ))}
                {shown.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={2} align="center" sx={{ color: 'text.secondary' }}>
                      No entries match "{search}"
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </TableContainer>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default OrderJournalDialog;
