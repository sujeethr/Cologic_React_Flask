import React, { useEffect, useState } from 'react';
import axios from 'axios';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogContent,
  DialogTitle,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
  Tooltip,
} from '@mui/material';
import { Close as CloseIcon, Map as MapIcon, LocalShipping as TruckIcon } from '@mui/icons-material';
import OrderJournalDialog, { JournalTarget } from './OrderJournalDialog';
import RouteOptimizationModal from './RouteOptimizationModal';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

export const STATE_COLORS: Record<string, 'default' | 'info' | 'warning' | 'secondary' | 'success' | 'primary'> = {
  Empty: 'default',
  Planned: 'info',
  Loaded: 'warning',
  'Loaded out': 'warning',
  'On route': 'secondary',
  Cancelled: 'default',
  Delivered: 'success',
  Completed: 'primary',
};

export const fmtTripDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '-';

const fmtDateTime = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '-';

const num = (v: any) => (v === null || v === undefined ? '-' : Number(v).toLocaleString('en-IN'));

const Section: React.FC<{ title: string; count: number; children: React.ReactNode }> = ({ title, count, children }) => (
  <Box sx={{ mb: 3 }}>
    <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>
      {title} ({count})
    </Typography>
    {count === 0 ? (
      <Typography variant="body2" color="text.secondary">
        None.
      </Typography>
    ) : (
      <TableContainer component={Paper} variant="outlined">
        {children}
      </TableContainer>
    )}
  </Box>
);

const linkSx = {
  background: 'none', border: 0, p: 0, cursor: 'pointer', color: 'primary.main', fontWeight: 600,
  fontSize: '0.8rem', '&:hover': { textDecoration: 'underline' },
};

const money = (v: any) => (v === null || v === undefined || v === '' ? '-' : `₹${Number(v).toLocaleString('en-IN')}`);

/** An intra / inter-city trip (load is a black box): its stops and, for an Excel row, what the sheet said. */
const BlackBoxTrip: React.FC<{ trip: any }> = ({ trip }) => {
  const row = trip.import_row || {};
  return (
    <>
      <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: 'wrap' }} useFlexGap>
        {row.amount !== undefined && <Chip variant="outlined" label={`Amount (sheet) ${money(row.amount)}`} />}
        {row.cost !== undefined && <Chip variant="outlined" label={`Cost (sheet) ${money(row.cost)}`} />}
        {(row.extras || []).map((x: any, i: number) => (
          <Chip key={i} variant="outlined" label={`${x.name || 'Extra'} ${money(x.amount)}`} />
        ))}
        {row.status_text && <Chip variant="outlined" label={`Sheet status: ${row.status_text}`} />}
        {row.row && <Chip variant="outlined" label={`${trip.import_batch} · row ${row.row}`} />}
      </Stack>
      <Section title="Stops" count={trip.stops.length}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>#</TableCell>
              <TableCell>Stop</TableCell>
              <TableCell>Place</TableCell>
              <TableCell>As written</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {trip.stops.map((st: any) => (
              <TableRow key={st.seq}>
                <TableCell>{st.seq}</TableCell>
                <TableCell sx={{ fontSize: '0.8rem' }}>{st.kind}</TableCell>
                <TableCell sx={{ fontSize: '0.8rem' }}>{st.place || '-'}</TableCell>
                <TableCell sx={{ fontSize: '0.8rem', color: 'text.secondary' }}>{st.place_as_written || '-'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
    </>
  );
};

/** One trip: its orders, warehouse orders (loading), route plan, and links to each order's journal. */
const TripDetailDialog: React.FC<{ tripId: number | null; onClose: () => void }> = ({ tripId, onClose }) => {
  const [trip, setTrip] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [journal, setJournal] = useState<JournalTarget | null>(null);
  const [routeOpen, setRouteOpen] = useState(false);
  const [reload, setReload] = useState(0);
  const [completing, setCompleting] = useState(false);

  // A user closes the trip (vehicle back): all orders delivered -> orders and trip Completed
  const completeTrip = async () => {
    if (!tripId || !window.confirm(`Complete trip ${tripId}? Its delivered orders become Completed.`)) return;
    setCompleting(true);
    setError('');
    try {
      await axios.post(`${API_BASE_URL}/trips/${tripId}/complete`, {},
        { headers: { Authorization: `Bearer ${localStorage.getItem('access_token') || ''}` } });
      setReload((n) => n + 1);
    } catch (e: any) {
      setError(e?.response?.data?.message || e.message);
    } finally {
      setCompleting(false);
    }
  };

  useEffect(() => {
    if (!tripId) return;
    let cancelled = false;
    setTrip(null);
    setError('');
    setLoading(true);
    axios
      .get(`${API_BASE_URL}/trips/${tripId}`, { headers: { Authorization: `Bearer ${localStorage.getItem('access_token') || ''}` } })
      .then((r) => !cancelled && setTrip(r.data.data))
      .catch((e) => !cancelled && setError(e?.response?.data?.message || e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [tripId, reload]);

  return (
    <>
      <Dialog open={!!tripId} onClose={onClose} maxWidth="lg" fullWidth PaperProps={{ sx: { maxHeight: '92vh' } }}>
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap', borderBottom: 1, borderColor: 'divider' }}>
          <TruckIcon color="primary" />
          <Box sx={{ flexGrow: 1 }}>
            <Typography variant="h6" component="span">
              Trip {trip?.trip_no && trip.kind !== 'distribution' ? trip.trip_no : tripId}
            </Typography>
            {trip && trip.kind !== 'distribution' && (
              <Chip label={`${trip.kind === 'inter' ? 'Inter-city' : 'Intra-city'} · ${trip.source === 'excel' ? 'from Excel' : 'Trip Board'}`}
                size="small" variant="outlined" sx={{ ml: 1, verticalAlign: 'middle' }} />
            )}
            {trip && (
              <Chip label={trip.state} size="small" color={STATE_COLORS[trip.state] || 'default'} sx={{ ml: 1.5, verticalAlign: 'middle' }} />
            )}
            {trip && trip.kind !== 'distribution' && (
              <Typography variant="body2" color="text.secondary">
                {fmtTripDate(trip.trip_date)} · {trip.city || 'no city'} · {trip.brand_name || 'no customer'}
                {trip.size_name ? ` · ${trip.size_name}` : ''}{trip.vendor_name ? ` · Vendor: ${trip.vendor_name}` : ''}
              </Typography>
            )}
            {trip && trip.kind === 'distribution' && (
              <Typography variant="body2" color="text.secondary">
                {fmtTripDate(trip.trip_date)} · {trip.warehouse_name ? `${trip.warehouse_name} (${trip.city || 'no city'})` : trip.city || 'no warehouse'} · {trip.vehicle_name || trip.vehicle_id}
                {trip.regn_no ? ` · ${trip.regn_no}` : ' · no truck on record'}
                {trip.vehicle_name && trip.vehicle_name !== trip.vehicle_id ? ` (${trip.vehicle_id})` : ''} · {trip.trip_type || ''} trip
                {trip.driver ? ` · Driver: ${trip.driver}${trip.driver_phone ? ' ' + trip.driver_phone : ''}` : ' · No driver assigned'}
              </Typography>
            )}
          </Box>
          {trip && trip.kind === 'distribution' && trip.status_id !== 60 && (
            <Tooltip title={trip.can_complete ? 'Vehicle is back: close the trip' : 'Every order must be delivered first'}>
              <span>
                <Button variant="contained" color="success" onClick={completeTrip}
                  disabled={!trip.can_complete || completing}>
                  Complete trip
                </Button>
              </span>
            </Tooltip>
          )}
          <Button startIcon={<MapIcon />} onClick={() => setRouteOpen(true)} disabled={!trip || trip.secondary_orders.length === 0}>
            Route
          </Button>
          <Button startIcon={<CloseIcon />} onClick={onClose}>
            Close
          </Button>
        </DialogTitle>
        <DialogContent sx={{ pt: 2 }}>
          {loading && (
            <Box textAlign="center" py={5}>
              <CircularProgress />
            </Box>
          )}
          {error && <Alert severity="error">{error}</Alert>}
          {trip && (
            <Box sx={{ mt: 2 }}>
              {trip.attention.length > 0 && (
                <Alert severity="warning" sx={{ mb: 2 }}>
                  {trip.attention.join(' · ')}
                </Alert>
              )}
              {trip.kind !== 'distribution' && <BlackBoxTrip trip={trip} />}
              {trip.import_row?.matched_rows && (
                <Alert severity="info" sx={{ mb: 2 }}>
                  Matched to Excel row(s): {trip.import_row.matched_rows.map((r: any) =>
                    `row ${r.row} · ${r.supplier || 'no supplier'} · ${r.vehicle || ''} · amount ${r.amount ?? '-'} · cost ${r.cost ?? '-'}`).join('; ')}
                </Alert>
              )}
              {trip.kind === 'distribution' && (<>
              <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: 'wrap' }} useFlexGap>
                <Chip variant="outlined" label={`${trip.secondary_orders.length} secondary orders · ${num(trip.totals.secondary_qty)} units`} />
                {trip.primary_orders.length > 0 && (
                  <Chip variant="outlined" label={`${trip.primary_orders.length} primary orders · ${num(trip.totals.primary_qty)} units`} />
                )}
                {trip.totals.charges && (
                  <Chip color={trip.totals.charges.unpriced ? 'warning' : 'success'} variant="outlined"
                    label={`Trip charges ₹${Number(trip.totals.charges.amount).toLocaleString('en-IN')} · ${trip.totals.charges.customers.length} customer${trip.totals.charges.customers.length === 1 ? '' : 's'}`
                      + (trip.totals.charges.included ? ` · ${trip.totals.charges.included} dedicated` : '')
                      + (trip.totals.charges.unpriced ? ` · ${trip.totals.charges.unpriced} not priced` : '')} />
                )}
                <Chip variant="outlined" label={`${trip.warehouse_orders.length} warehouse orders`} />
              </Stack>

              {trip.totals.charges && trip.totals.charges.customers.length > 0 && (
                <Section title="Trip charges (per customer, by the truck's size)" count={trip.totals.charges.customers.length}>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Customer</TableCell>
                        <TableCell align="right">Orders</TableCell>
                        <TableCell align="right">Drops</TableCell>
                        <TableCell>Billed as</TableCell>
                        <TableCell>From</TableCell>
                        <TableCell align="right">Charge (₹)</TableCell>
                        <TableCell>Delivered</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {trip.totals.charges.customers.map((c: any) => (
                        <TableRow key={c.party_id}>
                          <TableCell sx={{ fontSize: '0.8rem' }}>{c.name}</TableCell>
                          <TableCell align="right">{c.orders}</TableCell>
                          <TableCell align="right">{c.drops}</TableCell>
                          <TableCell sx={{ fontSize: '0.8rem' }}>{c.item_name || '-'}</TableCell>
                          <TableCell sx={{ fontSize: '0.8rem' }}>
                            <Tooltip title={c.warning || ''}><span>{c.basis_label}</span></Tooltip>
                          </TableCell>
                          <TableCell align="right">{c.amount != null ? num(c.amount) : <Typography variant="caption" color="warning.main">not priced</Typography>}</TableCell>
                          <TableCell sx={{ fontSize: '0.8rem' }}>{c.delivered ? 'yes (in usage)' : 'not yet'}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  {trip.totals.charges.truck && (
                    <Typography variant="caption" color="text.secondary" sx={{ px: 1 }}>Truck: {trip.totals.charges.truck}</Typography>
                  )}
                </Section>
              )}

              <Section title="Secondary orders" count={trip.secondary_orders.length}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Order #</TableCell>
                      <TableCell>Status</TableCell>
                      <TableCell>Brand</TableCell>
                      <TableCell>Store</TableCell>
                      <TableCell>Locality</TableCell>
                      <TableCell align="right">Qty</TableCell>
                      <TableCell>Invoice</TableCell>
                      <TableCell align="right">Amount (₹)</TableCell>
                      <TableCell>Booked</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {trip.secondary_orders.map((o: any) => (
                      <TableRow key={o.order_no} hover>
                        <TableCell>
                          <Box
                            component="button"
                            sx={linkSx}
                            title="Show order journal"
                            onClick={() => setJournal({ orderType: 'Secondary', orderNo: o.order_no, orderNumber: o.order_number })}
                          >
                            {o.order_number}
                          </Box>
                        </TableCell>
                        <TableCell>
                          <Chip size="small" variant="outlined" label={o.status || 'Accepted'} />
                        </TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{o.brand}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{o.store}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{o.locality || '-'}</TableCell>
                        <TableCell align="right">{num(o.quantity)}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{o.invoice_id || '-'}</TableCell>
                        <TableCell align="right">{num(o.invoice_amount)}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{fmtTripDate(o.booking_date)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Section>

              {trip.primary_orders.length > 0 && (
                <Section title="Primary orders" count={trip.primary_orders.length}>
                  <Table size="small">
                    <TableHead>
                      <TableRow>
                        <TableCell>Order #</TableCell>
                        <TableCell>Status</TableCell>
                        <TableCell>Brand</TableCell>
                        <TableCell>From</TableCell>
                        <TableCell>To</TableCell>
                        <TableCell align="right">Qty</TableCell>
                      </TableRow>
                    </TableHead>
                    <TableBody>
                      {trip.primary_orders.map((p: any) => (
                        <TableRow key={p.primary_order_id} hover>
                          <TableCell>
                            <Box
                              component="button"
                              sx={linkSx}
                              title="Show order journal"
                              onClick={() => setJournal({ orderType: 'Primary', orderNo: p.primary_order_id, orderNumber: p.order_number })}
                            >
                              {p.order_number}
                            </Box>
                          </TableCell>
                          <TableCell>
                            <Chip size="small" variant="outlined" label={p.status} />
                          </TableCell>
                          <TableCell sx={{ fontSize: '0.8rem' }}>{p.brand}</TableCell>
                          <TableCell sx={{ fontSize: '0.8rem' }}>{p.origin}</TableCell>
                          <TableCell sx={{ fontSize: '0.8rem' }}>{p.destination}</TableCell>
                          <TableCell align="right">{num(p.quantity)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </Section>
              )}

              <Section title="Warehouse orders (loading)" count={trip.warehouse_orders.length}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>#</TableCell>
                      <TableCell>Status</TableCell>
                      <TableCell>From</TableCell>
                      <TableCell>To (vehicle)</TableCell>
                      <TableCell align="right">Planned</TableCell>
                      <TableCell align="right">Loaded</TableCell>
                      <TableCell>Loaded at</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {trip.warehouse_orders.map((w: any) => (
                      <TableRow key={w.wh_order_id} hover>
                        <TableCell>{w.wh_order_id}</TableCell>
                        <TableCell>
                          <Chip size="small" variant="outlined" label={w.status || 'not loaded'} />
                        </TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{w.origin}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{w.destination}</TableCell>
                        <TableCell align="right">{num(w.planned_qty)}</TableCell>
                        <TableCell align="right">{num(w.actual_qty)}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{fmtDateTime(w.actual_date)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Section>

              <Section title="Route plan" count={trip.route.length}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Stop</TableCell>
                      <TableCell>Store</TableCell>
                      <TableCell>Invoice</TableCell>
                      <TableCell>Status</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {trip.route.map((r: any, i: number) => (
                      <TableRow key={i}>
                        <TableCell>{r.sequence || '-'}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{r.store}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{r.invoice_id}</TableCell>
                        <TableCell sx={{ fontSize: '0.8rem' }}>{r.status}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Section>
              </>)}
            </Box>
          )}
        </DialogContent>
      </Dialog>

      <OrderJournalDialog target={journal} onClose={() => setJournal(null)} />
      <RouteOptimizationModal open={routeOpen} tripId={routeOpen ? tripId : null} onClose={() => setRouteOpen(false)} />
    </>
  );
};

export default TripDetailDialog;
