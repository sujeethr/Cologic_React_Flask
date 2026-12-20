import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  tripPlanningService,
  PlanningWarehouse,
  PendingOrder,
  BrandGroup,
  Vehicle,
  TripAssignmentRequest,
  ChargeTotal,
} from '../../../services/tripPlanningService';
import { planningService, Suggestion, SuggestResult } from '../../../services/planningService';
import apiService from '../../../services/api';

export type Mode = 'brand' | 'invoice';

/** One row in the orders list: an invoice-level order or a brand group, with its staging key. */
export interface PlanItem {
  key: string; // order_<order_no> | group_<group_key>
  kind: 'order' | 'group';
  title: string; // order number or brand name
  brand: string;
  store?: string;
  locality?: string;
  units: number;
  orderCount: number;
  orderNumbers: string[];
  stores: string[];
  invoiceId?: string;
  invoiceAmount?: number;
  invoiceDate?: string;
  raw: PendingOrder | BrandGroup;
}

const toItem = (o: PendingOrder | BrandGroup): PlanItem => {
  if ('group_key' in o) {
    return {
      key: `group_${o.group_key}`,
      kind: 'group',
      title: o.brand_name,
      brand: o.brand_name,
      units: o.total_quantity,
      orderCount: o.order_count,
      orderNumbers: o.order_numbers || [],
      stores: o.stores || [],
      raw: o,
    };
  }
  return {
    key: `order_${o.order_no}`,
    kind: 'order',
    title: o.order_number,
    brand: o.brand_name,
    store: o.store_name,
    locality: o.locality,
    units: o.quantity,
    orderCount: 1,
    orderNumbers: [o.order_number],
    stores: o.store_name ? [o.store_name] : [],
    invoiceId: o.invoice_id,
    invoiceAmount: o.invoice_amount,
    invoiceDate: o.invoice_date,
    raw: o,
  };
};

const tomorrowIso = () => {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d.toISOString().split('T')[0];
};

/**
 * State and actions of the Vehicle Assignment screen. Same backend calls and the same
 * stage-then-commit flow as the classic TripPlanningPage: nothing is written until Commit.
 */
export function useAssignmentPlan() {
  const [mode, setMode] = useState<Mode>('brand');
  const [warehouse, setWarehouse] = useState('');   // warehouse_id being planned (city derived from it)
  const [planningDate] = useState(tomorrowIso);
  const [warehouses, setWarehouses] = useState<PlanningWarehouse[]>([]);
  const warehouseLabel = warehouses.find((w) => String(w.warehouse_id) === warehouse)?.label || '';
  const [rawOrders, setRawOrders] = useState<(PendingOrder | BrandGroup)[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadedMode, setLoadedMode] = useState<Mode | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [staged, setStaged] = useState<Map<string, string>>(new Map()); // item key -> vehicle id
  const [stagedCharges, setStagedCharges] = useState<Map<string, ChargeTotal>>(new Map());
  const [committing, setCommitting] = useState(false);
  const [removingTrip, setRemovingTrip] = useState<number | null>(null);

  const [suggestions, setSuggestions] = useState<Map<string, Suggestion>>(new Map());
  const [suggesting, setSuggesting] = useState(false);
  const [suggestSummary, setSuggestSummary] = useState<string | null>(null);
  const [pendingSuggest, setPendingSuggest] = useState<SuggestResult | null>(null);

  const items = useMemo(() => rawOrders.map(toItem), [rawOrders]);
  const itemByKey = useMemo(() => new Map(items.map((i) => [i.key, i])), [items]);

  useEffect(() => {
    tripPlanningService
      .getWarehouses()
      .then(setWarehouses)
      .catch((e: any) => setError(`Failed to load warehouses: ${e.message}`));
  }, []);

  const load = useCallback(async () => {
    if (!warehouse) {
      setRawOrders([]);
      setVehicles([]);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [o, v] = await Promise.all([
        tripPlanningService.getPendingOrders(warehouse, undefined, mode),
        tripPlanningService.getAvailableVehicles(warehouse, undefined),
      ]);
      setRawOrders(
        o.orders.map((x: any) => ('order_numbers' in x ? { ...x, order_numbers: x.order_numbers || [], stores: x.stores || [] } : x))
      );
      setVehicles(v.vehicles);
      setLoadedMode(mode);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [warehouse, mode]);

  useEffect(() => {
    load();
  }, [load]);

  // Staged keys belong to one mode and one warehouse: start clean when either changes
  useEffect(() => {
    setStaged(new Map());
    setSuggestions(new Map());
    setSuggestSummary(null);
  }, [warehouse]);
  useEffect(() => {
    if (!pendingSuggest) setStaged(new Map());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  // Delivery charges of the staged plan, per vehicle (debounced)
  useEffect(() => {
    const byVehicle: Record<string, string[]> = {};
    staged.forEach((vehicleId, key) => {
      const it = itemByKey.get(key);
      if (it) byVehicle[vehicleId] = [...(byVehicle[vehicleId] || []), ...it.orderNumbers];
    });
    if (Object.keys(byVehicle).length === 0) {
      setStagedCharges(new Map());
      return;
    }
    let cancelled = false;
    const t = setTimeout(() => {
      apiService
        .post('/contracts/quote/plan', { date: planningDate || undefined, vehicles: byVehicle })
        .then((r: any) => {
          if (cancelled) return;
          const m = new Map<string, ChargeTotal>();
          Object.entries(r.data || {}).forEach(([v, c]: [string, any]) =>
            m.set(v, { amount: c.amount, customers: (c.customers || []).length, unpriced: c.unpriced, included: c.included, truck: c.truck })
          );
          setStagedCharges(m);
        })
        .catch(() => {
          if (!cancelled) setStagedCharges(new Map());
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [staged, itemByKey, planningDate]);

  const stage = useCallback((keys: string[], vehicleId: string) => {
    setStaged((prev) => {
      const next = new Map(prev);
      keys.forEach((k) => next.set(k, vehicleId));
      return next;
    });
  }, []);

  const unstage = useCallback((keys: string[]) => {
    setStaged((prev) => {
      const next = new Map(prev);
      keys.forEach((k) => next.delete(k));
      return next;
    });
  }, []);

  const clearStaging = useCallback(() => {
    setStaged(new Map());
    setSuggestions(new Map());
    setSuggestSummary(null);
  }, []);

  const applySuggestions = useCallback(
    (result: SuggestResult) => {
      const onScreen = new Set(items.filter((i) => i.kind === 'order').map((i) => i.key));
      const vehicleIds = new Set(vehicles.map((v) => v.vehicleid));
      const map = new Map<string, Suggestion>();
      const next = new Map(staged);
      result.orders.forEach((s) => {
        const key = `order_${s.order_no}`;
        if (!onScreen.has(key)) return;
        map.set(key, s);
        if (s.vehicle_id && vehicleIds.has(s.vehicle_id) && !next.has(key)) next.set(key, s.vehicle_id);
      });
      setStaged(next);
      setSuggestions(map);
      const { total, by_rule, by_history, needs_you } = result.summary;
      setSuggestSummary(
        total === 0
          ? 'No unassigned orders to suggest for at this warehouse.'
          : `Suggested vehicles for ${by_rule + by_history} of ${total} orders ` +
              `(${by_rule} by rules, ${by_history} from past trips)` +
              (needs_you ? `; ${needs_you} need${needs_you === 1 ? 's' : ''} you` : '') +
              '. Review, change any you disagree with, then commit.'
      );
    },
    [items, vehicles, staged]
  );

  const suggest = useCallback(async () => {
    if (!warehouse) return;
    setSuggesting(true);
    setError(null);
    try {
      const result = await planningService.suggest(warehouse, planningDate);
      if (mode !== 'invoice') {
        // Suggestions are per order: switch to invoice level, then stage once those orders are loaded
        setPendingSuggest(result);
        setMode('invoice');
      } else {
        applySuggestions(result);
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSuggesting(false);
    }
  }, [warehouse, planningDate, mode, applySuggestions]);

  useEffect(() => {
    if (pendingSuggest && mode === 'invoice' && loadedMode === 'invoice' && !loading) {
      applySuggestions(pendingSuggest);
      setPendingSuggest(null);
    }
  }, [pendingSuggest, mode, loadedMode, loading, applySuggestions]);

  const commit = useCallback(async () => {
    if (staged.size === 0) return;
    setCommitting(true);
    const byVehicle = new Map<string, string[]>();
    staged.forEach((vehicleId, key) => {
      byVehicle.set(vehicleId, [...(byVehicle.get(vehicleId) || []), key.replace(/^(order_|group_)/, '')]);
    });
    const errors: string[] = [];
    const warnings: string[] = [];
    const done: string[] = [];
    try {
      // One vehicle at a time, so each trip and warehouse order gets its own id
      for (const [vehicleId, orders] of Array.from(byVehicle.entries())) {
        const request: TripAssignmentRequest = { vehicle_id: vehicleId, orders, mode, planning_date: planningDate, warehouse_id: warehouse };
        try {
          const r = await tripPlanningService.assignOrdersToTrip(request);
          if (!r.isSuccess) {
            errors.push(`${vehicleId}: ${r.message}`);
            continue;
          }
          done.push(vehicleId);
          (r.data?.warehouse_warnings || []).forEach((w: string) => warnings.push(`${vehicleId}: ${w}`));
        } catch (e: any) {
          errors.push(`${vehicleId}: ${e.message}`);
        }
      }
      // Drop what was committed from the plan; keep the failures staged so they can be retried
      setStaged((prev) => {
        const next = new Map(prev);
        prev.forEach((v, k) => {
          if (done.includes(v)) next.delete(k);
        });
        return next;
      });
      if (errors.length) setError(`Some vehicles failed: ${errors.join('; ')}`);
      else {
        setSuggestions(new Map());
        setSuggestSummary(null);
      }
      setWarning(warnings.length ? warnings.join('; ') : null);
      if (done.length) setNotice(`Created trips for ${done.length} vehicle${done.length === 1 ? '' : 's'}.`);
      await load();
    } finally {
      setCommitting(false);
    }
  }, [staged, mode, planningDate, warehouse, load]);

  const removeTrip = useCallback(
    async (tripId: number) => {
      setRemovingTrip(tripId);
      try {
        const r = await tripPlanningService.unassignOrdersFromTrip(tripId);
        if (r.isSuccess) {
          setNotice(`Trip ${tripId} removed; its orders are back in the list.`);
          await load();
        } else setError(r.message);
      } catch (e: any) {
        setError(e.message);
      } finally {
        setRemovingTrip(null);
      }
    },
    [load]
  );

  return {
    mode, setMode, warehouse, setWarehouse, warehouseLabel, planningDate, warehouses,
    items, itemByKey, vehicles, loading, error, setError, warning, setWarning, notice, setNotice,
    staged, stage, unstage, clearStaging, stagedCharges, committing, commit,
    removeTrip, removingTrip, reload: load,
    suggestions, suggesting, suggest, suggestSummary, setSuggestSummary,
  };
}

export type AssignmentPlan = ReturnType<typeof useAssignmentPlan>;
