import React, { useCallback, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import {
  Alert,
  Box,
  Button,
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
  kind?: 'distribution' | 'intra' | 'inter';
  source?: 'live' | 'colo' | 'excel';
  trip_no?: string | null;
  brand_name?: string | null;
  vendor_name?: string | null;
  size_name?: string | null;
  from_name?: string | null;
  to_name?: string | null;
  dup_of?: number | null;
  dup_status?: string | null;
  amount?: number | null;
}

interface DupRow {
  trip_id: number;
  trip_no: string;
  trip_date: string;
  brand: string;
  city: string;
  kind: string;
  size: string | null;
  vendor: string | null;
  from: string | null;
  to: string | null;
  amount: number | null;
  cost: number | null;
  dup_trip_id: number;
  dup_vehicle_id: string | null;
  dup_vehicle_name: string | null;
  dup_source: string;
  dup_orders: number;
  dup_stores: string | null;
}

const KIND_LABEL: Record<string, string> = { distribution: 'Distribution', intra: 'Intra-city', inter: 'Inter-city' };
const SOURCE_LABEL: Record<string, string> = { live: 'Live', colo: 'CoLo', excel: 'Excel' };
const authHeaders = () => ({ Authorization: `Bearer ${localStorage.getItem('access_token') || ''}` });

/** Imported trips that may be the same run as a distribution trip (same date, city, customer): decide each. */
const DuplicateReview: React.FC<{ onChanged: () => void; onOpen: (id: number) => void }> = ({ onChanged, onOpen }) => {
  const [rows, setRows] = useState<DupRow[]>([]);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState('');
  const load = useCallback(() => {
    axios.get(`${API_BASE_URL}/trips/duplicates`, { headers: authHeaders() })
      .then((r) => setRows(r.data.data || []))
      .catch((e) => setError(e?.response?.data?.message || e.message));
  }, []);
  useEffect(() => load(), [load]);
  const decide = async (id: number, decision: 'same_trip' | 'different') => {
    setBusy(id);
    setError('');
    try {
      await axios.post(`${API_BASE_URL}/trips/${id}/duplicate`, { decision }, { headers: authHeaders() });
      load();
      onChanged();
    } catch (e: any) {
      setError(e?.response?.data?.message || e.message);
    } finally {
      setBusy(null);
    }
  };
  if (!rows.length && !error) return null;
  return (
    <Paper sx={{ p: 2, mb: 3 }}>
      <Typography variant="subtitle1" sx={{ fontWeight: 600 }}>
        Possible duplicates ({rows.length})
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        An imported trip on the same date and city as a distribution trip carrying the same customer's orders.
        Same trip: the sheet's details (vendor, size, amounts) go onto the distribution trip and the imported one is cancelled.
      </Typography>
      {error && <Alert severity="error" sx={{ mb: 1 }}>{error}</Alert>}
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Date</TableCell>
            <TableCell>Customer · city</TableCell>
            <TableCell>Imported trip</TableCell>
            <TableCell>Distribution trip</TableCell>
            <TableCell align="right">Decide</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((d) => (
            <TableRow key={d.trip_id}>
              <TableCell sx={{ whiteSpace: 'nowrap' }}>{fmtTripDate(d.trip_date)}</TableCell>
              <TableCell sx={{ fontSize: '0.8rem' }}>{d.brand} · {d.city}</TableCell>
              <TableCell sx={{ fontSize: '0.8rem' }}>
                <Box component="span" sx={{ color: 'primary.main', cursor: 'pointer', fontWeight: 600 }} onClick={() => onOpen(d.trip_id)}>{d.trip_no}</Box>
                {` ${KIND_LABEL[d.kind] || d.kind} · ${d.from || '?'} → ${d.to || '?'}`}
                <Typography variant="caption" color="text.secondary" display="block">
                  {[d.size, d.vendor, d.amount != null ? `₹${d.amount.toLocaleString('en-IN')}` : null].filter(Boolean).join(' · ')}
                </Typography>
              </TableCell>
              <TableCell sx={{ fontSize: '0.8rem' }}>
                <Box component="span" sx={{ color: 'primary.main', cursor: 'pointer', fontWeight: 600 }} onClick={() => onOpen(d.dup_trip_id)}>{d.dup_trip_id}</Box>
                {` ${d.dup_vehicle_name || d.dup_vehicle_id || 'no vehicle'} · ${d.dup_orders} order(s)`}
                {d.dup_stores && <Typography variant="caption" color="text.secondary" display="block">{d.dup_stores}</Typography>}
              </TableCell>
              <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                <Button size="small" variant="outlined" disabled={busy === d.trip_id} onClick={() => decide(d.trip_id, 'same_trip')}>Same trip</Button>
                <Button size="small" sx={{ ml: 1 }} disabled={busy === d.trip_id} onClick={() => decide(d.trip_id, 'different')}>Different</Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
};

/** Review trips: past, today's and planned, with their state worked out from their orders. Read-only. */
const TripsPage: React.FC = () => {
  const [from, setFrom] = useState(localDate(-7));
  const [to, setTo] = useState(localDate(7));
  const [warehouse, setWarehouse] = useState('All');   // warehouse_id, or All
  const [stateFilter, setStateFilter] = useState('All');
  const [kindFilter, setKindFilter] = useState('All');
  const [sourceFilter, setSourceFilter] = useState('All');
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
        : { start_date: from, end_date: to, warehouse_id: warehouse, state: stateFilter, kind: kindFilter, source: sourceFilter,
            attention: attentionOnly ? '1' : '0' };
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
  }, [from, to, warehouse, stateFilter, kindFilter, sourceFilter, attentionOnly, activeSearch]);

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
              Every trip: distribution (live and CoLo) and intra / inter-city trips (Trip Board, Excel imports).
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
          <FormControl size="small" sx={{ minWidth: 140 }} disabled={!!activeSearch}>
            <InputLabel>Kind</InputLabel>
            <Select label="Kind" value={kindFilter} onChange={(e) => setKindFilter(e.target.value)}>
              <MenuItem value="All">All kinds</MenuItem>
              {Object.entries(KIND_LABEL).map(([k, l]) => <MenuItem key={k} value={k}>{l}</MenuItem>)}
            </Select>
          </FormControl>
          <FormControl size="small" sx={{ minWidth: 120 }} disabled={!!activeSearch}>
            <InputLabel>Source</InputLabel>
            <Select label="Source" value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
              <MenuItem value="All">All sources</MenuItem>
              {Object.entries(SOURCE_LABEL).map(([k, l]) => <MenuItem key={k} value={k}>{l}</MenuItem>)}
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

      {!activeSearch && <DuplicateReview onChanged={load} onOpen={setOpenTrip} />}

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
              <TableCell>Kind · customer · route</TableCell>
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
                <TableCell colSpan={14} align="center" sx={{ py: 5 }}>
                  <CircularProgress size={28} />
                </TableCell>
              </TableRow>
            ) : trips.length === 0 ? (
              <TableRow>
                <TableCell colSpan={14} align="center" sx={{ py: 5, color: 'text.secondary' }}>
                  No trips match these filters.
                </TableCell>
              </TableRow>
            ) : (
              trips.map((t) => (
                <TableRow key={t.trip_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpenTrip(t.trip_id)}>
                  <TableCell sx={{ fontWeight: 600, color: 'primary.main', whiteSpace: 'nowrap' }}>
                    {t.kind && t.kind !== 'distribution' && t.trip_no ? t.trip_no : t.trip_id}
                    <Typography variant="caption" color="text.secondary" display="block">{SOURCE_LABEL[t.source || ''] || ''}</Typography>
                  </TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{fmtTripDate(t.trip_date)}</TableCell>
                  <TableCell>
                    {t.warehouse_name || '-'}
                    {t.city && <Typography variant="caption" color="text.secondary" display="block">{t.city}</Typography>}
                  </TableCell>
                  <TableCell sx={{ fontSize: '0.8rem', maxWidth: 280 }}>
                    {KIND_LABEL[t.kind || 'distribution']}
                    {t.kind && t.kind !== 'distribution' && (
                      <Typography variant="caption" color="text.secondary" display="block">
                        {t.brand_name || 'no customer'} · {t.from_name || '?'} → {t.to_name || '?'}
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>
                    {t.kind && t.kind !== 'distribution' ? (
                      <>
                        {t.size_name || '-'}
                        {t.vendor_name && <Typography variant="caption" color="text.secondary" display="block">{t.vendor_name}</Typography>}
                      </>
                    ) : t.vehicle_id ? (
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
