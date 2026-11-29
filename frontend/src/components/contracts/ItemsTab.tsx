import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Chip, CircularProgress, Dialog, DialogActions, DialogContent,
  DialogTitle, FormControl, FormControlLabel, FormHelperText, IconButton, InputLabel, MenuItem, Paper,
  Radio, RadioGroup, Select, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  TextField, Tooltip, Typography,
} from '@mui/material';
import { Add as AddIcon, Edit as EditIcon, DeleteOutline as DeleteIcon } from '@mui/icons-material';
import apiService from '../../services/api';
import { PricingType, ServiceCategory, ServiceItem } from '../../types/contracts';
import { errMsg, PRICING_HELP, PRICING_LABEL, PricingChip } from './shared';

interface FormState {
  id?: number;
  name: string;
  category_id: number | '';
  pricing_type: PricingType;
  unit: string;
  overflow_item_id: number | '';
  vehicle_types: string[];
}

const EMPTY: FormState = {
  name: '', category_id: '', pricing_type: 'rate', unit: '', overflow_item_id: '', vehicle_types: [],
};

const ItemsTab: React.FC = () => {
  const [items, setItems] = useState<ServiceItem[]>([]);
  const [categories, setCategories] = useState<ServiceCategory[]>([]);
  const [units, setUnits] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<number | ''>('');
  const [typeFilter, setTypeFilter] = useState<PricingType | ''>('');
  const [form, setForm] = useState<FormState | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [it, cat, lk]: any[] = await Promise.all([
        apiService.get('/contracts/service-items'),
        apiService.get('/contracts/service-categories'),
        apiService.get('/contracts/lookups'),
      ]);
      setItems(it.data || []);
      setCategories(cat.data || []);
      setUnits(lk.data?.units || []);
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const shown = useMemo(() => items.filter(i =>
    (categoryFilter === '' || i.category_id === categoryFilter) &&
    (typeFilter === '' || i.pricing_type === typeFilter)), [items, categoryFilter, typeFilter]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { contract: 0, rate: 0, market: 0 };
    items.forEach(i => { c[i.pricing_type] += 1; });
    return c;
  }, [items]);

  const adhocItems = items.filter(i => i.pricing_type === 'rate' && i.id !== form?.id);

  const openEdit = (i?: ServiceItem) => {
    setFormError(null);
    setForm(i ? {
      id: i.id, name: i.name, category_id: i.category_id, pricing_type: i.pricing_type,
      unit: i.unit || '', overflow_item_id: i.overflow_item_id ?? '', vehicle_types: i.vehicle_types || [],
    } : { ...EMPTY, category_id: categoryFilter });
  };

  const save = async () => {
    if (!form) return;
    setSaving(true);
    setFormError(null);
    const body = {
      ...form,
      overflow_item_id: form.pricing_type === 'contract' ? (form.overflow_item_id || null) : null,
    };
    try {
      if (form.id) await apiService.put(`/contracts/service-items/${form.id}`, body);
      else await apiService.post('/contracts/service-items', body);
      setForm(null);
      load();
    } catch (e) {
      setFormError(errMsg(e));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (i: ServiceItem) => {
    if (!window.confirm(`Remove "${i.name}" from the catalogue?`)) return;
    try {
      await apiService.delete(`/contracts/service-items/${i.id}`);
      load();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Box>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }} flexWrap="wrap" useFlexGap>
        <FormControl size="small" sx={{ minWidth: 200 }}>
          <InputLabel>Category</InputLabel>
          <Select label="Category" value={categoryFilter}
            onChange={e => setCategoryFilter(e.target.value as number | '')}>
            <MenuItem value="">All categories</MenuItem>
            {categories.map(c => <MenuItem key={c.id} value={c.id}>{c.name}</MenuItem>)}
          </Select>
        </FormControl>
        {(['contract', 'rate', 'market'] as PricingType[]).map(t => (
          <Chip key={t} clickable
            label={`${PRICING_LABEL[t]} (${counts[t]})`}
            color={typeFilter === t ? 'primary' : 'default'}
            variant={typeFilter === t ? 'filled' : 'outlined'}
            onClick={() => setTypeFilter(typeFilter === t ? '' : t)} />
        ))}
        <Box flexGrow={1} />
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => openEdit()}>New item</Button>
      </Stack>

      {error && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>{error}</Alert>}

      {loading ? <Box p={4} textAlign="center"><CircularProgress /></Box> : (
        <TableContainer component={Paper} variant="outlined">
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Item</TableCell>
                <TableCell>Category</TableCell>
                <TableCell>Pricing type</TableCell>
                <TableCell>Unit</TableCell>
                <TableCell>Offered in (current city rate)</TableCell>
                <TableCell>Over the allowance / vehicle</TableCell>
                <TableCell align="right" />
              </TableRow>
            </TableHead>
            <TableBody>
              {shown.map(i => (
                <TableRow key={i.id} hover>
                  <TableCell><b>{i.name}</b></TableCell>
                  <TableCell>{i.category_name}</TableCell>
                  <TableCell><PricingChip type={i.pricing_type} /></TableCell>
                  <TableCell>{i.unit || <Typography variant="body2" color="warning.main">not set</Typography>}</TableCell>
                  <TableCell>
                    {i.pricing_type === 'market'
                      ? <Typography variant="body2" color="text.secondary">at actuals</Typography>
                      : i.cities_offered || <Typography variant="body2" color="text.secondary">no city yet</Typography>}
                  </TableCell>
                  <TableCell>
                    {i.overflow_item_name && <span>→ {i.overflow_item_name}</span>}
                    {i.vehicle_types.length > 0 && <span>Vehicles: {i.vehicle_types.join(', ')}</span>}
                  </TableCell>
                  <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                    <Tooltip title="Edit"><IconButton size="small" onClick={() => openEdit(i)}><EditIcon fontSize="small" /></IconButton></Tooltip>
                    <Tooltip title="Remove"><IconButton size="small" onClick={() => remove(i)}><DeleteIcon fontSize="small" /></IconButton></Tooltip>
                  </TableCell>
                </TableRow>
              ))}
              {shown.length === 0 && (
                <TableRow><TableCell colSpan={7} align="center">No items</TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      <Dialog open={!!form} onClose={() => setForm(null)} maxWidth="sm" fullWidth>
        <DialogTitle>{form?.id ? 'Edit item' : 'New item'}</DialogTitle>
        {form && (
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              {formError && <Alert severity="error">{formError}</Alert>}
              <TextField label="Item name" value={form.name} autoFocus
                onChange={e => setForm({ ...form, name: e.target.value })} />
              <FormControl>
                <InputLabel>Category</InputLabel>
                <Select label="Category" value={form.category_id}
                  onChange={e => setForm({ ...form, category_id: e.target.value as number })}>
                  {categories.map(c => <MenuItem key={c.id} value={c.id}>{c.name}</MenuItem>)}
                </Select>
              </FormControl>
              <FormControl>
                <Typography variant="subtitle2">Pricing type</Typography>
                <RadioGroup value={form.pricing_type}
                  onChange={e => setForm({ ...form, pricing_type: e.target.value as PricingType })}>
                  {(['contract', 'rate', 'market'] as PricingType[]).map(t => (
                    <FormControlLabel key={t} value={t} control={<Radio size="small" />}
                      label={<Box><b>{PRICING_LABEL[t]}</b>
                        <Typography variant="caption" display="block" color="text.secondary">{PRICING_HELP[t]}</Typography></Box>} />
                  ))}
                </RadioGroup>
              </FormControl>
              <Autocomplete freeSolo options={units} value={form.unit}
                onInputChange={(_, v) => setForm({ ...form, unit: v })}
                renderInput={p => <TextField {...p} label="Unit" helperText="How it is counted, e.g. per drop, per pallet per month" />} />
              {form.pricing_type === 'contract' && (
                <FormControl>
                  <InputLabel>Over the allowance, bill as</InputLabel>
                  <Select label="Over the allowance, bill as" value={form.overflow_item_id}
                    onChange={e => setForm({ ...form, overflow_item_id: e.target.value as number | '' })}>
                    <MenuItem value="">(nothing — book an ad-hoc item instead)</MenuItem>
                    {adhocItems.map(i => <MenuItem key={i.id} value={i.id}>{i.name}</MenuItem>)}
                  </Select>
                  <FormHelperText>Usage beyond the contract quantity is billed as this ad-hoc item at the brand's rate.</FormHelperText>
                </FormControl>
              )}
              <Autocomplete multiple freeSolo options={['2W', '3W', '4W', 'Reefer Truck']}
                value={form.vehicle_types}
                onChange={(_, v) => setForm({ ...form, vehicle_types: v as string[] })}
                renderInput={p => <TextField {...p} label="Applies to vehicle types (per-drop items)"
                  helperText="A drop done by a vehicle of this type is billed as this item" />} />
            </Stack>
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setForm(null)}>Cancel</Button>
          <Button variant="contained" onClick={save} disabled={saving || !form?.name || !form?.category_id}>Save</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default ItemsTab;
