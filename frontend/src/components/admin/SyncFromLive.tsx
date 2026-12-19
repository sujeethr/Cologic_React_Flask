import React, { useCallback, useEffect, useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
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
  Replay as ReplayIcon,
  FastForward as CatchUpIcon,
} from '@mui/icons-material';
import { apiService } from '../../services/api';

interface TotalSyncPreview {
  tables: Array<{
    table: string;
    live_rows?: number;
    local_rows?: number;
    to_insert?: number;
    to_update?: number;
    to_delete?: number;
    mode?: string;
    preserved_local_columns?: string[];
    ignored_live_columns?: string[];
    error?: string;
  }>;
  protected_tables: string[];
  errors: string[];
  estimated_duration: string;
  warnings: string[];
}

interface TotalSyncResult {
  completed_tables: Array<{
    table: string;
    action: string;
    records_synced: number;
    records_removed?: number;
  }>;
  orphan_references?: Array<{
    table: string;
    column: string;
    references: string;
    missing_rows: number;
  }>;
  total_records_removed?: number;
  failed_tables: Array<{
    table: string;
    action: string;
    error: string;
  }>;
  start_time: string;
  end_time: string;
  total_records_synced: number;
}

interface EtlStep { code: string; transform: string; changed: { [col: string]: number }; rows: number; note: string | null }

/** CoLo's corrections to live's master data (backend/services/master_etl.py), run at the end of every sync. */
const EtlSummary: React.FC<{ steps?: EtlStep[] }> = ({ steps }) => !steps || steps.length === 0 ? null : (
  <Box sx={{ mt: 2 }}>
    <Typography variant="subtitle1" sx={{ mb: 0.5 }}>Master-data ETL</Typography>
    {steps.map((e) => (
      <Typography key={e.code} variant="body2" color={e.rows ? 'text.primary' : 'text.secondary'}>
        <strong>{e.code}</strong> {e.transform}:{' '}
        {e.rows ? Object.entries(e.changed).map(([k, n]) => `${k} ${n.toLocaleString()}`).join(', ') : 'nothing to change'}
        {e.note && e.note.startsWith('skipped') ? ` (${e.note})` : ''}
      </Typography>
    ))}
  </Box>
);

interface ReplayCopyResult {
  from_live: number;
  inserted: number;
  skipped_existing: number;
}

interface ReplayResult {
  from_date: string;
  to_date: string;
  dry_run: boolean;
  masters: Array<{ table: string; from_live: number; added: number }>;
  stock_rewind: {
    inventory_records_adjusted: number;
    unmatched_stock_keys: number;
    unmatched_journal_rows: number;
    inventory_records_negative_after_rewind: number;
    inventoryjournal_rows_reversed: number;
    orderjournal_rows_removed: number;
  };
  removed: { [table: string]: number };
  replayed: { [table: string]: ReplayCopyResult };
  earlier_orders_on_kept_trips: number;
  orphan_references?: Array<{ table: string; column: string; references: string; missing_rows: number }>;
  master_etl?: EtlStep[];
}

interface CatchUpResult {
  from_date: string;
  dry_run: boolean;
  masters: Array<{ table: string; from_live: number; added: number }>;
  scope: {
    secondary_orders: number;
    primary_orders: number;
    warehouse_orders: number;
    trips: number;
    secondary_booked_before_date: number;
  };
  secondary_status_before: { [status: string]: number };
  secondary_status_after: { [status: string]: number };
  primary_status_after: { [status: string]: number };
  removed: { [table: string]: number };
  copied: { [table: string]: number };
  state_tables: { [table: string]: { from_live: number; removed: number } };
  orphan_references?: Array<{ table: string; column: string; references: string; missing_rows: number }>;
  master_etl?: EtlStep[];
}

const statusText = (s: { [k: string]: number }) =>
  Object.keys(s).length === 0 ? 'none' : Object.entries(s).map(([k, n]) => `${n.toLocaleString()} ${k}`).join(', ');

const CatchUpSummary: React.FC<{ r: CatchUpResult }> = ({ r }) => {
  const tables = Array.from(new Set([...Object.keys(r.removed), ...Object.keys(r.copied)]));
  const addedMasters = r.masters.filter((m) => m.added > 0);
  return (
    <Box>
      <Typography variant="body2" sx={{ mb: 2 }}>
        In scope from {r.from_date}: <strong>{r.scope.secondary_orders.toLocaleString()}</strong> secondary orders
        {r.scope.secondary_booked_before_date > 0 &&
          ` (${r.scope.secondary_booked_before_date} booked earlier but worked on from this date)`}
        , <strong>{r.scope.primary_orders.toLocaleString()}</strong> primary orders,{' '}
        {r.scope.warehouse_orders.toLocaleString()} warehouse orders and {r.scope.trips.toLocaleString()} trips.
        {addedMasters.length > 0 && ` New from live: ${addedMasters.map((m) => `${m.added} ${m.table}`).join(', ')}.`}
      </Typography>
      <TableContainer component={Paper} variant="outlined" sx={{ mb: 2 }}>
        <Table size="small">
          <TableBody>
            <TableRow>
              <TableCell>Secondary orders now (local)</TableCell>
              <TableCell>{statusText(r.secondary_status_before)}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>Secondary orders after (as on live)</TableCell>
              <TableCell>{statusText(r.secondary_status_after)}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>Primary orders after (as on live)</TableCell>
              <TableCell>{statusText(r.primary_status_after)}</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </TableContainer>
      <TableContainer component={Paper} variant="outlined" sx={{ mb: 2 }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Table</TableCell>
              <TableCell align="right">Local rows removed</TableCell>
              <TableCell align="right">Rows from live</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {tables.map((t) => (
              <TableRow key={t}>
                <TableCell>{t}</TableCell>
                <TableCell align="right">{t in r.removed ? r.removed[t].toLocaleString() : '-'}</TableCell>
                <TableCell align="right">{t in r.copied ? r.copied[t].toLocaleString() : '-'}</TableCell>
              </TableRow>
            ))}
            {Object.entries(r.state_tables).map(([t, s]) => (
              <TableRow key={t}>
                <TableCell>{t} (mirrored)</TableCell>
                <TableCell align="right">{s.removed.toLocaleString()}</TableCell>
                <TableCell align="right">{s.from_live.toLocaleString()}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      {r.orphan_references && r.orphan_references.length > 0 && (
        <Alert severity="warning" sx={{ mt: 2 }}>
          Local-only data now points at missing rows:{' '}
          {r.orphan_references.map((o) => `${o.table}.${o.column} (${o.missing_rows})`).join(', ')}
        </Alert>
      )}
      <EtlSummary steps={r.master_etl} />
    </Box>
  );
};

/** Transactions booked in live are read from this date on (backend services/colo_trips.SYNC_START). */
const SYNC_START = '2026-12-01';
interface SyncRun {  id: number;  run_at: string;  from_date: string | null;  to_date: string | null;  run_by: string | null;}interface SyncStatus {  active_replay: SyncRun | null;  last_replay: SyncRun | null;  last_catch_up: SyncRun | null;  last_total_sync: SyncRun | null;}const fmtDate = (d: string | null) =>  d ? new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '-';const fmtDateTime = (d: string) =>  new Date(d).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
// Local calendar date (YYYY-MM-DD), not UTC
const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

const ReplaySummary: React.FC<{ r: ReplayResult }> = ({ r }) => {
  const addedMasters = r.masters.filter((m) => m.added > 0);
  const removedRows = Object.entries(r.removed);
  return (
    <Box>
      <Typography variant="subtitle1" sx={{ mb: 1 }}>1. Master data from live</Typography>
      <Typography variant="body2" sx={{ mb: 2 }}>
        {addedMasters.length === 0
          ? 'All stores, products, brands, cities, warehouses and vehicles already exist locally (they are refreshed, nothing deleted).'
          : `New from live: ${addedMasters.map((m) => `${m.added} ${m.table}`).join(', ')}. Existing records are refreshed; nothing is deleted.`}
      </Typography>

      <Typography variant="subtitle1" sx={{ mb: 1 }}>2. Stock rewound to {r.from_date}</Typography>
      <Typography variant="body2" sx={{ mb: 1 }}>
        {r.stock_rewind.inventoryjournal_rows_reversed.toLocaleString()} stock movements reversed across{' '}
        {r.stock_rewind.inventory_records_adjusted.toLocaleString()} inventory records;{' '}
        {r.stock_rewind.orderjournal_rows_removed.toLocaleString()} order-journal entries removed.
      </Typography>
      {(r.stock_rewind.unmatched_journal_rows > 0 || r.stock_rewind.inventory_records_negative_after_rewind > 0) && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          {r.stock_rewind.unmatched_journal_rows > 0 &&
            `${r.stock_rewind.unmatched_journal_rows} movements had no matching inventory record. `}
          {r.stock_rewind.inventory_records_negative_after_rewind > 0 &&
            `${r.stock_rewind.inventory_records_negative_after_rewind} inventory records end up below zero.`}
        </Alert>
      )}

      <Typography variant="subtitle1" sx={{ mt: 2, mb: 1 }}>3. Local data from {r.from_date} removed</Typography>
      <TableContainer component={Paper} variant="outlined" sx={{ mb: 2 }}>
        <Table size="small">
          <TableBody>
            {removedRows.map(([table, n]) => (
              <TableRow key={table}>
                <TableCell>{table}</TableCell>
                <TableCell align="right" sx={{ color: n > 0 && !table.startsWith('trips kept') ? 'error.main' : undefined }}>
                  {n.toLocaleString()}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>

      <Typography variant="subtitle1" sx={{ mb: 1 }}>
        4. Replayed from live ({r.from_date} to {r.to_date})
      </Typography>
      <TableContainer component={Paper} variant="outlined" sx={{ mb: 2 }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Table</TableCell>
              <TableCell align="right">Added</TableCell>
              <TableCell align="right">Already existed</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {Object.entries(r.replayed).map(([table, c]) => (
              <TableRow key={table}>
                <TableCell>{table}</TableCell>
                <TableCell align="right">{c.inserted.toLocaleString()}</TableCell>
                <TableCell align="right">{c.skipped_existing.toLocaleString()}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <Typography variant="body2" color="text.secondary">
        Secondary and primary orders arrive as <strong>Accepted</strong>, as if just entered: no trip, no vehicle,
        nothing delivered or received.
      </Typography>
      {r.earlier_orders_on_kept_trips > 0 && (
        <Alert severity="info" sx={{ mt: 2 }}>
          {r.earlier_orders_on_kept_trips} order(s) booked before {r.from_date} stay on trips dated on/after it; those trips are kept.
        </Alert>
      )}
      {r.orphan_references && r.orphan_references.length > 0 && (
        <Alert severity="warning" sx={{ mt: 2 }}>
          Local-only data now points at missing rows:{' '}
          {r.orphan_references.map((o) => `${o.table}.${o.column} (${o.missing_rows})`).join(', ')}
        </Alert>
      )}
      <EtlSummary steps={r.master_etl} />
    </Box>
  );
};

const SyncFromLive: React.FC = () => {
  const [error, setError] = useState<string>('');
  const [showSuccess, setShowSuccess] = useState(false);

  // Replay State
  const [replayFrom, setReplayFrom] = useState<string>(today());
  const replayTo = today(); // Replay always runs up to today
  const [replayPreview, setReplayPreview] = useState<ReplayResult | null>(null);
  const [replayResult, setReplayResult] = useState<ReplayResult | null>(null);
  const [isLoadingReplay, setIsLoadingReplay] = useState(false);
  const [isReplaying, setIsReplaying] = useState(false);

  // Total Sync State
  const [showTotalSyncModal, setShowTotalSyncModal] = useState(false);
  const [totalSyncPreview, setTotalSyncPreview] = useState<TotalSyncPreview | null>(null);
  const [totalSyncResult, setTotalSyncResult] = useState<TotalSyncResult | null>(null);
  const [isLoadingTotalSync, setIsLoadingTotalSync] = useState(false);
  const [isTotalSyncing, setIsTotalSyncing] = useState(false);

  // Catch-up State
  const [catchUpFrom, setCatchUpFrom] = useState<string>(today());
  const [catchUpPreview, setCatchUpPreview] = useState<CatchUpResult | null>(null);
  const [catchUpResult, setCatchUpResult] = useState<CatchUpResult | null>(null);
  const [isLoadingCatchUp, setIsLoadingCatchUp] = useState(false);
  const [isCatchingUp, setIsCatchingUp] = useState(false);

  // Sync history: the practice replay in progress (if any), from the server
  const [syncStatus, setSyncStatus] = useState<SyncStatus | null>(null);
  const loadSyncStatus = useCallback(async () => {
    try {
      const response: any = await apiService.get('/sync/status');
      if (response.isSuccess) {
        setSyncStatus(response.data);
        // Pre-fill Catch-up with the active replay's From date
        if (response.data.active_replay?.from_date) setCatchUpFrom(response.data.active_replay.from_date);
      }
    } catch {
      /* status is informational only */
    }
  }, []);
  useEffect(() => {
    loadSyncStatus();
  }, [loadSyncStatus]);
  const activeReplay = syncStatus?.active_replay || null;

  const busy =
    isLoadingReplay || isReplaying || isLoadingTotalSync || isTotalSyncing || isLoadingCatchUp || isCatchingUp;

  // Catch-up Handlers
  const callCatchUp = (dryRun: boolean) =>
    apiService.post('/sync/catch-up', { from_date: catchUpFrom, dry_run: dryRun }, { timeout: 1200000 });

  const handleCatchUpPreview = async () => {
    if (!catchUpFrom) {
      setError('Choose a From date');
      return;
    }
    setIsLoadingCatchUp(true);
    setError('');
    setCatchUpPreview(null);
    try {
      const response: any = await callCatchUp(true);
      if (response.isSuccess) {
        setCatchUpPreview(response.data);
      } else {
        setError(response.message || 'Roll back and refresh preview failed');
      }
    } catch (error: any) {
      setError(error.response?.data?.message || error.message || 'Roll back and refresh preview failed');
    } finally {
      setIsLoadingCatchUp(false);
    }
  };

  const handleConfirmedCatchUp = async () => {
    setCatchUpPreview(null);
    setIsCatchingUp(true);
    setError('');
    setCatchUpResult(null);
    try {
      const response: any = await callCatchUp(false);
      if (response.isSuccess) {
        setCatchUpResult(response.data);
        loadSyncStatus();
        setShowSuccess(true);
      } else {
        setError(response.message || 'Roll back and refresh failed');
      }
    } catch (error: any) {
      setError(error.response?.data?.message || error.message || 'Roll back and refresh failed');
    } finally {
      setIsCatchingUp(false);
    }
  };

  // Replay Handlers
  // The To date is always today (the server enforces it too)
  const callReplay = (dryRun: boolean) =>
    apiService.post('/sync/replay', { from_date: replayFrom, dry_run: dryRun }, { timeout: 1200000 });

  const handleReplayPreview = async () => {
    if (!replayFrom || replayFrom > replayTo) {
      setError('Choose a From date on or before today');
      return;
    }
    setIsLoadingReplay(true);
    setError('');
    setReplayPreview(null);
    try {
      const response: any = await callReplay(true);
      if (response.isSuccess) {
        setReplayPreview(response.data);
      } else {
        setError(response.message || 'Replay preview failed');
      }
    } catch (error: any) {
      setError(error.response?.data?.message || error.message || 'Replay preview failed');
    } finally {
      setIsLoadingReplay(false);
    }
  };

  const handleConfirmedReplay = async () => {
    setReplayPreview(null);
    setIsReplaying(true);
    setError('');
    setReplayResult(null);
    try {
      const response: any = await callReplay(false);
      if (response.isSuccess) {
        setReplayResult(response.data);
        loadSyncStatus();
        setShowSuccess(true);
      } else {
        setError(response.message || 'Replay failed');
      }
    } catch (error: any) {
      setError(error.response?.data?.message || error.message || 'Replay failed');
    } finally {
      setIsReplaying(false);
    }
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
        loadSyncStatus();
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
    <Box sx={{ p: 3, maxWidth: '900px', mx: 'auto' }}>
      <Typography variant="h4" sx={{ mb: 3, display: 'flex', alignItems: 'center', gap: 2 }}>
        <SyncIcon color="primary" />
        Sync from Live Database
      </Typography>

      <Typography variant="body1" sx={{ mb: 3, color: 'text.secondary' }}>
        Bring data from the live database into your local copy. Live is only ever read. Local-only tables
        (contracts, price lists, service items, app users) are never overwritten.
      </Typography>

      {/* Total Sync Section */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
            <TotalSyncIcon color="secondary" />
            1. Total Sync: rebuild from live
          </Typography>
          <Typography variant="body2" sx={{ mb: 3, color: 'text.secondary' }}>
            Makes the synced tables (masters, trips, stock, journals and all orders) identical to live: rows are
            added or updated, and local rows that live doesn't have are removed. Columns that exist only locally
            are kept. Runs as one transaction; if anything fails, nothing changes.
          </Typography>
          <Box sx={{ display: 'flex', gap: 2, alignItems: 'center' }}>
            <Button
              variant="outlined"
              color="secondary"
              onClick={handleTotalSyncPreview}
              disabled={busy}
              startIcon={isLoadingTotalSync ? <CircularProgress size={20} /> : <TotalSyncIcon />}
              size="large"
            >
              {isLoadingTotalSync ? 'Loading...' : 'Preview Total Sync'}
            </Button>
            {(isLoadingTotalSync || isTotalSyncing) && (
              <Typography variant="caption" color="text.secondary">
                {isLoadingTotalSync ? 'Comparing with live...' : 'Total sync in progress...'}
              </Typography>
            )}
          </Box>
        </CardContent>
      </Card>

      {/* Replay Section */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
            <ReplayIcon color="primary" />
            2. Replay from date: practice orders
          </Typography>
          {activeReplay && (
            <Alert severity="warning" sx={{ mb: 2 }}>
              <strong>Practice in progress since {fmtDate(activeReplay.from_date)}.</strong> Orders from{' '}
              {fmtDate(activeReplay.from_date)} to {fmtDate(activeReplay.to_date)} were replayed on{' '}
              {fmtDateTime(activeReplay.run_at)}
              {activeReplay.run_by ? ` by ${activeReplay.run_by}` : ''}. When you're done, run Roll back and refresh from{' '}
              {fmtDate(activeReplay.from_date)} (pre-filled below) to bring local back in line with live.
            </Alert>
          )}
          <Typography variant="body2" sx={{ mb: 2 }}>
            Gets the real orders from the live system, with their status reset to <strong>Accepted</strong>, as if
            they had just been entered, so you can plan, load and deliver them yourself.
          </Typography>
          <Typography variant="body2" sx={{ mb: 2, color: 'text.secondary' }}>
            Your local data is first rewound to the <strong>From</strong> date (stock movements reversed; orders,
            warehouse orders and trips from that date removed), then live's secondary and primary orders from{' '}
            <strong>From</strong> up to <strong>today</strong> are brought in.
          </Typography>
          <Typography variant="body2" sx={{ mb: 3, color: 'text.secondary' }}>
            Use a From date just after your latest local order for a simple top-up of new orders. To undo
            half-finished practice, run it again from the same From date.
          </Typography>
          <Box sx={{ display: 'flex', gap: 2, mb: 3, flexDirection: { xs: 'column', sm: 'row' } }}>
            <TextField
              label="From date"
              type="date"
              value={replayFrom}
              onChange={(e) => setReplayFrom(e.target.value)}
              inputProps={{ min: SYNC_START }}
              helperText="Syncs start on 1 Dec 2026"
              InputLabelProps={{ shrink: true }}
              size="small"
            />
            <TextField
              label="To date (always today)"
              type="date"
              value={replayTo}
              InputLabelProps={{ shrink: true }}
              InputProps={{ readOnly: true }}
              disabled
              size="small"
            />
          </Box>
          <Divider sx={{ mb: 3 }} />
          <Box sx={{ display: 'flex', gap: 2, alignItems: 'center' }}>
            <Button
              variant="contained"
              onClick={handleReplayPreview}
              disabled={busy || !replayFrom}
              startIcon={isLoadingReplay ? <CircularProgress size={20} /> : <PreviewIcon />}
              size="large"
            >
              {isLoadingReplay ? 'Loading Preview...' : 'Preview Replay'}
            </Button>
            {(isLoadingReplay || isReplaying) && (
              <Typography variant="caption" color="text.secondary">
                {isLoadingReplay ? 'Working out what would change...' : 'Replay in progress...'}
              </Typography>
            )}
          </Box>
        </CardContent>
      </Card>

      {/* Replay Results */}
      {replayResult && (
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
              <SuccessIcon color="success" />
              Replay Results
            </Typography>
            <ReplaySummary r={replayResult} />
          </CardContent>
        </Card>
      )}

      {/* Catch-up Section */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
            <CatchUpIcon color="success" />
            3. Roll back and refresh from live
          </Typography>
          <Typography variant="body2" sx={{ mb: 3, color: 'text.secondary' }}>
            Wipes your practice from the <strong>From</strong> date and makes everything from then on exactly what live
            has now: orders keep their real live status, trips, vehicles and quantities; stock is set to live's. Includes
            older orders that were worked on from that date. Use it to finish practice, or to clear out orders a Replay
            pulled in half-processed. (Replay = practice orders for you to work; this = live's state, no practice.)
            Data before the date is left alone.
          </Typography>
          {activeReplay && catchUpFrom === activeReplay.from_date && (
            <Alert severity="info" sx={{ mb: 2 }}>
              From date pre-filled from the practice replay of {fmtDate(activeReplay.from_date)}.
            </Alert>
          )}
          {activeReplay?.from_date && catchUpFrom > activeReplay.from_date && (
            <Alert severity="warning" sx={{ mb: 2 }}>
              The practice replay started on {fmtDate(activeReplay.from_date)}. Rolling back from a later date leaves
              practice data from {fmtDate(activeReplay.from_date)} until then in place.
            </Alert>
          )}
          <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', flexWrap: 'wrap' }}>
            <TextField
              label="From date"
              type="date"
              value={catchUpFrom}
              onChange={(e) => setCatchUpFrom(e.target.value)}
              inputProps={{ min: SYNC_START }}
              helperText="Syncs start on 1 Dec 2026"
              InputLabelProps={{ shrink: true }}
              size="small"
            />
            <Button
              variant="contained"
              color="success"
              onClick={handleCatchUpPreview}
              disabled={busy || !catchUpFrom}
              startIcon={isLoadingCatchUp ? <CircularProgress size={20} /> : <PreviewIcon />}
              size="large"
            >
              {isLoadingCatchUp ? 'Loading Preview...' : 'Preview Roll back and refresh'}
            </Button>
            {(isLoadingCatchUp || isCatchingUp) && (
              <Typography variant="caption" color="text.secondary">
                {isLoadingCatchUp ? 'Working out what would change...' : 'Roll back and refresh in progress...'}
              </Typography>
            )}
          </Box>
        </CardContent>
      </Card>

      {catchUpResult && (
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Typography variant="h6" sx={{ mb: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
              <SuccessIcon color="success" />
              Roll back and refresh: results
            </Typography>
            <CatchUpSummary r={catchUpResult} />
          </CardContent>
        </Card>
      )}

      <Dialog open={!!catchUpPreview} onClose={() => setCatchUpPreview(null)} maxWidth="md" fullWidth>
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <WarningIcon color="warning" />
          Confirm Roll back and refresh from {catchUpPreview?.from_date}
        </DialogTitle>
        <DialogContent>
          {catchUpPreview && (
            <Box sx={{ mt: 1 }}>
              <Alert severity="info" sx={{ mb: 3 }}>
                This is a preview: nothing has changed yet. Confirming discards your practice from this date and applies
                live's current state in one transaction.
              </Alert>
              <CatchUpSummary r={catchUpPreview} />
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ p: 2 }}>
          <Button onClick={() => setCatchUpPreview(null)} variant="outlined">
            Cancel
          </Button>
          <Button
            onClick={handleConfirmedCatchUp}
            variant="contained"
            color="warning"
            disabled={isCatchingUp}
            startIcon={isCatchingUp ? <CircularProgress size={20} /> : <CatchUpIcon />}
          >
            {isCatchingUp ? 'Rolling back and refreshing...' : 'Confirm Roll back and refresh'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Replay Confirmation Modal */}
      <Dialog open={!!replayPreview} onClose={() => setReplayPreview(null)} maxWidth="md" fullWidth>
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <WarningIcon color="warning" />
          Confirm Replay from {replayPreview?.from_date}
        </DialogTitle>
        <DialogContent>
          {replayPreview && (
            <Box sx={{ mt: 1 }}>
              <Alert severity="info" sx={{ mb: 3 }}>
                This is a preview: nothing has changed yet. Confirming applies all four steps in one transaction.
              </Alert>
              <ReplaySummary r={replayPreview} />
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ p: 2 }}>
          <Button onClick={() => setReplayPreview(null)} variant="outlined">
            Cancel
          </Button>
          <Button
            onClick={handleConfirmedReplay}
            variant="contained"
            color="warning"
            disabled={isReplaying}
            startIcon={isReplaying ? <CircularProgress size={20} /> : <ReplayIcon />}
          >
            {isReplaying ? 'Replaying...' : 'Confirm Replay'}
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
                        <TableCell align="right">Rows from Live</TableCell>
                        <TableCell align="right">Local Rows Removed</TableCell>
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
                          <TableCell align="right">{(table.records_removed ?? 0).toLocaleString()}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>
              </Box>
            )}

            {/* Local-only references to rows that are gone */}
            {totalSyncResult.orphan_references && totalSyncResult.orphan_references.length > 0 && (
              <Alert severity="warning" sx={{ mb: 3 }}>
                <Typography variant="subtitle2">Local-only data now points at rows not present on live:</Typography>
                <ul style={{ margin: '8px 0 0 20px', paddingLeft: 0 }}>
                  {totalSyncResult.orphan_references.map((o, index) => (
                    <li key={index}>{o.table}.{o.column} → {o.references}: {o.missing_rows} rows</li>
                  ))}
                </ul>
              </Alert>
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

              {/* Mirrored Tables */}
              <Typography variant="subtitle1" sx={{ mb: 2, color: 'primary.main' }}>
                🔁 Mirrored from Live ({totalSyncPreview.tables.length} tables)
              </Typography>
              <TableContainer component={Paper} variant="outlined" sx={{ mb: 3 }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Table Name</TableCell>
                      <TableCell align="right">Live</TableCell>
                      <TableCell align="right">Local</TableCell>
                      <TableCell align="right">Insert</TableCell>
                      <TableCell align="right">Update</TableCell>
                      <TableCell align="right">Remove</TableCell>
                      <TableCell>Kept Local Columns</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {totalSyncPreview.tables.map((table, index) => (
                      <TableRow key={index}>
                        <TableCell>{table.table}</TableCell>
                        {table.error ? (
                          <TableCell colSpan={6}>
                            <Chip label="Error" color="error" size="small" sx={{ mr: 1 }} />
                            {table.error}
                          </TableCell>
                        ) : (
                          <>
                            <TableCell align="right">{(table.live_rows ?? 0).toLocaleString()}</TableCell>
                            <TableCell align="right">{(table.local_rows ?? 0).toLocaleString()}</TableCell>
                            <TableCell align="right">{(table.to_insert ?? 0).toLocaleString()}</TableCell>
                            <TableCell align="right">{(table.to_update ?? 0).toLocaleString()}</TableCell>
                            <TableCell align="right" sx={{ color: (table.to_delete ?? 0) > 0 ? 'error.main' : undefined }}>
                              {(table.to_delete ?? 0).toLocaleString()}
                            </TableCell>
                            <TableCell>{(table.preserved_local_columns ?? []).join(', ')}</TableCell>
                          </>
                        )}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>

              {/* Protected Tables */}
              <Alert severity="success" sx={{ mb: 1 }}>
                <strong>Not touched (local-only / not synced):</strong>{' '}
                {totalSyncPreview.protected_tables.join(', ')}
              </Alert>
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