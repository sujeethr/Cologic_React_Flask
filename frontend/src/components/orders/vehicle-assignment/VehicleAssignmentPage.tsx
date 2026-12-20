import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  FormControl,
  InputAdornment,
  MenuItem,
  Paper,
  Select,
  Snackbar,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
  alpha,
} from '@mui/material';
import {
  DndContext,
  DragEndEvent,
  DragOverlay,
  DragStartEvent,
  KeyboardSensor,
  PointerSensor,
  pointerWithin,
  useSensor,
  useSensors,
} from '@dnd-kit/core';
import {
  ArrowBack,
  AutoAwesome,
  CheckCircleOutline,
  Warehouse,
  RefreshOutlined,
  Rule as RuleIcon,
  Search,
  LocalShipping,
  Inventory2Outlined,
  CurrencyRupee,
} from '@mui/icons-material';
import PlanningRulesDialog from '../PlanningRulesDialog';
import { useAssignmentPlan, PlanItem } from './useAssignmentPlan';
import { OrderRow, VehicleTile, rupees } from './parts';

type OrderFilter = 'todo' | 'staged' | 'needs' | 'all';
type VehicleFilter = 'all' | 'free' | 'trip' | 'plan';

const Stat: React.FC<{ icon: React.ReactNode; label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: string }> = ({
  icon,
  label,
  value,
  hint,
  tone = 'primary.main',
}) => (
  <Paper variant="outlined" sx={{ flex: '1 1 160px', px: 2, py: 1.25, borderRadius: 2, display: 'flex', alignItems: 'center', gap: 1.5 }}>
    <Box sx={{ color: tone, display: 'flex', p: 1, borderRadius: 1.5, bgcolor: 'grey.100' }}>{icon}</Box>
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary" component="div">
        {label}
      </Typography>
      <Typography variant="h6" sx={{ lineHeight: 1.2 }}>
        {value}
      </Typography>
      {hint && (
        <Typography variant="caption" color="text.secondary" component="div" noWrap>
          {hint}
        </Typography>
      )}
    </Box>
  </Paper>
);

interface Props {
  onOpenClassic?: () => void;
}

const VehicleAssignmentPage: React.FC<Props> = ({ onOpenClassic }) => {
  const p = useAssignmentPlan();
  const [rulesOpen, setRulesOpen] = useState(false);
  const [orderQuery, setOrderQuery] = useState('');
  const [orderFilter, setOrderFilter] = useState<OrderFilter>('todo');
  const [vehicleQuery, setVehicleQuery] = useState('');
  const [vehicleFilter, setVehicleFilter] = useState<VehicleFilter>('all');
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const lastClicked = useRef<string | null>(null);
  const [dragKeys, setDragKeys] = useState<string[] | null>(null);
  const [confirmTrip, setConfirmTrip] = useState<{ tripId: number; vehicleId: string; orders: number } | null>(null);

  // Selection only makes sense for what is on screen
  useEffect(() => setSelected(new Set()), [p.warehouse, p.mode, p.items]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelected(new Set());
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }), useSensor(KeyboardSensor));

  /* ---------------- derived lists ---------------- */

  const needsYouCount = useMemo(
    () => Array.from(p.suggestions.values()).filter((s) => s.source === 'none' && !p.staged.has(`order_${s.order_no}`)).length,
    [p.suggestions, p.staged]
  );

  const visibleItems = useMemo(() => {
    const q = orderQuery.trim().toLowerCase();
    return p.items.filter((i) => {
      const isStaged = p.staged.has(i.key);
      if (orderFilter === 'todo' && isStaged) return false;
      if (orderFilter === 'staged' && !isStaged) return false;
      if (orderFilter === 'needs' && (isStaged || p.suggestions.get(i.key)?.source !== 'none')) return false;
      if (!q) return true;
      return [i.title, i.brand, i.store, i.locality, i.invoiceId, ...i.orderNumbers, ...i.stores]
        .filter(Boolean)
        .some((x) => String(x).toLowerCase().includes(q));
    });
  }, [p.items, p.staged, p.suggestions, orderFilter, orderQuery]);

  const stagedByVehicle = useMemo(() => {
    const m = new Map<string, PlanItem[]>();
    p.staged.forEach((v, k) => {
      const it = p.itemByKey.get(k);
      if (it) m.set(v, [...(m.get(v) || []), it]);
    });
    return m;
  }, [p.staged, p.itemByKey]);

  const visibleVehicles = useMemo(() => {
    const q = vehicleQuery.trim().toLowerCase();
    const rank = (v: (typeof p.vehicles)[number]) => (stagedByVehicle.has(v.vehicleid) ? 0 : v.is_assigned ? 1 : 2);
    return p.vehicles
      .filter((v) => {
        if (vehicleFilter === 'free' && (v.is_assigned || stagedByVehicle.has(v.vehicleid))) return false;
        if (vehicleFilter === 'trip' && !v.is_assigned) return false;
        if (vehicleFilter === 'plan' && !stagedByVehicle.has(v.vehicleid)) return false;
        if (!q) return true;
        return [v.vehicleid, v.vehicle_name, v.regn_no, v.brand_name, v.vendor_name, v.size_name, v.vehiclename, v.vehicletype, v.vehicleownership].filter(Boolean).some((x) => String(x).toLowerCase().includes(q));
      })
      .sort((a, b) => rank(a) - rank(b));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.vehicles, stagedByVehicle, vehicleFilter, vehicleQuery]);

  /* ---------------- totals ---------------- */

  const totalOrders = p.items.reduce((s, i) => s + i.orderCount, 0);
  const stagedItems = Array.from(p.staged.keys()).map((k) => p.itemByKey.get(k)).filter(Boolean) as PlanItem[];
  const stagedOrders = stagedItems.reduce((s, i) => s + i.orderCount, 0);
  const stagedUnits = stagedItems.reduce((s, i) => s + i.units, 0);
  const planCharges = Array.from(p.stagedCharges.values()).reduce(
    (acc, c) => ({ amount: acc.amount + c.amount, unpriced: acc.unpriced + c.unpriced }),
    { amount: 0, unpriced: 0 }
  );
  const onTrip = p.vehicles.filter((v) => v.is_assigned).length;
  const freeVehicles = p.vehicles.filter((v) => !v.is_assigned && !stagedByVehicle.has(v.vehicleid)).length;
  const selectedItems = Array.from(selected).map((k) => p.itemByKey.get(k)).filter(Boolean) as PlanItem[];
  const selectedOrders = selectedItems.reduce((s, i) => s + i.orderCount, 0);

  /* ---------------- interactions ---------------- */

  const toggle = (key: string, e: React.MouseEvent) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (e.shiftKey && lastClicked.current) {
        const keys = visibleItems.map((i) => i.key);
        const a = keys.indexOf(lastClicked.current);
        const b = keys.indexOf(key);
        if (a >= 0 && b >= 0) {
          keys.slice(Math.min(a, b), Math.max(a, b) + 1).forEach((k) => next.add(k));
          return next;
        }
      }
      next.has(key) ? next.delete(key) : next.add(key);
      return next;
    });
    lastClicked.current = key;
  };

  const allVisibleSelected = visibleItems.length > 0 && visibleItems.every((i) => selected.has(i.key));
  const toggleAll = () =>
    setSelected(allVisibleSelected ? new Set() : new Set(visibleItems.map((i) => i.key)));

  const assignTo = (keys: string[], vehicleId: string) => {
    if (!keys.length) return;
    p.stage(keys, vehicleId);
    setSelected(new Set());
  };

  const onDragStart = (e: DragStartEvent) => setDragKeys((e.active.data.current as any)?.keys || null);
  const onDragEnd = (e: DragEndEvent) => {
    const keys = (e.active.data.current as any)?.keys as string[] | undefined;
    const vehicleId = (e.over?.data.current as any)?.vehicleId as string | undefined;
    setDragKeys(null);
    if (keys && vehicleId) assignTo(keys, vehicleId);
  };

  const planningLabel = new Date(p.planningDate + 'T00:00:00').toLocaleDateString('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  });

  /* ---------------- render ---------------- */

  const header = (
    <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 2, flexWrap: 'wrap', gap: 1 }}>
      <Box>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="h4" component="h1">
            Vehicle Assignment
          </Typography>
          <Chip label="New" size="small" color="secondary" sx={{ fontWeight: 600 }} />
        </Stack>
        <Typography variant="body2" color="text.secondary">
          Planning deliveries for {planningLabel}. Pick orders, put them on vehicles, then commit the plan.
        </Typography>
      </Box>
      {onOpenClassic && (
        <Button size="small" startIcon={<ArrowBack />} onClick={onOpenClassic} sx={{ textTransform: 'none' }}>
          Back to classic view
        </Button>
      )}
    </Stack>
  );

  const toolbar = (
    <Paper variant="outlined" sx={{ p: 1.5, mb: 2, borderRadius: 2, display: 'flex', alignItems: 'center', gap: 1.5, flexWrap: 'wrap' }}>
      <FormControl size="small" sx={{ minWidth: 240 }}>
        <Select
          value={p.warehouse}
          displayEmpty
          onChange={(e) => p.setWarehouse(e.target.value)}
          startAdornment={<Warehouse fontSize="small" sx={{ mr: 1, color: 'text.secondary' }} />}
          renderValue={(v) => (v ? p.warehouseLabel : <Typography color="text.secondary" variant="body2">Choose a warehouse</Typography>)}
        >
          {p.warehouses.map((w) => (
            <MenuItem key={w.warehouse_id} value={String(w.warehouse_id)}>
              {w.label}
            </MenuItem>
          ))}
        </Select>
      </FormControl>

      <ToggleButtonGroup
        size="small"
        exclusive
        value={p.mode}
        onChange={(_, v) => {
          if (!v || v === p.mode) return;
          if (p.staged.size && !window.confirm('Switching between brand and invoice level clears the plan you have not committed. Continue?')) return;
          p.setMode(v);
        }}
        disabled={!p.warehouse}
      >
        <ToggleButton value="brand" sx={{ textTransform: 'none', px: 1.5 }}>
          By brand
        </ToggleButton>
        <ToggleButton value="invoice" sx={{ textTransform: 'none', px: 1.5 }}>
          By invoice
        </ToggleButton>
      </ToggleButtonGroup>

      <Box sx={{ flex: 1 }} />

      <Tooltip title="Stage a vehicle for every order: your rules first, then each store's usual vehicle from past trips. Nothing is saved until you commit.">
        <span>
          <Button
            size="small"
            variant="contained"
            color="secondary"
            disableElevation
            startIcon={p.suggesting ? <CircularProgress size={14} color="inherit" /> : <AutoAwesome />}
            onClick={p.suggest}
            disabled={!p.warehouse || p.suggesting || p.committing}
            sx={{ textTransform: 'none' }}
          >
            {p.suggesting ? 'Suggesting…' : 'Suggest a plan'}
          </Button>
        </span>
      </Tooltip>
      <Button size="small" variant="outlined" startIcon={<RuleIcon />} onClick={() => setRulesOpen(true)} disabled={!p.warehouse} sx={{ textTransform: 'none' }}>
        Rules
      </Button>
      <Button size="small" variant="outlined" startIcon={<RefreshOutlined />} onClick={p.reload} disabled={!p.warehouse || p.loading || p.committing} sx={{ textTransform: 'none' }}>
        Refresh
      </Button>
    </Paper>
  );

  if (!p.warehouse) {
    return (
      <Box>
        {header}
        {toolbar}
        {p.error && <Alert severity="error" sx={{ mb: 2 }}>{p.error}</Alert>}
        <Paper variant="outlined" sx={{ p: { xs: 3, md: 6 }, borderRadius: 3, textAlign: 'center' }}>
          <LocalShipping sx={{ fontSize: 48, color: 'primary.light', mb: 1 }} />
          <Typography variant="h6" gutterBottom>
            Which warehouse are you planning?
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
            Trips are planned one warehouse at a time: its orders and the vehicles working from it.
          </Typography>
          <Stack direction="row" spacing={1} justifyContent="center" flexWrap="wrap" useFlexGap>
            {p.warehouses.length === 0 && <CircularProgress size={20} />}
            {p.warehouses.map((w) => (
              <Chip key={w.warehouse_id} label={w.label} clickable onClick={() => p.setWarehouse(String(w.warehouse_id))} variant="outlined" color="primary" sx={{ fontSize: '0.9rem', px: 1 }} />
            ))}
          </Stack>
        </Paper>
      </Box>
    );
  }

  return (
    <DndContext sensors={sensors} collisionDetection={pointerWithin} onDragStart={onDragStart} onDragEnd={onDragEnd} onDragCancel={() => setDragKeys(null)}>
      <Box sx={{ pb: p.staged.size ? 9 : 0 }}>
        {header}
        {toolbar}

        <Stack direction="row" spacing={1.5} sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1.5 }} useFlexGap>
          <Stat icon={<Inventory2Outlined />} label="To assign" value={totalOrders - stagedOrders} hint={`${totalOrders} orders waiting for a trip`} />
          <Stat icon={<CheckCircleOutline />} label="In your plan" value={stagedOrders} hint={`on ${stagedByVehicle.size} vehicle${stagedByVehicle.size === 1 ? '' : 's'} · not saved yet`} tone="secondary.main" />
          <Stat icon={<LocalShipping />} label="Vehicles" value={`${freeVehicles} free`} hint={`${onTrip} already on a trip · ${p.vehicles.length} at ${p.warehouseLabel}`} tone="success.main" />
          <Stat
            icon={<CurrencyRupee />}
            label="Plan charges (estimate)"
            value={stagedOrders ? rupees(planCharges.amount) : '—'}
            hint={planCharges.unpriced ? `${planCharges.unpriced} customer charge${planCharges.unpriced === 1 ? '' : 's'} not priced` : 'per trip by truck size, per customer'}
            tone="warning.main"
          />
        </Stack>

        {p.error && <Alert severity="error" sx={{ mb: 1.5 }} onClose={() => p.setError(null)}>{p.error}</Alert>}
        {p.warning && <Alert severity="warning" sx={{ mb: 1.5 }} onClose={() => p.setWarning(null)}>{p.warning}</Alert>}
        {p.suggestSummary && (
          <Alert
            severity="info"
            icon={<AutoAwesome />}
            sx={{ mb: 1.5 }}
            onClose={() => p.setSuggestSummary(null)}
            action={
              needsYouCount > 0 ? (
                <Button color="inherit" size="small" onClick={() => setOrderFilter('needs')} sx={{ textTransform: 'none' }}>
                  Show the {needsYouCount} that need you
                </Button>
              ) : undefined
            }
          >
            {p.suggestSummary}
          </Alert>
        )}

        <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', lg: 'minmax(380px, 5fr) 7fr' }, gap: 2 }}>
          {/* ---------------- Orders ---------------- */}
          <Paper variant="outlined" sx={{ borderRadius: 2, display: 'flex', flexDirection: 'column', height: { lg: 'calc(100vh - 400px)' }, minHeight: 440, overflow: 'hidden' }}>
            <Box sx={{ p: 1.5, borderBottom: 1, borderColor: 'grey.200' }}>
              <Stack direction="row" alignItems="baseline" justifyContent="space-between" sx={{ mb: 1 }}>
                <Typography variant="h6">{p.mode === 'brand' ? 'Brand groups' : 'Orders'}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {visibleItems.length} shown
                </Typography>
              </Stack>
              <TextField
                size="small"
                fullWidth
                placeholder={p.mode === 'brand' ? 'Search brand, store or order' : 'Search order, store, brand, locality, invoice'}
                value={orderQuery}
                onChange={(e) => setOrderQuery(e.target.value)}
                slotProps={{ input: { startAdornment: <InputAdornment position="start"><Search fontSize="small" /></InputAdornment> } }}
                sx={{ mb: 1 }}
              />
              <ToggleButtonGroup size="small" exclusive value={orderFilter} onChange={(_, v) => v && setOrderFilter(v)} sx={{ flexWrap: 'wrap' }}>
                <ToggleButton value="todo" sx={{ textTransform: 'none', py: 0.25 }}>To assign</ToggleButton>
                <ToggleButton value="staged" sx={{ textTransform: 'none', py: 0.25 }}>In plan ({p.staged.size})</ToggleButton>
                {p.suggestions.size > 0 && (
                  <ToggleButton value="needs" sx={{ textTransform: 'none', py: 0.25 }}>Needs you ({needsYouCount})</ToggleButton>
                )}
                <ToggleButton value="all" sx={{ textTransform: 'none', py: 0.25 }}>All</ToggleButton>
              </ToggleButtonGroup>
            </Box>

            <Stack
              direction="row"
              alignItems="center"
              spacing={1}
              sx={(t) => ({
                px: 1,
                py: 0.5,
                borderBottom: 1,
                borderColor: 'grey.200',
                bgcolor: selected.size ? alpha(t.palette.primary.main, 0.06) : 'grey.50',
                minHeight: 40,
              })}
            >
              <Checkbox size="small" checked={allVisibleSelected} indeterminate={selected.size > 0 && !allVisibleSelected} onChange={toggleAll} disabled={!visibleItems.length} />
              {selected.size ? (
                <>
                  <Typography variant="body2" fontWeight={600} sx={{ flex: 1 }}>
                    {selected.size} selected{p.mode === 'brand' ? ` · ${selectedOrders} orders` : ''} — pick a vehicle on the right
                  </Typography>
                  <Button size="small" onClick={() => setSelected(new Set())} sx={{ textTransform: 'none' }}>Clear</Button>
                </>
              ) : (
                <Typography variant="caption" color="text.secondary">
                  Click to select (Shift-click for a range), then drag onto a vehicle or use its “Put here” button.
                </Typography>
              )}
            </Stack>

            <Box sx={{ flex: 1, overflowY: 'auto' }}>
              {p.loading ? (
                <Box sx={{ display: 'grid', placeItems: 'center', height: '100%', minHeight: 200 }}><CircularProgress /></Box>
              ) : visibleItems.length === 0 ? (
                <Box sx={{ p: 4, textAlign: 'center' }}>
                  <CheckCircleOutline sx={{ fontSize: 40, color: 'success.light' }} />
                  <Typography variant="body2" color="text.secondary">
                    {p.items.length === 0
                      ? `No orders waiting for a trip at ${p.warehouseLabel}.`
                      : orderFilter === 'todo' && !orderQuery
                      ? 'Everything is in your plan. Review the vehicles and commit.'
                      : 'Nothing matches.'}
                  </Typography>
                </Box>
              ) : (
                visibleItems.map((i) => (
                  <OrderRow
                    key={i.key}
                    item={i}
                    selected={selected.has(i.key)}
                    dragKeys={selected.has(i.key) ? Array.from(selected) : [i.key]}
                    stagedVehicle={p.staged.get(i.key)}
                    suggestion={p.suggestions.get(i.key)}
                    onToggle={(e) => toggle(i.key, e)}
                    onUnstage={() => p.unstage([i.key])}
                  />
                ))
              )}
            </Box>
          </Paper>

          {/* ---------------- Vehicles ---------------- */}
          <Paper variant="outlined" sx={{ borderRadius: 2, display: 'flex', flexDirection: 'column', height: { lg: 'calc(100vh - 400px)' }, minHeight: 440, overflow: 'hidden' }}>
            <Box sx={{ p: 1.5, borderBottom: 1, borderColor: 'grey.200', display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
              <Typography variant="h6" sx={{ mr: 1 }}>Vehicles</Typography>
              <ToggleButtonGroup size="small" exclusive value={vehicleFilter} onChange={(_, v) => v && setVehicleFilter(v)}>
                <ToggleButton value="all" sx={{ textTransform: 'none', py: 0.25 }}>All ({p.vehicles.length})</ToggleButton>
                <ToggleButton value="free" sx={{ textTransform: 'none', py: 0.25 }}>Free ({freeVehicles})</ToggleButton>
                <ToggleButton value="plan" sx={{ textTransform: 'none', py: 0.25 }}>In plan ({stagedByVehicle.size})</ToggleButton>
                <ToggleButton value="trip" sx={{ textTransform: 'none', py: 0.25 }}>On a trip ({onTrip})</ToggleButton>
              </ToggleButtonGroup>
              <Box sx={{ flex: 1 }} />
              <TextField
                size="small"
                placeholder="Find vehicle"
                value={vehicleQuery}
                onChange={(e) => setVehicleQuery(e.target.value)}
                slotProps={{ input: { startAdornment: <InputAdornment position="start"><Search fontSize="small" /></InputAdornment> } }}
                sx={{ width: 180 }}
              />
            </Box>
            <Box sx={{ flex: 1, overflowY: 'auto', p: 1.5, bgcolor: 'grey.50' }}>
              {p.loading ? (
                <Box sx={{ display: 'grid', placeItems: 'center', height: '100%', minHeight: 200 }}><CircularProgress /></Box>
              ) : visibleVehicles.length === 0 ? (
                <Typography variant="body2" color="text.secondary" sx={{ p: 4, textAlign: 'center' }}>
                  {p.vehicles.length === 0 ? `No vehicles work from ${p.warehouseLabel}. Set a vehicle's home warehouse in Admin › Vehicles.` : 'No vehicles match.'}
                </Typography>
              ) : (
                <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: 1.5, alignItems: 'start' }}>
                  {visibleVehicles.map((v) => (
                    <VehicleTile
                      key={v.vehicleid}
                      vehicle={v}
                      stagedItems={stagedByVehicle.get(v.vehicleid) || []}
                      stagedCharge={p.stagedCharges.get(v.vehicleid)}
                      selectionCount={selected.size}
                      dragging={!!dragKeys}
                      removing={!!v.trip_info && p.removingTrip === v.trip_info.trip_id}
                      onAssignSelection={() => assignTo(Array.from(selected), v.vehicleid)}
                      onUnstage={(k) => p.unstage([k])}
                      onRemoveTrip={() =>
                        v.trip_info && setConfirmTrip({ tripId: v.trip_info.trip_id, vehicleId: v.vehicleid, orders: v.trip_info.orders_count })
                      }
                    />
                  ))}
                </Box>
              )}
            </Box>
          </Paper>
        </Box>

        {/* ---------------- Plan bar ---------------- */}
        {p.staged.size > 0 && (
          <Paper
            elevation={8}
            sx={{
              position: 'fixed',
              bottom: 16,
              left: '50%',
              transform: 'translateX(-50%)',
              zIndex: (t) => t.zIndex.appBar,
              px: 2.5,
              py: 1.25,
              borderRadius: 3,
              display: 'flex',
              alignItems: 'center',
              gap: 2,
              bgcolor: 'grey.900',
              color: 'common.white',
              maxWidth: 'calc(100vw - 32px)',
              flexWrap: 'wrap',
            }}
          >
            <Box>
              <Typography variant="body2" fontWeight={600}>
                {stagedOrders} order{stagedOrders === 1 ? '' : 's'} on {stagedByVehicle.size} vehicle{stagedByVehicle.size === 1 ? '' : 's'}
              </Typography>
              <Typography variant="caption" sx={{ opacity: 0.75 }}>
                {stagedUnits.toLocaleString('en-IN')} units · ≈ {rupees(planCharges.amount)}
                {planCharges.unpriced ? ` · ${planCharges.unpriced} not priced` : ''} · not saved yet
              </Typography>
            </Box>
            <Button size="small" onClick={p.clearStaging} disabled={p.committing} sx={{ color: 'grey.300', textTransform: 'none' }}>
              Clear plan
            </Button>
            <Button
              size="small"
              variant="contained"
              disableElevation
              onClick={p.commit}
              disabled={p.committing}
              startIcon={p.committing ? <CircularProgress size={14} color="inherit" /> : <CheckCircleOutline />}
              sx={{ textTransform: 'none' }}
            >
              {p.committing ? 'Creating trips…' : `Create ${stagedByVehicle.size} trip${stagedByVehicle.size === 1 ? '' : 's'}`}
            </Button>
          </Paper>
        )}

        <DragOverlay dropAnimation={null}>
          {dragKeys && (
            <Paper elevation={6} sx={{ px: 1.5, py: 0.75, borderRadius: 5, bgcolor: 'primary.main', color: 'common.white', display: 'inline-flex', alignItems: 'center', gap: 1, cursor: 'grabbing' }}>
              <Inventory2Outlined fontSize="small" />
              <Typography variant="body2" fontWeight={600}>
                {dragKeys.length === 1 ? p.itemByKey.get(dragKeys[0])?.title : `${dragKeys.length} ${p.mode === 'brand' ? 'brand groups' : 'orders'}`}
              </Typography>
            </Paper>
          )}
        </DragOverlay>

        <PlanningRulesDialog open={rulesOpen} onClose={() => setRulesOpen(false)} warehouseId={p.warehouse} warehouseLabel={p.warehouseLabel} vehicles={p.vehicles.map((v) => v.vehicleid)}
          labels={Object.fromEntries(p.vehicles.map((v) => [v.vehicleid, v.display_name || v.vehicleid]))} />

        <Dialog open={!!confirmTrip} onClose={() => setConfirmTrip(null)}>
          <DialogTitle>Remove trip {confirmTrip?.tripId}?</DialogTitle>
          <DialogContent>
            <DialogContentText>
              The {confirmTrip?.orders} order{confirmTrip?.orders === 1 ? '' : 's'} on {confirmTrip?.vehicleId} go back to the list as unassigned. This
              saves straight away.
            </DialogContentText>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setConfirmTrip(null)}>Cancel</Button>
            <Button
              color="error"
              variant="contained"
              disableElevation
              onClick={() => {
                const t = confirmTrip;
                setConfirmTrip(null);
                if (t) p.removeTrip(t.tripId);
              }}
            >
              Remove trip
            </Button>
          </DialogActions>
        </Dialog>

        <Snackbar open={!!p.notice} autoHideDuration={4000} onClose={() => p.setNotice(null)} message={p.notice} anchorOrigin={{ vertical: 'top', horizontal: 'center' }} />
      </Box>
    </DndContext>
  );
};

export default VehicleAssignmentPage;
