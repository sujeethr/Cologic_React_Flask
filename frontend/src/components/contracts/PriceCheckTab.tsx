import React, { useEffect, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Card, CardContent, Chip, FormControl, InputLabel, MenuItem, Select,
  Stack, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material';
import apiService from '../../services/api';
import { DropdownOption, ServiceItem, Vehicle } from '../../types/contracts';
import { errMsg, fmtDate, isoToday, rupees } from './shared';

interface Quote {
  service_name: string | null;
  unit: string | null;
  basis: string;
  basis_label: string;
  qty: number;
  rate: number | null;
  amount: number | null;
  city_rate: number | null;
  discount_perc: number | null;
  contract_id: number | null;
  contract_reference?: string | null;
  monthly_allowance?: number;
  requested_item?: string;
  vehicle_name?: string | null;
  vehicle_type?: string | null;
  estimate?: boolean;
  warning: string | null;
  note?: string;
}

const BASIS_COLOR: Record<string, any> = {
  included: 'success', contract: 'primary', rate_contract: 'success', city_rate: 'default',
  market: 'default', not_offered: 'warning', no_contract: 'warning', no_item: 'warning',
};

/** Try the price calculator: what a brand pays for a drop or an item, and why. */
const PriceCheckTab: React.FC = () => {
  const [brands, setBrands] = useState<DropdownOption[]>([]);
  const [cities, setCities] = useState<DropdownOption[]>([]);
  const [items, setItems] = useState<ServiceItem[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [mode, setMode] = useState<'drop' | 'item'>('drop');
  const [brand, setBrand] = useState<DropdownOption | null>(null);
  const [cityId, setCityId] = useState<number | ''>('');
  const [on, setOn] = useState(isoToday());
  const [vehicleId, setVehicleId] = useState('');
  const [item, setItem] = useState<ServiceItem | null>(null);
  const [qty, setQty] = useState('1');
  const [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [b, c, it]: any[] = await Promise.all([
          apiService.get('/orders/dropdown/brands'),
          apiService.get('/orders/dropdown/cities'),
          apiService.get('/contracts/service-items'),
        ]);
        setBrands(b.data || []);
        setCities(c.data || []);
        setItems(it.data || []);
      } catch (e) {
        setError(errMsg(e));
      }
    })();
  }, []);

  useEffect(() => {
    setVehicleId('');
    if (!cityId) { setVehicles([]); return; }
    apiService.get(`/contracts/vehicles?city_id=${cityId}`)
      .then((r: any) => setVehicles(r.data || []))
      .catch(e => setError(errMsg(e)));
  }, [cityId]);

  const check = async () => {
    if (!brand || !cityId) return;
    setError(null);
    setQuote(null);
    try {
      const qs = new URLSearchParams({ brand_id: brand.Key, city_id: String(cityId), date: on });
      let r: any;
      if (mode === 'drop') {
        if (vehicleId) qs.append('vehicle_id', vehicleId);
        r = await apiService.get(`/contracts/quote/drop?${qs}`);
      } else {
        if (!item) return;
        qs.append('service_item_id', String(item.id));
        qs.append('qty', qty || '1');
        r = await apiService.get(`/contracts/quote/item?${qs}`);
      }
      setQuote(r.data);
    } catch (e) {
      setError(errMsg(e));
    }
  };

  const explain = (q: Quote): string => {
    switch (q.basis) {
      case 'included':
        return `The drop is on ${q.vehicle_name}, the brand's dedicated vehicle under contract #${q.contract_id}`
          + `${q.contract_reference ? ` (${q.contract_reference})` : ''}. Nothing extra is billed.`;
      case 'contract':
        return `Billed at the agreed rate of contract #${q.contract_id}`
          + `${q.monthly_allowance ? ` (${q.monthly_allowance} per month booked)` : ''}.`;
      case 'rate_contract':
        return `City rate ${rupees(q.city_rate)} less the brand's ${q.discount_perc}% rate-contract discount.`;
      case 'city_rate':
        return `Standard city rate ${rupees(q.city_rate)}; the brand has no discount on this item.`;
      case 'market':
        return 'Billed at actual cost; no rate is fixed.';
      default:
        return q.warning || '';
    }
  };

  return (
    <Box maxWidth={900}>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Check what a brand is charged, using the same rules the order and trip screens will use:
        contract first, then the city rate less the brand's rate-contract discount.
      </Typography>
      <Stack direction="row" spacing={2} sx={{ mb: 2 }} flexWrap="wrap" useFlexGap alignItems="center">
        <ToggleButtonGroup size="small" exclusive value={mode} onChange={(_, v) => v && setMode(v)}>
          <ToggleButton value="drop">A delivery (drop)</ToggleButton>
          <ToggleButton value="item">Any item</ToggleButton>
        </ToggleButtonGroup>
        <Autocomplete size="small" sx={{ minWidth: 260 }} options={brands} value={brand}
          getOptionLabel={o => o.Value} isOptionEqualToValue={(a, b) => a.Key === b.Key}
          onChange={(_, v) => setBrand(v)} renderInput={p => <TextField {...p} label="Brand" />} />
        <FormControl size="small" sx={{ minWidth: 150 }}>
          <InputLabel>City</InputLabel>
          <Select label="City" value={cityId} onChange={e => setCityId(e.target.value as number)}>
            {cities.map(c => <MenuItem key={c.Key} value={Number(c.Key)}>{c.Value}</MenuItem>)}
          </Select>
        </FormControl>
        <TextField size="small" label="Date" type="date" value={on} onChange={e => setOn(e.target.value)}
          InputLabelProps={{ shrink: true }} />
      </Stack>
      <Stack direction="row" spacing={2} sx={{ mb: 2 }} alignItems="center">
        {mode === 'drop' ? (
          <FormControl size="small" sx={{ minWidth: 320 }}>
            <InputLabel shrink>Vehicle</InputLabel>
            <Select label="Vehicle" displayEmpty notched value={vehicleId} onChange={e => setVehicleId(String(e.target.value))}>
              <MenuItem value="">Not assigned yet (estimate)</MenuItem>
              {vehicles.map(v => (
                <MenuItem key={v.vehicle_id} value={v.vehicle_id}>
                  {v.vehicle_name} · {v.vehicle_type}{v.contract_brand ? ` — dedicated to ${v.contract_brand}` : ''}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
        ) : (
          <>
            <Autocomplete size="small" sx={{ minWidth: 320 }} options={items} value={item}
              getOptionLabel={o => `${o.name}${o.unit ? ` (${o.unit})` : ''}`} groupBy={o => o.category_name}
              isOptionEqualToValue={(a, b) => a.id === b.id} onChange={(_, v) => setItem(v)}
              renderInput={p => <TextField {...p} label="Item" />} />
            <TextField size="small" label="Quantity" type="number" value={qty} sx={{ width: 110 }}
              onChange={e => setQty(e.target.value)} />
          </>
        )}
        <Button variant="contained" onClick={check} disabled={!brand || !cityId || (mode === 'item' && !item)}>
          Check price
        </Button>
      </Stack>

      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

      {quote && (
        <Card variant="outlined">
          <CardContent>
            <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
              <Typography variant="h6" sx={{ fontSize: 18 }}>{quote.service_name || 'No item'}</Typography>
              <Chip size="small" label={quote.basis_label} color={BASIS_COLOR[quote.basis] || 'default'} />
              {quote.estimate && mode === 'drop' && <Chip size="small" variant="outlined" label="Estimate" />}
              <Box flexGrow={1} />
              <Typography variant="h5">
                {quote.amount === null ? '—' : quote.basis === 'included' ? '₹0 extra' : rupees(quote.amount)}
              </Typography>
            </Stack>
            {quote.rate !== null && quote.basis !== 'included' && (
              <Typography variant="body2" sx={{ mb: 1 }}>
                {quote.qty} × {rupees(quote.rate)} {quote.unit ? `(${quote.unit})` : ''}
              </Typography>
            )}
            <Typography variant="body2" color="text.secondary">{explain(quote)}</Typography>
            {quote.vehicle_name && quote.basis !== 'included' && (
              <Typography variant="body2" color="text.secondary">Vehicle: {quote.vehicle_name} ({quote.vehicle_type})</Typography>
            )}
            {quote.note && <Alert severity="info" sx={{ mt: 1.5 }}>{quote.note}</Alert>}
            {quote.warning && quote.basis !== 'not_offered' && quote.basis !== 'no_contract' && quote.basis !== 'no_item' && (
              <Alert severity="warning" sx={{ mt: 1.5 }}>{quote.warning}</Alert>
            )}
            {['not_offered', 'no_contract', 'no_item'].includes(quote.basis) && (
              <Alert severity="warning" sx={{ mt: 1.5 }}>
                {quote.warning} The booking is still allowed; set up the rate or contract in Contract Management.
              </Alert>
            )}
            <Typography variant="caption" color="text.disabled" display="block" sx={{ mt: 1 }}>
              Priced for {fmtDate(on)}.
            </Typography>
          </CardContent>
        </Card>
      )}
    </Box>
  );
};

export default PriceCheckTab;
