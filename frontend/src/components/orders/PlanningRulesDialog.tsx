import React, { useCallback, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  IconButton,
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
} from '@mui/material';
import { Add as AddIcon, Delete as DeleteIcon } from '@mui/icons-material';
import { planningService, PlanningRule } from '../../services/planningService';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';
const authHeaders = () => ({ Authorization: `Bearer ${localStorage.getItem('access_token') || ''}` });

// Which inputs each rule type needs
const NEEDS: Record<string, Array<'brand' | 'brands' | 'store' | 'locality' | 'localities' | 'number' | 'date'>> = {
  pin_store: ['store'],
  pin_brand: ['brand', 'locality'],
  pin_locality: ['locality'],
  vehicle_brands_only: ['brands'],
  vehicle_localities_only: ['localities'],
  max_stops: ['number'],
  max_units: ['number'],
  vehicle_unavailable: ['date'],
};

interface Option {
  id: number;
  label: string;
}

const emptyDraft = (warehouseId: string): Partial<PlanningRule> => ({
  rule_type: 'pin_store',
  warehouse_id: Number(warehouseId) || null,
  vehicle_id: '',
  brand_id: null,
  store_id: null,
  locality: '',
  value_int: null,
  value_list: [],
  on_date: null,
  priority: 100,
  active: true,
  note: '',
});

/** Rules the planning assistant applies before it looks at past trips. */
const PlanningRulesDialog: React.FC<{ open: boolean; onClose: () => void; warehouseId: string; warehouseLabel: string; vehicles: string[];
  /** vehicle ID → "name · registration", from the planning vehicle list */
  labels?: Record<string, string> }> = ({
  open,
  onClose,
  warehouseId,
  warehouseLabel,
  vehicles,
  labels = {},
}) => {
  const [rules, setRules] = useState<PlanningRule[]>([]);
  const [types, setTypes] = useState<Array<{ type: string; label: string }>>([]);
  const [brands, setBrands] = useState<Option[]>([]);
  const [storeOptions, setStoreOptions] = useState<Option[]>([]);
  const [storeQuery, setStoreQuery] = useState('');
  const [draft, setDraft] = useState<Partial<PlanningRule>>(emptyDraft(warehouseId));
  const [selectedStore, setSelectedStore] = useState<Option | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const brandName = useMemo(() => new Map(brands.map((b) => [String(b.id), b.label])), [brands]);

  const load = useCallback(async () => {
    if (!warehouseId) return;
    setLoading(true);
    setError('');
    try {
      setRules(await planningService.listRules(warehouseId));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [warehouseId]);

  useEffect(() => {
    if (!open) return;
    setDraft(emptyDraft(warehouseId));
    setSelectedStore(null);
    load();
    planningService.ruleTypes().then(setTypes).catch(() => undefined);
    axios
      .get(`${API_BASE_URL}/orders/dropdown/brands`, { headers: authHeaders() })
      .then((r) => setBrands((r.data.data || []).map((b: any) => ({ id: Number(b.Key), label: b.Value }))))
      .catch(() => undefined);
  }, [open, warehouseId, load]);

  // Store search (by name or locality)
  useEffect(() => {
    if (!open || storeQuery.trim().length < 2) return;
    const t = setTimeout(() => {
      axios
        .get(`${API_BASE_URL}/orders/stores`, { headers: authHeaders(), params: { search: storeQuery, per_page: 20 } })
        .then((r) =>
          setStoreOptions(
            (r.data.data || []).map((s: any) => ({ id: s.store_id, label: `${s.store_name}${s.store_locality ? ' · ' + s.store_locality : ''}` }))
          )
        )
        .catch(() => undefined);
    }, 300);
    return () => clearTimeout(t);
  }, [storeQuery, open]);

  const needs = NEEDS[draft.rule_type || 'pin_store'] || [];

  const describe = (r: PlanningRule) => {
    switch (r.rule_type) {
      case 'pin_store':
        return `Store: ${r.store_name || r.store_id}`;
      case 'pin_brand':
        return `Brand: ${r.brand_name || r.brand_id}${r.locality ? ` in ${r.locality}` : ''}`;
      case 'pin_locality':
        return `Locality: ${r.locality}`;
      case 'vehicle_brands_only':
        return `Brands: ${(r.value_list || []).map((id) => brandName.get(id) || id).join(', ')}`;
      case 'vehicle_localities_only':
        return `Localities: ${(r.value_list || []).join(', ')}`;
      case 'max_stops':
        return `Max ${r.value_int} stops`;
      case 'max_units':
        return `Max ${r.value_int} units`;
      case 'vehicle_unavailable':
        return r.on_date ? `On ${r.on_date}` : 'Until switched off';
      default:
        return '';
    }
  };

  const toggle = async (r: PlanningRule) => {
    try {
      await planningService.updateRule(r.rule_id!, { active: !r.active });
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const remove = async (r: PlanningRule) => {
    if (!window.confirm(`Delete this rule?\n\n${r.type_label}: ${r.vehicle_id} (${describe(r)})`)) return;
    try {
      await planningService.deleteRule(r.rule_id!);
      load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const validationError = () => {
    if (!draft.vehicle_id) return 'Choose a vehicle';
    if (needs.includes('store') && !draft.store_id) return 'Choose a store';
    if (needs.includes('brand') && !draft.brand_id) return 'Choose a brand';
    if (needs.includes('brands') && !(draft.value_list || []).length) return 'Choose at least one brand';
    if (draft.rule_type === 'pin_locality' && !draft.locality?.trim()) return 'Enter a locality';
    if (needs.includes('localities') && !(draft.value_list || []).length) return 'Enter at least one locality';
    if (needs.includes('number') && !(draft.value_int && draft.value_int > 0)) return 'Enter a number above 0';
    return '';
  };

  const save = async () => {
    const v = validationError();
    if (v) {
      setError(v);
      return;
    }
    setSaving(true);
    setError('');
    try {
      const body: Partial<PlanningRule> = {
        rule_type: draft.rule_type,
        warehouse_id: Number(warehouseId) || null,
        vehicle_id: draft.vehicle_id,
        priority: draft.priority ?? 100,
        active: true,
        note: draft.note || null,
        brand_id: needs.includes('brand') ? draft.brand_id : null,
        store_id: needs.includes('store') ? draft.store_id : null,
        locality: needs.includes('locality') ? draft.locality || null : null,
        value_int: needs.includes('number') ? draft.value_int : null,
        value_list: needs.includes('brands') || needs.includes('localities') ? draft.value_list : null,
        on_date: needs.includes('date') ? draft.on_date || null : null,
      };
      await planningService.createRule(body);
      setDraft(emptyDraft(warehouseId));
      setSelectedStore(null);
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle>
        Planning rules · {warehouseLabel}
        <Typography variant="body2" color="text.secondary">
          Suggest applies these first (lowest priority number first); past trips only fill the gaps. Restrictions and
          limits also apply to suggestions from past trips.
        </Typography>
      </DialogTitle>
      <DialogContent dividers>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError('')}>
            {error}
          </Alert>
        )}

        {/* Existing rules */}
        {loading ? (
          <Box textAlign="center" py={3}>
            <CircularProgress size={24} />
          </Box>
        ) : rules.length === 0 ? (
          <Alert severity="info" sx={{ mb: 2 }}>
            No rules for {warehouseLabel} yet. Suggestions come from past trips only.
          </Alert>
        ) : (
          <TableContainer component={Paper} variant="outlined" sx={{ mb: 3 }}>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>On</TableCell>
                  <TableCell>Rule</TableCell>
                  <TableCell>Vehicle</TableCell>
                  <TableCell>Applies to</TableCell>
                  <TableCell align="right">Priority</TableCell>
                  <TableCell>Note</TableCell>
                  <TableCell />
                </TableRow>
              </TableHead>
              <TableBody>
                {rules.map((r) => (
                  <TableRow key={r.rule_id} sx={{ opacity: r.active ? 1 : 0.6 }}>
                    <TableCell>
                      <Switch size="small" checked={r.active} onChange={() => toggle(r)} />
                    </TableCell>
                    <TableCell>{r.type_label}</TableCell>
                    <TableCell>
                      <Chip size="small" label={(r.vehicle_id && labels[r.vehicle_id]) || r.vehicle_id} />
                    </TableCell>
                    <TableCell>{describe(r)}</TableCell>
                    <TableCell align="right">{r.priority}</TableCell>
                    <TableCell sx={{ maxWidth: 260, fontSize: '0.75rem', color: 'text.secondary' }}>{r.note}</TableCell>
                    <TableCell>
                      <Tooltip title="Delete rule">
                        <IconButton size="small" onClick={() => remove(r)} aria-label="Delete rule">
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        )}

        {/* New rule */}
        <Typography variant="subtitle2" sx={{ mb: 1.5 }}>
          Add a rule
        </Typography>
        <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems={{ md: 'flex-start' }} flexWrap="wrap" useFlexGap>
          <FormControl size="small" sx={{ minWidth: 260 }}>
            <InputLabel>Rule</InputLabel>
            <Select
              label="Rule"
              value={draft.rule_type}
              onChange={(e) => setDraft({ ...emptyDraft(warehouseId), rule_type: e.target.value, vehicle_id: draft.vehicle_id })}
            >
              {types.map((t) => (
                <MenuItem key={t.type} value={t.type}>
                  {t.label}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControl size="small" sx={{ minWidth: 240 }}>
            <InputLabel>Vehicle</InputLabel>
            <Select label="Vehicle" value={draft.vehicle_id || ''} onChange={(e) => setDraft({ ...draft, vehicle_id: e.target.value })}>
              {vehicles.map((v) => (
                <MenuItem key={v} value={v}>
                  {labels[v] || v}
                </MenuItem>
              ))}
            </Select>
          </FormControl>

          {needs.includes('store') && (
            <Autocomplete
              size="small"
              sx={{ minWidth: 300 }}
              options={storeOptions}
              value={selectedStore}
              onChange={(_, v) => {
                setSelectedStore(v);
                setDraft({ ...draft, store_id: v ? v.id : null });
              }}
              onInputChange={(_, v) => setStoreQuery(v)}
              filterOptions={(x) => x}
              isOptionEqualToValue={(a, b) => a.id === b.id}
              renderInput={(params) => <TextField {...params} label="Store (type 2+ letters)" />}
            />
          )}
          {needs.includes('brand') && (
            <Autocomplete
              size="small"
              sx={{ minWidth: 240 }}
              options={brands}
              value={brands.find((b) => b.id === draft.brand_id) || null}
              onChange={(_, v) => setDraft({ ...draft, brand_id: v ? v.id : null })}
              isOptionEqualToValue={(a, b) => a.id === b.id}
              renderInput={(params) => <TextField {...params} label="Brand" />}
            />
          )}
          {needs.includes('brands') && (
            <Autocomplete
              multiple
              size="small"
              sx={{ minWidth: 300 }}
              options={brands}
              value={brands.filter((b) => (draft.value_list || []).includes(String(b.id)))}
              onChange={(_, v) => setDraft({ ...draft, value_list: v.map((b) => String(b.id)) })}
              isOptionEqualToValue={(a, b) => a.id === b.id}
              renderInput={(params) => <TextField {...params} label="Brands it may carry" />}
            />
          )}
          {needs.includes('locality') && (
            <TextField
              size="small"
              label={draft.rule_type === 'pin_brand' ? 'Locality (optional)' : 'Locality'}
              value={draft.locality || ''}
              onChange={(e) => setDraft({ ...draft, locality: e.target.value })}
            />
          )}
          {needs.includes('localities') && (
            <TextField
              size="small"
              sx={{ minWidth: 280 }}
              label="Localities (comma-separated)"
              value={(draft.value_list || []).join(', ')}
              onChange={(e) => setDraft({ ...draft, value_list: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })}
            />
          )}
          {needs.includes('number') && (
            <TextField
              size="small"
              type="number"
              label={draft.rule_type === 'max_stops' ? 'Max stops' : 'Max units'}
              value={draft.value_int ?? ''}
              onChange={(e) => setDraft({ ...draft, value_int: e.target.value ? Number(e.target.value) : null })}
              sx={{ width: 130 }}
            />
          )}
          {needs.includes('date') && (
            <TextField
              size="small"
              type="date"
              label="Only on (optional)"
              InputLabelProps={{ shrink: true }}
              value={draft.on_date || ''}
              onChange={(e) => setDraft({ ...draft, on_date: e.target.value || null })}
            />
          )}
          <TextField
            size="small"
            type="number"
            label="Priority"
            value={draft.priority ?? 100}
            onChange={(e) => setDraft({ ...draft, priority: Number(e.target.value || 100) })}
            sx={{ width: 100 }}
          />
          <TextField
            size="small"
            label="Note"
            value={draft.note || ''}
            onChange={(e) => setDraft({ ...draft, note: e.target.value })}
            sx={{ minWidth: 220 }}
          />
          <Button variant="contained" startIcon={saving ? <CircularProgress size={16} color="inherit" /> : <AddIcon />} onClick={save} disabled={saving}>
            Add rule
          </Button>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Close</Button>
      </DialogActions>
    </Dialog>
  );
};

export default PlanningRulesDialog;
