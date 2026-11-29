import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert, Box, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, FormControl,
  IconButton, InputLabel, MenuItem, Paper, Select, Stack, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import { Edit as EditIcon, DeleteOutline as DeleteIcon, Check as CheckIcon, Close as CloseIcon } from '@mui/icons-material';
import apiService from '../../services/api';
import { CityPrice, DropdownOption, ServiceCategory, ServiceItem } from '../../types/contracts';
import { DatedChip, errMsg, fmtDate, isoToday, PricingChip, rupees } from './shared';

interface Cell { city: DropdownOption; item: ServiceItem; }

const CityRatesTab: React.FC = () => {
  const [cities, setCities] = useState<DropdownOption[]>([]);
  const [items, setItems] = useState<ServiceItem[]>([]);
  const [categories, setCategories] = useState<ServiceCategory[]>([]);
  const [prices, setPrices] = useState<CityPrice[]>([]);
  const [categoryFilter, setCategoryFilter] = useState<number | ''>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [cell, setCell] = useState<Cell | null>(null);
  const [history, setHistory] = useState<CityPrice[]>([]);
  const [newRate, setNewRate] = useState('');
  const [fromDate, setFromDate] = useState(isoToday());
  const [toDate, setToDate] = useState('');
  const [edit, setEdit] = useState<{ id: number; rate: string; to_date: string } | null>(null);
  const [dlgError, setDlgError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [c, it, cat, p]: any[] = await Promise.all([
        apiService.get('/orders/dropdown/cities'),
        apiService.get('/contracts/service-items'),
        apiService.get('/contracts/service-categories'),
        apiService.get('/contracts/city-prices'),
      ]);
      setCities(c.data || []);
      setItems((it.data || []).filter((i: ServiceItem) => i.pricing_type !== 'market'));
      setCategories(cat.data || []);
      setPrices(p.data || []);
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const byCell = useMemo(() => {
    const m = new Map<string, CityPrice[]>();
    prices.forEach(p => {
      const k = `${p.city_id}|${p.service_item_id}`;
      m.set(k, [...(m.get(k) || []), p]);
    });
    return m;
  }, [prices]);

  const shownItems = items.filter(i => categoryFilter === '' || i.category_id === categoryFilter);

  const loadHistory = async (c: Cell) => {
    const r: any = await apiService.get(
      `/contracts/city-prices?history=1&city_id=${c.city.Key}&service_item_id=${c.item.id}`);
    setHistory(r.data || []);
  };

  const openCell = async (city: DropdownOption, item: ServiceItem) => {
    const c = { city, item };
    setCell(c);
    setDlgError(null);
    setEdit(null);
    const current = (byCell.get(`${city.Key}|${item.id}`) || []).find(p => p.status === 'current');
    setNewRate(current ? String(current.rate) : '');
    setFromDate(current ? isoToday(1) : isoToday());
    setToDate('');
    setHistory([]);
    try { await loadHistory(c); } catch (e) { setDlgError(errMsg(e)); }
  };

  const afterChange = async () => {
    if (cell) await loadHistory(cell);
    const p: any = await apiService.get('/contracts/city-prices');
    setPrices(p.data || []);
  };

  const saveNew = async () => {
    if (!cell) return;
    setSaving(true);
    setDlgError(null);
    try {
      await apiService.post('/contracts/city-prices', {
        city_id: Number(cell.city.Key), service_item_id: cell.item.id, rate: Number(newRate),
        from_date: fromDate, to_date: toDate || null,
      });
      await afterChange();
      setToDate('');
    } catch (e) {
      setDlgError(errMsg(e));
    } finally {
      setSaving(false);
    }
  };

  const saveEdit = async () => {
    if (!edit) return;
    setDlgError(null);
    try {
      await apiService.put(`/contracts/city-prices/${edit.id}`, { rate: Number(edit.rate), to_date: edit.to_date || null });
      setEdit(null);
      await afterChange();
    } catch (e) {
      setDlgError(errMsg(e));
    }
  };

  const remove = async (p: CityPrice) => {
    if (!window.confirm(`Remove the ${rupees(p.rate)} rate starting ${fmtDate(p.from_date)}? `
      + 'If it replaced an earlier rate, that rate continues instead.')) return;
    setDlgError(null);
    try {
      await apiService.delete(`/contracts/city-prices/${p.id}`);
      await afterChange();
    } catch (e) {
      setDlgError(errMsg(e));
    }
  };

  const renderCell = (city: DropdownOption, item: ServiceItem) => {
    const list = byCell.get(`${city.Key}|${item.id}`) || [];
    const cur = list.find(p => p.status === 'current');
    const next = list.find(p => p.status === 'scheduled');
    return (
      <TableCell key={city.Key} align="right" onClick={() => openCell(city, item)}
        sx={{ cursor: 'pointer', '&:hover': { bgcolor: 'action.hover' }, whiteSpace: 'nowrap' }}>
        {cur ? <b>{rupees(cur.rate)}</b> : <Typography variant="body2" color="text.disabled">—</Typography>}
        {cur?.to_date && !next && (
          <Typography variant="caption" display="block" color="warning.main">until {fmtDate(cur.to_date)}</Typography>
        )}
        {next && (
          <Typography variant="caption" display="block" color="info.main">
            → {rupees(next.rate)} from {fmtDate(next.from_date)}
          </Typography>
        )}
      </TableCell>
    );
  };

  return (
    <Box>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }}>
        <FormControl size="small" sx={{ minWidth: 200 }}>
          <InputLabel>Category</InputLabel>
          <Select label="Category" value={categoryFilter}
            onChange={e => setCategoryFilter(e.target.value as number | '')}>
            <MenuItem value="">All categories</MenuItem>
            {categories.map(c => <MenuItem key={c.id} value={c.id}>{c.name}</MenuItem>)}
          </Select>
        </FormControl>
        <Typography variant="body2" color="text.secondary">
          A city offers an item when it has a rate. Click a cell to set, change or end a rate.
          Market-rate items are not listed (billed at actuals).
        </Typography>
      </Stack>

      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

      {loading ? <Box p={4} textAlign="center"><CircularProgress /></Box> : (
        <TableContainer component={Paper} variant="outlined">
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                <TableCell>Item</TableCell>
                <TableCell>Unit</TableCell>
                {cities.map(c => <TableCell key={c.Key} align="right">{c.Value}</TableCell>)}
              </TableRow>
            </TableHead>
            <TableBody>
              {shownItems.map((item, idx) => {
                const newCat = idx === 0 || shownItems[idx - 1].category_id !== item.category_id;
                return (
                  <React.Fragment key={item.id}>
                    {newCat && (
                      <TableRow>
                        <TableCell colSpan={2 + cities.length} sx={{ bgcolor: 'grey.100', fontWeight: 600 }}>
                          {item.category_name}
                        </TableCell>
                      </TableRow>
                    )}
                    <TableRow hover>
                      <TableCell>
                        <Stack direction="row" spacing={1} alignItems="center">
                          <span>{item.name}</span>
                          {item.pricing_type === 'contract' && <PricingChip type="contract" />}
                        </Stack>
                      </TableCell>
                      <TableCell sx={{ color: 'text.secondary' }}>{item.unit}</TableCell>
                      {cities.map(c => renderCell(c, item))}
                    </TableRow>
                  </React.Fragment>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      <Dialog open={!!cell} onClose={() => setCell(null)} maxWidth="md" fullWidth>
        <DialogTitle>{cell?.item.name} — {cell?.city.Value}</DialogTitle>
        {cell && (
          <DialogContent>
            {dlgError && <Alert severity="error" sx={{ mb: 2 }}>{dlgError}</Alert>}
            {cell.item.pricing_type === 'contract' && (
              <Alert severity="info" sx={{ mb: 2 }}>
                Contract item: this city rate is the list price. Brands are billed at the rate in their contract.
              </Alert>
            )}
            <Typography variant="subtitle2" sx={{ mb: 1 }}>Rate history ({cell.item.unit})</Typography>
            <Table size="small" sx={{ mb: 3 }}>
              <TableHead>
                <TableRow>
                  <TableCell>Rate</TableCell><TableCell>From</TableCell><TableCell>Until</TableCell>
                  <TableCell>Status</TableCell><TableCell />
                </TableRow>
              </TableHead>
              <TableBody>
                {history.map(p => edit?.id === p.id ? (
                  <TableRow key={p.id}>
                    <TableCell><TextField size="small" type="number" value={edit.rate} sx={{ width: 120 }}
                      onChange={e => setEdit({ ...edit, rate: e.target.value })} /></TableCell>
                    <TableCell>{fmtDate(p.from_date)}</TableCell>
                    <TableCell><TextField size="small" type="date" value={edit.to_date}
                      onChange={e => setEdit({ ...edit, to_date: e.target.value })} InputLabelProps={{ shrink: true }} /></TableCell>
                    <TableCell />
                    <TableCell align="right">
                      <IconButton size="small" onClick={saveEdit}><CheckIcon fontSize="small" /></IconButton>
                      <IconButton size="small" onClick={() => setEdit(null)}><CloseIcon fontSize="small" /></IconButton>
                    </TableCell>
                  </TableRow>
                ) : (
                  <TableRow key={p.id}>
                    <TableCell><b>{rupees(p.rate)}</b></TableCell>
                    <TableCell>{fmtDate(p.from_date)}</TableCell>
                    <TableCell>{p.to_date ? fmtDate(p.to_date) : 'open-ended'}</TableCell>
                    <TableCell><DatedChip status={p.status} /></TableCell>
                    <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                      <Tooltip title="Correct this entry (typo, or set an end date)">
                        <IconButton size="small" onClick={() => setEdit({ id: p.id, rate: String(p.rate), to_date: p.to_date || '' })}>
                          <EditIcon fontSize="small" /></IconButton>
                      </Tooltip>
                      <Tooltip title="Remove (entered by mistake)">
                        <IconButton size="small" onClick={() => remove(p)}><DeleteIcon fontSize="small" /></IconButton>
                      </Tooltip>
                    </TableCell>
                  </TableRow>
                ))}
                {history.length === 0 && (
                  <TableRow><TableCell colSpan={5}>Not offered in {cell.city.Value} yet.</TableCell></TableRow>
                )}
              </TableBody>
            </Table>

            <Typography variant="subtitle2" sx={{ mb: 1 }}>Set a new rate</Typography>
            <Stack direction="row" spacing={2}>
              <TextField label="Rate (₹)" type="number" value={newRate} onChange={e => setNewRate(e.target.value)} />
              <TextField label="From" type="date" value={fromDate} onChange={e => setFromDate(e.target.value)}
                InputLabelProps={{ shrink: true }} />
              <TextField label="Until (optional)" type="date" value={toDate} onChange={e => setToDate(e.target.value)}
                InputLabelProps={{ shrink: true }} />
            </Stack>
            <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>
              The rate that is current on the "From" date is closed the day before, so the history is kept.
            </Typography>
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setCell(null)}>Close</Button>
          <Button variant="contained" onClick={saveNew} disabled={saving || newRate === '' || !fromDate}>Save new rate</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default CityRatesTab;
