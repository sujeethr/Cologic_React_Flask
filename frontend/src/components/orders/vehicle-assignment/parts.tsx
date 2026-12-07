import React from 'react';
import { Box, Button, Checkbox, Chip, CircularProgress, IconButton, Stack, Tooltip, Typography, alpha } from '@mui/material';
import { useDraggable, useDroppable } from '@dnd-kit/core';
import {
  Close as CloseIcon,
  DragIndicator,
  LocalShipping,
  Storefront,
  AutoAwesome,
  Rule as RuleIcon,
  HelpOutline,
  DeleteOutline,
  ArrowForward,
} from '@mui/icons-material';
import { Vehicle, ChargeTotal } from '../../../services/tripPlanningService';
import { Suggestion } from '../../../services/planningService';
import { ChargeCell } from '../ChargeInfo';
import { PlanItem } from './useAssignmentPlan';

export const rupees = (n: number) => '₹' + Math.round(n).toLocaleString('en-IN');

/* ------------------------------------------------------------------ */
/* Suggestion badge                                                    */
/* ------------------------------------------------------------------ */

export const SuggestionBadge: React.FC<{ s: Suggestion; stagedVehicle?: string }> = ({ s, stagedVehicle }) => {
  const changed = stagedVehicle && s.vehicle_id && stagedVehicle !== s.vehicle_id;
  const tip = (
    <Box sx={{ maxWidth: 320 }}>
      <div>{s.reason}</div>
      {changed && <div style={{ marginTop: 4, fontStyle: 'italic' }}>You changed this from the suggested {s.vehicle_id}.</div>}
      {s.warnings.map((w, i) => (
        <div key={i} style={{ marginTop: 4 }}>• {w}</div>
      ))}
      {s.alternatives?.length > 0 && (
        <div style={{ marginTop: 4, opacity: 0.8 }}>
          Also used: {s.alternatives.map((a) => `${a.vehicle_id} (${a.orders})`).join(', ')}
        </div>
      )}
    </Box>
  );
  const props =
    s.source === 'none'
      ? { label: 'Needs you', color: 'warning' as const, icon: <HelpOutline /> }
      : s.source === 'rule'
      ? { label: changed ? 'Rule · changed' : 'Rule', color: 'secondary' as const, icon: <RuleIcon /> }
      : {
          label: `${changed ? 'Changed · ' : ''}History ${s.confidence !== null ? Math.round(s.confidence * 100) + '%' : ''}`,
          color: (s.confidence ?? 1) < 0.6 ? ('warning' as const) : ('info' as const),
          icon: <AutoAwesome />,
        };
  return (
    <Tooltip title={tip} arrow>
      <Chip
        size="small"
        variant="outlined"
        {...props}
        sx={{ height: 20, fontSize: '0.68rem', '& .MuiChip-icon': { fontSize: 13 }, cursor: 'help' }}
      />
    </Tooltip>
  );
};

/* ------------------------------------------------------------------ */
/* Order / brand-group row                                             */
/* ------------------------------------------------------------------ */

interface OrderRowProps {
  item: PlanItem;
  selected: boolean;
  dragKeys: string[]; // what moves if this row is dragged (the selection, if it is part of it)
  stagedVehicle?: string;
  suggestion?: Suggestion;
  onToggle: (e: React.MouseEvent) => void;
  onUnstage: () => void;
}

export const OrderRow: React.FC<OrderRowProps> = ({ item, selected, dragKeys, stagedVehicle, suggestion, onToggle, onUnstage }) => {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: `item-${item.key}`,
    data: { keys: dragKeys },
  });
  const isGroup = item.kind === 'group';
  const groupCharge = isGroup ? (item.raw as any).charge as ChargeTotal | null | undefined : undefined;
  const orderCharge = !isGroup ? (item.raw as any).charge : undefined;

  const subtitle = isGroup
    ? `${item.orderCount} orders · ${item.stores.length} store${item.stores.length === 1 ? '' : 's'}`
    : [item.brand, item.store, item.locality].filter(Boolean).join(' · ');

  return (
    <Box
      ref={setNodeRef}
      {...listeners}
      {...attributes}
      onClick={onToggle}
      sx={(t) => ({
        display: 'flex',
        alignItems: 'center',
        gap: 1,
        px: 1,
        py: 1,
        borderBottom: `1px solid ${t.palette.grey[200]}`,
        cursor: 'pointer',
        userSelect: 'none',
        opacity: isDragging ? 0.4 : 1,
        bgcolor: selected ? alpha(t.palette.primary.main, 0.08) : 'transparent',
        boxShadow: selected ? `inset 3px 0 0 ${t.palette.primary.main}` : 'none',
        '&:hover': { bgcolor: selected ? alpha(t.palette.primary.main, 0.12) : t.palette.grey[50] },
        '&:hover .drag-handle': { opacity: 1 },
      })}
    >
      <Box
        className="drag-handle"
        sx={{ display: 'flex', color: 'text.disabled', cursor: 'grab', opacity: 0.4 }}
      >
        <DragIndicator fontSize="small" />
      </Box>
      <Checkbox size="small" checked={selected} sx={{ p: 0.25 }} tabIndex={-1} />

      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ minWidth: 0 }}>
          <Typography variant="body2" fontWeight={600} noWrap>
            {item.title}
          </Typography>
          {suggestion && <SuggestionBadge s={suggestion} stagedVehicle={stagedVehicle} />}
        </Stack>
        <Typography variant="caption" color="text.secondary" noWrap component="div">
          {subtitle}
        </Typography>
        {isGroup && item.stores.length > 0 && (
          <Typography variant="caption" color="text.disabled" noWrap component="div">
            <Storefront sx={{ fontSize: 11, mr: 0.5, verticalAlign: 'middle' }} />
            {item.stores.slice(0, 3).join(', ')}
            {item.stores.length > 3 ? ` +${item.stores.length - 3}` : ''}
          </Typography>
        )}
      </Box>

      <Box sx={{ textAlign: 'right', flexShrink: 0 }}>
        <Typography variant="body2" fontWeight={500}>
          {item.units.toLocaleString('en-IN')} <Typography component="span" variant="caption" color="text.secondary">units</Typography>
        </Typography>
        {orderCharge ? (
          <Box onClick={(e) => e.stopPropagation()}>
            <ChargeCell charge={orderCharge} />
          </Box>
        ) : groupCharge ? (
          <Typography variant="caption" color={groupCharge.unpriced ? 'warning.main' : 'text.secondary'}>
            ~{rupees(groupCharge.amount)}
            {groupCharge.unpriced ? ` · ${groupCharge.unpriced} no rate` : ''}
          </Typography>
        ) : item.invoiceAmount ? (
          <Typography variant="caption" color="text.secondary">
            Inv {rupees(item.invoiceAmount)}
          </Typography>
        ) : null}
      </Box>

      {stagedVehicle && (
        <Chip
          size="small"
          color="primary"
          icon={<LocalShipping />}
          label={stagedVehicle}
          onDelete={(e: any) => {
            e?.stopPropagation?.();
            onUnstage();
          }}
          onClick={(e) => e.stopPropagation()}
          sx={{ flexShrink: 0, maxWidth: 150 }}
        />
      )}
    </Box>
  );
};

/* ------------------------------------------------------------------ */
/* Vehicle tile (drop target)                                          */
/* ------------------------------------------------------------------ */

interface VehicleTileProps {
  vehicle: Vehicle;
  stagedItems: PlanItem[];
  stagedCharge?: ChargeTotal;
  selectionCount: number;
  dragging: boolean;
  removing: boolean;
  onAssignSelection: () => void;
  onUnstage: (key: string) => void;
  onRemoveTrip: () => void;
}

export const VehicleTile: React.FC<VehicleTileProps> = ({
  vehicle,
  stagedItems,
  stagedCharge,
  selectionCount,
  dragging,
  removing,
  onAssignSelection,
  onUnstage,
  onRemoveTrip,
}) => {
  const { setNodeRef, isOver } = useDroppable({ id: `vehicle-${vehicle.vehicleid}`, data: { vehicleId: vehicle.vehicleid } });
  const trip = vehicle.is_assigned ? vehicle.trip_info : undefined;
  const stagedUnits = stagedItems.reduce((s, i) => s + i.units, 0);
  const stagedOrders = stagedItems.reduce((s, i) => s + i.orderCount, 0);
  const hasPlan = stagedItems.length > 0;

  const state: 'plan' | 'trip' | 'free' = hasPlan ? 'plan' : trip ? 'trip' : 'free';
  const accent = { plan: 'primary.main', trip: 'success.main', free: 'grey.300' }[state];

  return (
    <Box
      ref={setNodeRef}
      sx={(t) => ({
        position: 'relative',
        borderRadius: 2,
        border: `1px solid ${isOver ? t.palette.primary.main : t.palette.grey[200]}`,
        bgcolor: isOver ? alpha(t.palette.primary.main, 0.06) : 'background.paper',
        boxShadow: isOver ? `0 0 0 3px ${alpha(t.palette.primary.main, 0.25)}` : '0 1px 2px rgba(15,23,42,0.06)',
        outline: dragging && !isOver ? `1px dashed ${t.palette.grey[400]}` : 'none',
        outlineOffset: 2,
        transition: 'box-shadow .15s, border-color .15s, background-color .15s',
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
      })}
    >
      <Box sx={{ height: 4, bgcolor: accent }} />
      {removing && (
        <Box sx={{ position: 'absolute', inset: 0, bgcolor: 'rgba(255,255,255,.7)', display: 'grid', placeItems: 'center', zIndex: 2 }}>
          <CircularProgress size={22} />
        </Box>
      )}

      <Box sx={{ p: 1.5, pb: 1, display: 'flex', alignItems: 'flex-start', gap: 1 }}>
        <LocalShipping sx={{ fontSize: 20, color: accent, mt: 0.25 }} />
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="body2" fontWeight={700} noWrap sx={{ letterSpacing: 0.3 }}>
            {vehicle.vehicle_name || vehicle.vehicleid}
          </Typography>
          <Typography variant="caption" color="text.secondary" noWrap component="div">
            {[vehicle.regn_no || 'no truck', vehicle.size_name || vehicle.vehicletype, vehicle.temperature,
              vehicle.brand_name || vehicle.vendor_name || vehicle.vehicleownership]
              .filter(Boolean)
              .join(' · ')}
          </Typography>
        </Box>
        {state === 'free' && <Chip size="small" label="Free" variant="outlined" sx={{ height: 20, fontSize: '0.68rem' }} />}
        {trip && (
          <Chip size="small" color="success" label={`Trip ${trip.trip_id}`} sx={{ height: 20, fontSize: '0.68rem' }} />
        )}
      </Box>

      {trip && (
        <Box sx={{ mx: 1.5, mb: 1, px: 1, py: 0.75, borderRadius: 1, bgcolor: (t) => alpha(t.palette.success.main, 0.08) }}>
          <Stack direction="row" alignItems="center" justifyContent="space-between">
            <Typography variant="caption" fontWeight={600} color="success.dark">
              {trip.orders_count} order{trip.orders_count === 1 ? '' : 's'} on this trip
            </Typography>
            <Tooltip title="Take all orders off this trip">
              <IconButton size="small" color="error" onClick={onRemoveTrip} sx={{ p: 0.25 }}>
                <DeleteOutline fontSize="small" />
              </IconButton>
            </Tooltip>
          </Stack>
          {trip.charge && (
            <Typography variant="caption" color="text.secondary" component="div">
              Charges {rupees(trip.charge.amount)}
              {trip.charge.drops !== undefined ? ` · ${trip.charge.drops} drop${trip.charge.drops === 1 ? '' : 's'}` : ''}
              {trip.charge.included ? ` · ${trip.charge.included} in contract` : ''}
              {trip.charge.unpriced > 0 && <Box component="span" sx={{ color: 'warning.main' }}> · {trip.charge.unpriced} no rate</Box>}
            </Typography>
          )}
        </Box>
      )}

      {hasPlan && (
        <Box sx={{ mx: 1.5, mb: 1, borderRadius: 1, border: (t) => `1px dashed ${t.palette.primary.light}`, bgcolor: (t) => alpha(t.palette.primary.main, 0.04) }}>
          <Stack direction="row" justifyContent="space-between" sx={{ px: 1, pt: 0.75 }}>
            <Typography variant="caption" fontWeight={600} color="primary.main">
              In plan · {stagedOrders} order{stagedOrders === 1 ? '' : 's'} · {stagedUnits.toLocaleString('en-IN')} units
            </Typography>
            {stagedCharge && (
              <Typography variant="caption" color={stagedCharge.unpriced ? 'warning.main' : 'text.secondary'}>
                ≈ {rupees(stagedCharge.amount)}
              </Typography>
            )}
          </Stack>
          <Box sx={{ maxHeight: 132, overflowY: 'auto', px: 0.5, pb: 0.5 }}>
            {stagedItems.map((i) => (
              <Stack key={i.key} direction="row" alignItems="center" spacing={0.5} sx={{ px: 0.5, py: 0.25, borderRadius: 0.5, '&:hover': { bgcolor: 'grey.100' } }}>
                <Typography variant="caption" fontWeight={500} noWrap sx={{ flex: 1, minWidth: 0 }}>
                  {i.title}
                  {i.store && (
                    <Typography component="span" variant="caption" color="text.secondary">
                      {' '}· {i.store}
                    </Typography>
                  )}
                </Typography>
                <Typography variant="caption" color="text.secondary">{i.units}</Typography>
                <IconButton size="small" onClick={() => onUnstage(i.key)} sx={{ p: 0.25 }} aria-label={`Take ${i.title} off ${vehicle.vehicleid}`}>
                  <CloseIcon sx={{ fontSize: 14 }} />
                </IconButton>
              </Stack>
            ))}
          </Box>
          {stagedCharge && stagedCharge.unpriced > 0 && (
            <Typography variant="caption" color="warning.main" sx={{ px: 1, pb: 0.5, display: 'block' }}>
              {stagedCharge.unpriced} drop{stagedCharge.unpriced === 1 ? '' : 's'} without a rate
            </Typography>
          )}
        </Box>
      )}

      <Box sx={{ mt: 'auto', px: 1.5, pb: 1.5 }}>
        {selectionCount > 0 ? (
          <Button fullWidth size="small" variant="contained" disableElevation endIcon={<ArrowForward />} onClick={onAssignSelection} sx={{ textTransform: 'none' }}>
            Put {selectionCount} here
          </Button>
        ) : (
          !hasPlan && !trip && (
            <Typography variant="caption" color="text.disabled" sx={{ display: 'block', textAlign: 'center', py: 0.5 }}>
              Drop orders here
            </Typography>
          )
        )}
      </Box>
    </Box>
  );
};
