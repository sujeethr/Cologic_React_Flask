import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, IconButton, Paper, Stack, Switch, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import {
  Add as AddIcon, Edit as EditIcon, DeleteOutline as DeleteIcon, WarningAmber as WarnIcon,
  TrendingFlat as ChangeIcon,
} from '@mui/icons-material';
import apiService from '../../services/api';
import { BrandPriceRow, DropdownOption, RateContract, ServiceItem } from '../../types/contracts';
import { DatedChip, errMsg, fmtDate, isoToday, rupees } from './shared';

interface FormState {
  mode: 'new' | 'correct';
  id?: number;
  brand: DropdownOption | null;
  item: ServiceItem | null;
  item_label?: string;
  discount_perc: string;
  from_date: string;
  to_date: string;
  contract_reference: string;
}

const RateContractsTab: React.FC = () => {
  const [brands, setBrands] = useState<DropdownOption[]>([]);
  const [items, setItems] = useState<ServiceItem[]>([]);
  const [rows, setRows] = useState<RateContract[]>([]);
  const [brandFilter, setBrandFilter] = useState<DropdownOption | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [sheet, setSheet] = useState<BrandPriceRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const [b, it]: any[] = await Promise.all([
          apiService.get('/orders/dropdown/brands'),
          apiService.get('/contracts/service-items?pricing_type=rate'),
        ]);
        setBrands(b.data || []);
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
      if (showHistory) qs.append('history', '1');
      const r: any = await apiService.get(`/contracts/rate-contracts?${qs}`);
      setRows(r.data || []);
      if (brandFilter) {
        const s: any = await apiService.get(`/contracts/rate-contracts/prices?brand_id=${brandFilter.Key}`);
        setSheet(s.data || []);
      } else {
        setSheet([]);
      }
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [brandFilter, showHistory]);

  useEffect(() => { load(); }, [load]);

  const sheetCities = useMemo(() => Array.from(new Set(sheet.map(r => r.city_name))), [sheet]);
  const sheetItems = useMemo(() => {
    const m = new Map<string, { unit: string | null; discount: number; byCity: Record<string, BrandPriceRow> }>();
    sheet.forEach(r => {
      const e = m.get(r.service_name) || { unit: r.unit, discount: r.discount_perc, byCity: {} };
      e.byCity[r.city_name] = r;
      m.set(r.service_name, e);
    });
    return Array.from(m.entries());
  }, [sheet]);

  const openNew = (preset?: RateContract) => {
    setFormError(null);
    setForm({
      mode: 'new',
      brand: preset ? { Key: String(preset.brand_id), Value: preset.brand_name } : brandFilter,
      item: preset ? items.find(i => i.id === preset.service_item_id) || null : null,
      discount_perc: preset ? String(preset.discount_perc) : '',
      from_date: isoToday(preset ? 1 : 0), to_date: '',
      contract_reference: preset?.contract_reference || '',
    });
  };

  const openCorrect = (r: RateContract) => {
    setFormError(null);
    setForm({
      mode: 'correct', id: r.id,
      brand: { Key: String(r.brand_id), Value: r.brand_name },
      item: null, item_label: r.service_name,
      discount_perc: String(r.discount_perc), from_date: r.from_date, to_date: r.to_date || '',
      contract_reference: r.contract_reference || '',
    });
  };

  const save = async () => {
    if (!form) return;
    setSaving(true);
    setFormError(null);
    try {
      if (form.mode === 'correct') {
        await apiService.put(`/contracts/rate-contracts/${form.id}`, {
          discount_perc: Number(form.discount_perc), to_date: form.to_date || null,
          contract_reference: form.contract_reference,
        });
      } else {
        await apiService.post('/contracts/rate-contracts', {
          brand_id: Number(form.brand?.Key), service_item_id: form.item?.id,
          discount_perc: Number(form.discount_perc), from_date: form.from_date,
          to_date: form.to_date || null, contract_reference: form.contract_reference,
        });
      }
      setForm(null);
      load();
    } catch (e) {
      setFormError(errMsg(e));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (r: RateContract) => {
    if (!window.confirm(`Remove ${r.brand_name}'s ${r.discount_perc}% on ${r.service_name}?`)) return;
    try {
      await apiService.delete(`/contracts/rate-contracts/${r.id}`);
      load();
    } catch (e) {
      setError(errMsg(e));
    }
  };

  return (
    <Box>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }}>
        <Autocomplete size="small" sx={{ minWidth: 280 }} options={brands} value={brandFilter}
          getOptionLabel={o => o.Value} isOptionEqualToValue={(a, b) => a.Key === b.Key}
          onChange={(_, v) => setBrandFilter(v)}
          renderInput={p => <TextField {...p} label="Brand" placeholder="All brands" />} />
        <FormControlLabel control={<Switch checked={showHistory} onChange={e => setShowHistory(e.target.checked)} />}
          label="Show ended" />
        <Box flexGrow={1} />
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => openNew()}>New rate contract</Button>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        A rate contract fixes a brand's discount on an ad-hoc item. It applies in every city that offers the item,
        on that city's rate. It does not commit the brand to any quantity.
      </Typography>

      {error && <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>{error}</Alert>}

      {loading ? <Box p={4} textAlign="center"><CircularProgress /></Box> : (
        <TableContainer component={Paper} variant="outlined" sx={{ mb: 3 }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Brand</TableCell><TableCell>Item</TableCell><TableCell>Unit</TableCell>
                <TableCell align="right">Discount</TableCell><TableCell>Period</TableCell>
                <TableCell>Reference</TableCell><TableCell>Status</TableCell><TableCell />
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map(r => (
                <TableRow key={r.id} hover>
                  <TableCell>{r.brand_name}</TableCell>
                  <TableCell>
                    <Stack direction="row" spacing={0.5} alignItems="center">
                      <span>{r.service_name}</span>
                      {r.warning && <Tooltip title={r.warning}><WarnIcon fontSize="small" color="warning" /></Tooltip>}
                    </Stack>
                  </TableCell>
                  <TableCell sx={{ color: 'text.secondary' }}>{r.unit}</TableCell>
                  <TableCell align="right"><b>{r.discount_perc}%</b></TableCell>
                  <TableCell>{fmtDate(r.from_date)} – {r.to_date ? fmtDate(r.to_date) : 'open-ended'}</TableCell>
                  <TableCell>{r.contract_reference || ''}</TableCell>
                  <TableCell><DatedChip status={r.status} /></TableCell>
                  <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                    {r.status !== 'ended' && !r.warning && (
                      <Tooltip title="Change the discount from a date">
                        <IconButton size="small" onClick={() => openNew(r)}><ChangeIcon fontSize="small" /></IconButton>
                      </Tooltip>
                    )}
                    <Tooltip title="Correct (typo, end date, reference)">
                      <IconButton size="small" onClick={() => openCorrect(r)}><EditIcon fontSize="small" /></IconButton>
                    </Tooltip>
                    <Tooltip title="Remove">
                      <IconButton size="small" onClick={() => remove(r)}><DeleteIcon fontSize="small" /></IconButton>
                    </Tooltip>
                  </TableCell>
                </TableRow>
              ))}
              {rows.length === 0 && (
                <TableRow><TableCell colSpan={8} align="center">No rate contracts{brandFilter ? ` for ${brandFilter.Value}` : ''}</TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      {brandFilter && !loading && (
        <>
          <Typography variant="subtitle1" sx={{ mb: 1 }}>
            What {brandFilter.Value} pays today for ad-hoc items (city rate − discount)
          </Typography>
          <TableContainer component={Paper} variant="outlined">
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Item</TableCell><TableCell>Unit</TableCell><TableCell align="right">Discount</TableCell>
                  {sheetCities.map(c => <TableCell key={c} align="right">{c}</TableCell>)}
                </TableRow>
              </TableHead>
              <TableBody>
                {sheetItems.map(([name, e]) => (
                  <TableRow key={name} hover>
                    <TableCell>{name}</TableCell>
                    <TableCell sx={{ color: 'text.secondary' }}>{e.unit}</TableCell>
                    <TableCell align="right">{e.discount ? `${e.discount}%` : '—'}</TableCell>
                    {sheetCities.map(c => {
                      const r = e.byCity[c];
                      return (
                        <TableCell key={c} align="right">
                          {r ? (
                            <Tooltip title={r.discount_perc ? `City rate ${rupees(r.city_rate)}` : ''}>
                              <span style={{ fontWeight: r.discount_perc ? 700 : 400 }}>{rupees(r.brand_rate)}</span>
                            </Tooltip>
                          ) : <Typography variant="body2" color="text.disabled">—</Typography>}
                        </TableCell>
                      );
                    })}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        </>
      )}

      <Dialog open={!!form} onClose={() => setForm(null)} maxWidth="sm" fullWidth>
        <DialogTitle>{form?.mode === 'correct' ? 'Correct rate contract' : 'Rate contract'}</DialogTitle>
        {form && (
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              {formError && <Alert severity="error">{formError}</Alert>}
              <Autocomplete options={brands} value={form.brand} disabled={form.mode === 'correct'}
                getOptionLabel={o => o.Value} isOptionEqualToValue={(a, b) => a.Key === b.Key}
                onChange={(_, v) => setForm({ ...form, brand: v })}
                renderInput={p => <TextField {...p} label="Brand" />} />
              {form.mode === 'correct' ? (
                <TextField label="Item" value={form.item_label || ''} disabled />
              ) : (
              <Autocomplete options={items} value={form.item}
                getOptionLabel={o => `${o.name}${o.unit ? ` (${o.unit})` : ''}`}
                groupBy={o => o.category_name}
                isOptionEqualToValue={(a, b) => a.id === b.id}
                onChange={(_, v) => setForm({ ...form, item: v })}
                renderInput={p => <TextField {...p} label="Ad-hoc item" />} />
              )}
              <TextField label="Discount %" type="number" value={form.discount_perc}
                inputProps={{ min: 0, max: 100, step: 0.5 }}
                onChange={e => setForm({ ...form, discount_perc: e.target.value })} />
              <Stack direction="row" spacing={2}>
                <TextField label="From" type="date" value={form.from_date} disabled={form.mode === 'correct'}
                  onChange={e => setForm({ ...form, from_date: e.target.value })} InputLabelProps={{ shrink: true }} fullWidth />
                <TextField label="Until (optional)" type="date" value={form.to_date}
                  onChange={e => setForm({ ...form, to_date: e.target.value })} InputLabelProps={{ shrink: true }} fullWidth />
              </Stack>
              <TextField label="Reference (e.g. email or letter)" value={form.contract_reference}
                onChange={e => setForm({ ...form, contract_reference: e.target.value })} />
              {form.mode === 'new' && (
                <Typography variant="caption" color="text.secondary">
                  If the brand already has a discount on this item, it ends the day before "From".
                </Typography>
              )}
            </Stack>
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setForm(null)}>Cancel</Button>
          <Button variant="contained" onClick={save}
            disabled={saving || form?.discount_perc === '' || (form?.mode === 'new' && (!form?.brand || !form?.item))}>Save</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default RateContractsTab;
