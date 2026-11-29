import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Card, CardContent, CircularProgress, Dialog, DialogActions,
  DialogContent, DialogTitle, Divider, FormControl, FormControlLabel, IconButton, InputLabel, MenuItem,
  Select, Stack, Switch, Table, TableBody, TableCell, TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import {
  Add as AddIcon, Edit as EditIcon, DeleteOutline as DeleteIcon, Block as CancelIcon,
} from '@mui/icons-material';
import apiService from '../../services/api';
import {
  BrandContract, CityPrice, ContractLine, DropdownOption, ServiceItem, Vehicle,
} from '../../types/contracts';
import { ContractStateChip, errMsg, fmtDate, isoToday, rupees } from './shared';

interface FormState {
  contract_id?: number;
  brand: DropdownOption | null;
  city_id: number | '';
  contract_reference: string;
  from_date: string;
  to_date: string;
  status: 'draft' | 'active';
  notes: string;
  lines: ContractLine[];
}

const emptyLine = (): ContractLine => ({ service_item_id: '', monthly_qty: '', rate: '', vehicle_id: null });

const isVehicleHire = (item?: ServiceItem) => !!item?.unit?.startsWith('per vehicle');

const ContractsTab: React.FC = () => {
  const [brands, setBrands] = useState<DropdownOption[]>([]);
  const [cities, setCities] = useState<DropdownOption[]>([]);
  const [items, setItems] = useState<ServiceItem[]>([]);
  const [contracts, setContracts] = useState<BrandContract[]>([]);
  const [brandFilter, setBrandFilter] = useState<DropdownOption | null>(null);
  const [cityFilter, setCityFilter] = useState<number | ''>('');
  const [showHistory, setShowHistory] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [form, setForm] = useState<FormState | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [cityRates, setCityRates] = useState<CityPrice[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const [b, c, it]: any[] = await Promise.all([
          apiService.get('/orders/dropdown/brands'),
          apiService.get('/orders/dropdown/cities'),
          apiService.get('/contracts/service-items?pricing_type=contract'),
        ]);
        setBrands(b.data || []);
        setCities(c.data || []);
        setItems(it.data || []);
      } catch (e) {
        setError(errMsg(e));
      }
    })();
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (brandFilter) qs.append('brand_id', brandFilter.Key);
      if (cityFilter !== '') qs.append('city_id', String(cityFilter));
      if (showHistory) qs.append('history', '1');
      const r: any = await apiService.get(`/contracts/contracts?${qs}`);
      setContracts(r.data || []);
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [brandFilter, cityFilter, showHistory]);

  useEffect(() => { load(); }, [load]);

  // vehicles and list prices of the contract's city
  const formCity = form?.city_id;
  useEffect(() => {
    if (!formCity) { setVehicles([]); setCityRates([]); return; }
    (async () => {
      try {
        const [v, p]: any[] = await Promise.all([
          apiService.get(`/contracts/vehicles?city_id=${formCity}`),
          apiService.get(`/contracts/city-prices?city_id=${formCity}`),
        ]);
        setVehicles(v.data || []);
        setCityRates((p.data || []).filter((r: CityPrice) => r.status === 'current'));
      } catch (e) {
        setFormError(errMsg(e));
      }
    })();
  }, [formCity]);

  const itemById = useMemo(() => new Map(items.map(i => [i.id, i])), [items]);
  const listPrice = (itemId: number) => cityRates.find(r => r.service_item_id === itemId)?.rate;

  const openNew = () => {
    setFormError(null);
    setForm({
      brand: brandFilter, city_id: cityFilter, contract_reference: '', from_date: isoToday(), to_date: '',
      status: 'active', notes: '', lines: [emptyLine()],
    });
  };

  const openEdit = (c: BrandContract) => {
    setFormError(null);
    setForm({
      contract_id: c.contract_id, brand: { Key: String(c.brand_id), Value: c.brand_name }, city_id: c.city_id,
      contract_reference: c.contract_reference || '', from_date: c.from_date, to_date: c.to_date || '',
      status: c.status === 'draft' ? 'draft' : 'active', notes: c.notes || '',
      lines: c.lines.map(l => ({ ...l })),
    });
  };

  const setLine = (idx: number, patch: Partial<ContractLine>) => {
    if (!form) return;
    const lines = form.lines.map((l, i) => (i === idx ? { ...l, ...patch } : l));
    setForm({ ...form, lines });
  };

  const pickItem = (idx: number, itemId: number) => {
    const item = itemById.get(itemId);
    const lp = listPrice(itemId);
    setLine(idx, {
      service_item_id: itemId,
      rate: lp ?? '',
      monthly_qty: isVehicleHire(item) ? 1 : form?.lines[idx].monthly_qty ?? '',
      vehicle_id: isVehicleHire(item) ? form?.lines[idx].vehicle_id ?? null : null,
    });
  };

  const total = form?.lines.reduce((s, l) => s + (Number(l.monthly_qty) || 0) * (Number(l.rate) || 0), 0) || 0;

  const save = async () => {
    if (!form) return;
    setSaving(true);
    setFormError(null);
    const body = {
      brand_id: form.brand ? Number(form.brand.Key) : null, city_id: form.city_id,
      contract_reference: form.contract_reference, from_date: form.from_date, to_date: form.to_date || null,
      status: form.status, notes: form.notes,
      lines: form.lines.map(l => ({
        service_item_id: l.service_item_id, monthly_qty: l.monthly_qty, rate: l.rate,
        vehicle_id: l.vehicle_id, notes: l.notes,
      })),
    };
    try {
      if (form.contract_id) await apiService.put(`/contracts/contracts/${form.contract_id}`, body);
      else await apiService.post('/contracts/contracts', body);
      setForm(null);
      load();
    } catch (e) {
      setFormError(errMsg(e));
    } finally {
      setSaving(false);
    }
  };

  const cancelContract = async (c: BrandContract) => {
    if (c.status === 'draft') {
      if (!window.confirm(`Delete this draft contract for ${c.brand_name}?`)) return;
    } else if (!window.confirm(`Cancel ${c.brand_name}'s contract in ${c.city_name}? `
      + 'It stays in the history but no longer covers anything. To end it on a date, edit its end date instead.')) {
      return;
    }
    try {
      if (c.status === 'draft') await apiService.delete(`/contracts/contracts/${c.contract_id}`);
      else await apiService.post(`/contracts/contracts/${c.contract_id}/cancel`);
      load();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Box>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }}>
        <Autocomplete size="small" sx={{ minWidth: 260 }} options={brands} value={brandFilter}
          getOptionLabel={o => o.Value} isOptionEqualToValue={(a, b) => a.Key === b.Key}
          onChange={(_, v) => setBrandFilter(v)}
          renderInput={p => <TextField {...p} label="Brand" placeholder="All brands" />} />
        <FormControl size="small" sx={{ minWidth: 160 }}>
          <InputLabel>City</InputLabel>
          <Select label="City" value={cityFilter} onChange={e => setCityFilter(e.target.value as number | '')}>
            <MenuItem value="">All cities</MenuItem>
            {cities.map(c => <MenuItem key={c.Key} value={Number(c.Key)}>{c.Value}</MenuItem>)}
          </Select>
        </FormControl>
        <FormControlLabel control={<Switch checked={showHistory} onChange={e => setShowHistory(e.target.checked)} />}
          label="Show ended & cancelled" />
        <Box flexGrow={1} />
        <Button variant="contained" startIcon={<AddIcon />} onClick={openNew}>New contract</Button>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        A contract confirms that we bill the brand for pre-booked resources every month: vehicles (each with its
        dedicated vehicle), storage and manpower. Use beyond a line's quantity is billed as its ad-hoc item.
      </Typography>

      {error && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>{error}</Alert>}

      {loading ? <Box p={4} textAlign="center"><CircularProgress /></Box> : (
        <Stack spacing={2}>
          {contracts.length === 0 && (
            <Alert severity="info">No contracts{brandFilter ? ` for ${brandFilter.Value}` : ''} yet.</Alert>
          )}
          {contracts.map(c => (
            <Card key={c.contract_id} variant="outlined" sx={{ opacity: ['ended', 'cancelled'].includes(c.state) ? 0.7 : 1 }}>
              <CardContent sx={{ pb: '12px !important' }}>
                <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
                  <Typography variant="h6" sx={{ fontSize: 17 }}>{c.brand_name} · {c.city_name}</Typography>
                  <ContractStateChip state={c.state} />
                  <Typography variant="body2" color="text.secondary">
                    {fmtDate(c.from_date)} – {c.to_date ? fmtDate(c.to_date) : 'until cancelled'}
                    {c.contract_reference ? ` · Ref ${c.contract_reference}` : ''} · #{c.contract_id}
                  </Typography>
                  <Box flexGrow={1} />
                  <Typography variant="subtitle1"><b>{rupees(c.monthly_value)}</b> / month</Typography>
                  {c.status !== 'cancelled' && (
                    <>
                      <Tooltip title="Edit"><IconButton size="small" onClick={() => openEdit(c)}><EditIcon fontSize="small" /></IconButton></Tooltip>
                      <Tooltip title={c.status === 'draft' ? 'Delete draft' : 'Cancel contract'}>
                        <IconButton size="small" onClick={() => cancelContract(c)}>
                          {c.status === 'draft' ? <DeleteIcon fontSize="small" /> : <CancelIcon fontSize="small" />}
                        </IconButton>
                      </Tooltip>
                    </>
                  )}
                </Stack>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Item</TableCell><TableCell>Dedicated vehicle</TableCell>
                      <TableCell align="right">Qty / month</TableCell><TableCell align="right">Rate</TableCell>
                      <TableCell align="right">Per month</TableCell><TableCell>Over the allowance</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {c.lines.map(l => (
                      <TableRow key={l.line_id}>
                        <TableCell>{l.service_name} <Typography component="span" variant="caption" color="text.secondary">({l.unit})</Typography></TableCell>
                        <TableCell>{l.vehicle_name ? `${l.vehicle_name} (${l.vehicle_type})` : ''}</TableCell>
                        <TableCell align="right">{l.monthly_qty}</TableCell>
                        <TableCell align="right">{rupees(Number(l.rate))}</TableCell>
                        <TableCell align="right">{rupees(l.monthly_value)}</TableCell>
                        <TableCell sx={{ color: 'text.secondary' }}>
                          {l.vehicle_id ? 'other vehicle → per drop' : l.overflow_item_name ? `→ ${l.overflow_item_name}` : 'book ad-hoc'}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                {c.notes && <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{c.notes}</Typography>}
              </CardContent>
            </Card>
          ))}
        </Stack>
      )}

      <Dialog open={!!form} onClose={() => setForm(null)} maxWidth="lg" fullWidth>
        <DialogTitle>{form?.contract_id ? `Edit contract #${form.contract_id}` : 'New contract'}</DialogTitle>
        {form && (
          <DialogContent>
            {formError && <Alert severity="error" sx={{ mb: 2 }}>{formError}</Alert>}
            <Stack direction="row" spacing={2} sx={{ mt: 1, mb: 2 }} flexWrap="wrap" useFlexGap>
              <Autocomplete sx={{ minWidth: 260 }} options={brands} value={form.brand}
                getOptionLabel={o => o.Value} isOptionEqualToValue={(a, b) => a.Key === b.Key}
                onChange={(_, v) => setForm({ ...form, brand: v })}
                renderInput={p => <TextField {...p} label="Brand" />} />
              <FormControl sx={{ minWidth: 160 }}>
                <InputLabel>City</InputLabel>
                <Select label="City" value={form.city_id}
                  onChange={e => setForm({ ...form, city_id: e.target.value as number, lines: form.lines.map(l => ({ ...l, vehicle_id: null })) })}>
                  {cities.map(c => <MenuItem key={c.Key} value={Number(c.Key)}>{c.Value}</MenuItem>)}
                </Select>
              </FormControl>
              <TextField label="Start" type="date" value={form.from_date} InputLabelProps={{ shrink: true }}
                onChange={e => setForm({ ...form, from_date: e.target.value })} />
              <TextField label="End (optional)" type="date" value={form.to_date} InputLabelProps={{ shrink: true }}
                onChange={e => setForm({ ...form, to_date: e.target.value })} />
              <TextField label="Contract reference" value={form.contract_reference}
                onChange={e => setForm({ ...form, contract_reference: e.target.value })} />
              <FormControl sx={{ minWidth: 140 }}>
                <InputLabel>Status</InputLabel>
                <Select label="Status" value={form.status}
                  onChange={e => setForm({ ...form, status: e.target.value as 'draft' | 'active' })}>
                  <MenuItem value="draft">Draft</MenuItem>
                  <MenuItem value="active">Signed (active)</MenuItem>
                </Select>
              </FormControl>
            </Stack>

            <Divider sx={{ mb: 1 }} />
            <Typography variant="subtitle2" sx={{ mb: 1 }}>Lines</Typography>
            {!form.city_id && <Alert severity="info" sx={{ mb: 1 }}>Choose the city first (vehicles and list prices depend on it).</Alert>}
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell sx={{ width: '30%' }}>Item</TableCell>
                  <TableCell sx={{ width: '25%' }}>Dedicated vehicle</TableCell>
                  <TableCell align="right">Qty / month</TableCell>
                  <TableCell align="right">Agreed rate (₹)</TableCell>
                  <TableCell align="right">Per month</TableCell>
                  <TableCell />
                </TableRow>
              </TableHead>
              <TableBody>
                {form.lines.map((l, idx) => {
                  const item = l.service_item_id ? itemById.get(Number(l.service_item_id)) : undefined;
                  const lp = item ? listPrice(item.id) : undefined;
                  const hire = isVehicleHire(item);
                  return (
                    <TableRow key={idx}>
                      <TableCell>
                        <Select size="small" fullWidth displayEmpty value={l.service_item_id}
                          onChange={e => pickItem(idx, Number(e.target.value))}>
                          <MenuItem value="" disabled>Choose an item</MenuItem>
                          {items.map(i => <MenuItem key={i.id} value={i.id}>{i.name} ({i.unit})</MenuItem>)}
                        </Select>
                      </TableCell>
                      <TableCell>
                        {hire ? (
                          <Select size="small" fullWidth displayEmpty value={l.vehicle_id || ''}
                            onChange={e => setLine(idx, { vehicle_id: String(e.target.value) || null })}>
                            <MenuItem value="" disabled>Choose the vehicle</MenuItem>
                            {vehicles.map(v => {
                              const elsewhere = v.contract_id && v.contract_id !== form.contract_id;
                              return (
                                <MenuItem key={v.vehicle_id} value={v.vehicle_id} disabled={!!elsewhere}>
                                  {v.vehicle_name} · {v.vehicle_type}{elsewhere ? ` — on ${v.contract_brand}'s contract` : ''}
                                </MenuItem>
                              );
                            })}
                          </Select>
                        ) : <Typography variant="body2" color="text.disabled">—</Typography>}
                      </TableCell>
                      <TableCell align="right">
                        <TextField size="small" type="number" value={l.monthly_qty} disabled={hire}
                          sx={{ width: 100 }} onChange={e => setLine(idx, { monthly_qty: e.target.value === '' ? '' : Number(e.target.value) })} />
                      </TableCell>
                      <TableCell align="right">
                        <TextField size="small" type="number" value={l.rate} sx={{ width: 130 }}
                          helperText={lp !== undefined ? `list ${rupees(lp)}` : item ? 'no list price here' : ''}
                          onChange={e => setLine(idx, { rate: e.target.value === '' ? '' : Number(e.target.value) })} />
                      </TableCell>
                      <TableCell align="right">{rupees((Number(l.monthly_qty) || 0) * (Number(l.rate) || 0))}</TableCell>
                      <TableCell align="right">
                        <IconButton size="small" disabled={form.lines.length === 1}
                          onClick={() => setForm({ ...form, lines: form.lines.filter((_, i) => i !== idx) })}>
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </TableCell>
                    </TableRow>
                  );
                })}
                <TableRow>
                  <TableCell colSpan={4}>
                    <Button size="small" startIcon={<AddIcon />}
                      onClick={() => setForm({ ...form, lines: [...form.lines, emptyLine()] })}>Add line</Button>
                    <Typography variant="caption" color="text.secondary" sx={{ ml: 2 }}>
                      Vehicle hires: one line per vehicle.
                    </Typography>
                  </TableCell>
                  <TableCell align="right"><b>{rupees(total)}</b></TableCell>
                  <TableCell />
                </TableRow>
              </TableBody>
            </Table>
            <TextField label="Notes" value={form.notes} multiline minRows={2} fullWidth sx={{ mt: 2 }}
              onChange={e => setForm({ ...form, notes: e.target.value })} />
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setForm(null)}>Close</Button>
          <Button variant="contained" onClick={save} disabled={saving || !form?.brand || !form?.city_id}>Save contract</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default ContractsTab;
