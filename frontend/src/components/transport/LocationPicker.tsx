import React, { useEffect, useState } from 'react';
import {
  Autocomplete, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField, Typography, Alert,
} from '@mui/material';
import { errMsg, Row, tapi, TOptions } from './tkit';

/** Location picker: any pickup / drop place (Cologic warehouse, customer warehouse, store, other address).
 * The customer's own places and recently used ones come first; "+ New place" adds a customer warehouse or an address. */
export const locLabel = (l: Row) => `${l.name}${l.city_name ? ' · ' + l.city_name : ''}`;

const LocationPicker: React.FC<{
  value: number | null; onChange: (id: number | null, row: Row | null) => void; brandId?: number | null; label: string;
  options: TOptions; width?: number | string; initial?: Row | null;
}> = ({ value, onChange, brandId, label, options, width = 300, initial }) => {
  const [input, setInput] = useState('');
  const [found, setFound] = useState<Row[]>([]);
  const [picked, setPicked] = useState<Row | null>(initial || null);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    let live = true;
    const t = setTimeout(async () => {
      try {
        const r = await tapi<Row[]>('get', `/locations?q=${encodeURIComponent(input)}${brandId ? `&brand_id=${brandId}` : ''}`);
        if (live) setFound(r || []);
      } catch { if (live) setFound([]); }
    }, 200);
    return () => { live = false; clearTimeout(t); };
  }, [input, brandId]);
  useEffect(() => {
    if (!value) { setPicked(null); return; }
    if (picked?.location_id === value) return;
    tapi<Row[]>('get', `/locations?ids=${value}`).then((r) => setPicked(r?.[0] || null)).catch(() => undefined);
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps

  const pick = (r: Row | null) => { setPicked(r); onChange(r ? r.location_id : null, r); };
  return (
    <Stack direction="row" spacing={0.5} alignItems="center">
      <Autocomplete size="small" sx={{ width }} options={found} filterOptions={(x) => x} value={picked}
        isOptionEqualToValue={(a, b) => a.location_id === b.location_id} getOptionLabel={locLabel}
        onInputChange={(_, v, reason) => reason === 'input' && setInput(v)} onChange={(_, v) => pick(v)}
        renderOption={(props, o) => (
          <Box component="li" {...props} key={o.location_id} sx={{ display: 'block !important' }}>
            <Typography variant="body2"><b>{o.name}</b>{o.city_name ? ` · ${o.city_name}` : ''}</Typography>
            <Typography variant="caption" color="text.secondary">
              {[o.location_type, o.locality, o.address && String(o.address).slice(0, 60)].filter(Boolean).join(' · ')}
            </Typography>
          </Box>
        )}
        renderInput={(p) => <TextField {...p} label={label} />} />
      <Button size="small" onClick={() => setAdding(true)} sx={{ minWidth: 0, whiteSpace: 'nowrap' }}>+ New</Button>
      {adding && <NewLocationDialog options={options} brandId={brandId} onClose={() => setAdding(false)} onSaved={(r) => { setAdding(false); pick(r); }} />}
    </Stack>
  );
};

const NewLocationDialog: React.FC<{ options: TOptions; brandId?: number | null; onClose: () => void; onSaved: (r: Row) => void }> =
  ({ options, brandId, onClose, onSaved }) => {
    const [v, setV] = useState<Row>({ location_type_id: brandId ? 2 : 4, brand_id: brandId || '' });
    const [err, setErr] = useState('');
    const set = (p: Row) => setV((x) => ({ ...x, ...p }));
    const save = async () => {
      try { onSaved(await tapi('post', '/locations', v)); } catch (e) { setErr(errMsg(e)); }
    };
    return (
      <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
        <DialogTitle>New pickup / drop place</DialogTitle>
        <DialogContent>
          <Stack spacing={1.5} sx={{ mt: 1 }}>
            <TextField select size="small" label="Type" value={v.location_type_id} onChange={(e) => set({ location_type_id: Number(e.target.value) })}>
              <MenuItem value={2}>Customer warehouse / factory</MenuItem>
              <MenuItem value={4}>Other address</MenuItem>
            </TextField>
            <TextField size="small" label="Name" value={v.name || ''} onChange={(e) => set({ name: e.target.value })} autoFocus />
            <Stack direction="row" spacing={1}>
              <TextField select size="small" label="City" value={v.city_id || ''} onChange={(e) => set({ city_id: e.target.value })} sx={{ flex: 1 }}>
                {options.cities.map((c) => <MenuItem key={c.city_id} value={c.city_id}>{c.city_name}</MenuItem>)}
              </TextField>
              <TextField size="small" label="Pincode" value={v.pincode || ''} onChange={(e) => set({ pincode: e.target.value })} sx={{ width: 120 }} />
            </Stack>
            <TextField size="small" label="Address" value={v.address || ''} onChange={(e) => set({ address: e.target.value })} multiline minRows={2} />
            <TextField select size="small" label="Customer (whose place it is)" value={v.brand_id || ''} onChange={(e) => set({ brand_id: e.target.value })}>
              <MenuItem value="">—</MenuItem>
              {options.customers.map((c) => <MenuItem key={c.brand_id} value={c.brand_id}>{c.brand_name}</MenuItem>)}
            </TextField>
            <Stack direction="row" spacing={1}>
              <TextField size="small" label="Contact name" value={v.contact_name || ''} onChange={(e) => set({ contact_name: e.target.value })} sx={{ flex: 1 }} />
              <TextField size="small" label="Contact phone" value={v.contact_phone || ''} onChange={(e) => set({ contact_phone: e.target.value })} sx={{ flex: 1 }} />
            </Stack>
            <Typography variant="caption" color="text.secondary">
              Stores come from live and Cologic warehouses from Admin › Cities &amp; Warehouses, so only these two kinds are added here.
            </Typography>
            {err && <Alert severity="error">{err}</Alert>}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="contained" onClick={save} disabled={!v.name || !v.city_id}>Add place</Button>
        </DialogActions>
      </Dialog>
    );
  };

export default LocationPicker;
