import React, { useCallback, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import {
  Alert,
  Box,
  Chip,
  CircularProgress,
  FormControl,
  FormControlLabel,
  InputAdornment,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
  IconButton,
} from '@mui/material';
import {
  Close as CloseIcon,
  LocalShipping as TruckIcon,
  Search as SearchIcon,
  WarningAmber as WarningIcon,
} from '@mui/icons-material';
import { tripPlanningService, PlanningWarehouse } from '../../services/tripPlanningService';
import TripDetailDialog, { STATE_COLORS, fmtTripDate } from './TripDetailDialog';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';
const STATES = ['Planned', 'Loaded out', 'On route', 'Delivered', 'Completed', 'Empty', 'Cancelled'];

const localDate = (offsetDays: number) => {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

interface TripRow {
  trip_id: number;
  trip_date: string | null;
  city: string | null;
  trip_type: string | null;
  vehicle_id: string | null;
  warehouse_id?: number | null;
  warehouse_name?: string | null;
  vehicle_name?: string | null;
  regn_no?: string | null;
  driver: string | null;
  state: string;
  secondary_orders: number;
  secondary_qty: number;
  delivered: number;
  completed: number;
  brands: number;
  stores: number;
  primary_orders: number;
  warehouse_orders: number;
  warehouse_loaded: number;
  attention: string[];
  matched_on?: string | null;
}

/** Review trips: past, today's and planned, with their state worked out from their orders. Read-only. */
const TripsPage: React.FC = () => {
  const [from, setFrom] = useState(localDate(-7));
  const [to, setTo] = useState(localDate(7));
  const [warehouse, setWarehouse] = useState('All');   // warehouse_id, or All
  const [stateFilter, setStateFilter] = useState('All');
  const [attentionOnly, setAttentionOnly] = useState(false);
  const [searchText, setSearchText] = useState('');
  const [activeSearch, setActiveSearch] = useState('');
  const [warehouses, setWarehouses] = useState<PlanningWarehouse[]>([]);
  const [trips, setTrips] = useState<TripRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [openTrip, setOpenTrip] = useState<number | null>(null);

  useEffect(() => {
    tripPlanningService.getWarehouses().then(setWarehouses).catch(() => undefined);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params: Record<string, string> = activeSearch
        ? { search: activeSearch }
        : { start_date: from, end_date: to, warehouse_id: warehouse, state: stateFilter, attention: attentionOnly ? '1' : '0' };
      const r = await axios.get(`${API_BASE_URL}/trips`, {
        params,
        headers: { Authorization: `Bearer ${localStorage.getItem('access_token') || ''}` },
      });
      setTrips(r.data.data || []);
    } catch (e: any) {
      setError(e?.response?.data?.message || e.message);
      setTrips([]);
    } finally {
      setLoading(false);
    }
  }, [from, to, warehouse, stateFilter, attentionOnly, activeSearch]);

  useEffect(() => {
    load();
  }, [load]);

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    trips.forEach((t) => (c[t.state] = (c[t.state] || 0) + 1));
    return c;
  }, [trips]);

  const clearSearch = () => {
    setSearchText('');
    setActiveSearch('');
  };

  return (
    <Box sx={{ p: 3 }}>
      <Paper sx={{ p: 2, mb: 3 }}>
        <Box display="flex" alignItems="center" justifyContent="space-between" flexWrap="wrap" gap={2} mb={2}>
          <Box display="flex" alignItems="center" gap={1}>
            <TruckIcon color="primary" />
            <Typography variant="h4" component="h1">
              Trips
            </Typography>
            <Typography variant="subtitle2" color="text.secondary" sx={{ ml: 1 }}>
              Review trips and everything on them. State is worked out from each trip's orders.
            </Typography>
          </Box>
          <TextField
            size="small"
            placeholder="Search all trips: trip, order, invoice, store…"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') setActiveSearch(searchText.trim());
              if (e.key === 'Escape') clearSearch();
            }}
            sx={{ width: 330 }}
            InputProps={{
              startAdornment: (
                <InputAdornment position="start">
                  <SearchIcon fontSize="small" />
                </InputAdornment>
              ),
              endAdornment: searchText ? (
                <InputAdornment position="end">
                  <IconButton size="small" onClick={clearSearch} aria-label="Clear search">
                    <CloseIcon fontSize="small" />
                  </IconButton>
                </InputAdornment>
              ) : undefined,
            }}
            inputProps={{
              'aria-label':
                'Search all trips by trip number, vehicle name or registration, driver, warehouse, city, order number, invoice number, store, brand or locality',
            }}
          />
        </Box>
        <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap" useFlexGap>
          <TextField size="small" type="date" label="From" value={from} onChange={(e) => setFrom(e.target.value)} InputLabelProps={{ shrink: true }} disabled={!!activeSearch} />
          <TextField size="small" type="date" label="To" value={to} onChange={(e) => setTo(e.target.value)} InputLabelProps={{ shrink: true }} disabled={!!activeSearch} />
          <FormControl size="small" sx={{ minWidth: 200 }} disabled={!!activeSearch}>
            <InputLabel>Warehouse</InputLabel>
            <Select label="Warehouse" value={warehouse} onChange={(e) => setWarehouse(e.target.value)}>
              <MenuItem value="All">All warehouses</MenuItem>
              {warehouses.map((w) => (
                <MenuItem key={w.warehouse_id} value={String(w.warehouse_id)}>
                  {w.label}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControl size="small" sx={{ minWidth: 150 }} disabled={!!activeSearch}>
            <InputLabel>State</InputLabel>
            <Select label="State" value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
              <MenuItem value="All">All states</MenuItem>
              {STATES.map((s) => (
                <MenuItem key={s} value={s}>
                  {s}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControlLabel
            control={<Switch checked={attentionOnly} onChange={(e) => setAttentionOnly(e.target.checked)} disabled={!!activeSearch} />}
            label="Needs attention"
          />
          <Box sx={{ flexGrow: 1 }} />
          {STATES.filter((s) => counts[s]).map((s) => (
            <Chip key={s} size="small" color={STATE_COLORS[s]} variant="outlined" label={`${counts[s]} ${s}`} />
          ))}
        </Stack>
      </Paper>

      {activeSearch && (
        <Alert severity="info" sx={{ mb: 2 }} onClose={clearSearch}>
          {loading ? `Searching all dates for "${activeSearch}"…` : `${trips.length} trip(s) matching "${activeSearch}" across all dates, cities and states (trip, vehicle, driver, city, order, invoice, store, brand or locality). Press Esc or close this to go back to your filters.`}
        </Alert>
      )}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      <TableContainer component={Paper}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              <TableCell>Trip</TableCell>
              <TableCell>Date</TableCell>
              <TableCell>Warehouse</TableCell>
              <TableCell>Vehicle</TableCell>
              <TableCell>Driver</TableCell>
              <TableCell>State</TableCell>
              <TableCell align="right">Orders</TableCell>
              <TableCell align="right">Stores</TableCell>
              <TableCell align="right">Units</TableCell>
              <TableCell align="right">Delivered</TableCell>
              <TableCell align="right">Loaded</TableCell>
              {activeSearch && <TableCell>Matched on</TableCell>}
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={13} align="center" sx={{ py: 5 }}>
                  <CircularProgress size={28} />
                </TableCell>
              </TableRow>
            ) : trips.length === 0 ? (
              <TableRow>
                <TableCell colSpan={13} align="center" sx={{ py: 5, color: 'text.secondary' }}>
                  No trips match these filters.
                </TableCell>
              </TableRow>
            ) : (
              trips.map((t) => (
                <TableRow key={t.trip_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpenTrip(t.trip_id)}>
                  <TableCell sx={{ fontWeight: 600, color: 'primary.main' }}>{t.trip_id}</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{fmtTripDate(t.trip_date)}</TableCell>
                  <TableCell>
                    {t.warehouse_name || '-'}
                    {t.city && <Typography variant="caption" color="text.secondary" display="block">{t.city}</Typography>}
                  </TableCell>
                  <TableCell>
                    {t.vehicle_id ? (
                      <>
                        {t.vehicle_name || t.vehicle_id}
                        {t.regn_no && <Typography variant="caption" color="text.secondary" display="block">{t.regn_no}</Typography>}
                      </>
                    ) : '-'}
                  </TableCell>
                  <TableCell sx={{ color: t.driver ? 'text.primary' : 'text.secondary' }}>{t.driver || '-'}</TableCell>
                  <TableCell>
                    <Chip size="small" color={STATE_COLORS[t.state] || 'default'} label={t.state} />
                  </TableCell>
                  <TableCell align="right">
                    {t.secondary_orders}
                    {t.primary_orders ? ` + ${t.primary_orders}P` : ''}
                  </TableCell>
                  <TableCell align="right">{t.stores}</TableCell>
                  <TableCell align="right">{t.secondary_qty.toLocaleString('en-IN')}</TableCell>
                  <TableCell align="right">
                    {t.secondary_orders ? `${t.delivered + t.completed}/${t.secondary_orders}` : '-'}
                  </TableCell>
                  <TableCell align="right">{t.warehouse_orders ? `${t.warehouse_loaded}/${t.warehouse_orders}` : '-'}</TableCell>
                  {activeSearch && (
                    <TableCell sx={{ fontSize: '0.75rem', color: 'text.secondary', maxWidth: 260 }}>{t.matched_on || '-'}</TableCell>
                  )}
                  <TableCell>
                    {t.attention.length > 0 && (
                      <Tooltip title={t.attention.join(' · ')}>
                        <WarningIcon fontSize="small" color="warning" />
                      </Tooltip>
                    )}
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </TableContainer>
      <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
        Delivered = orders delivered or completed. Loaded = warehouse orders loaded out. Up to 1,000 trips are shown; narrow the dates for more.
      </Typography>

      <TripDetailDialog tripId={openTrip} onClose={() => setOpenTrip(null)} />
    </Box>
  );
};

export default TripsPage;
