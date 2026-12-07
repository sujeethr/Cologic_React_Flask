import React, { useEffect, useState } from 'react';
import { Autocomplete, Box, TextField, Typography } from '@mui/material';
import { api, Row } from './kit';

/** The one vehicle picker (docs/vehicle_schema.md): type a name, a vehicle ID, a registration or its last digits.
 * Shows the truck the vehicle had on `on` (default today). value / onChange use the vehicle ID. */
export const vehicleLabel = (v: Row) => [v.vehicle_name || v.vehicleid, v.regn_no].filter(Boolean).join(' · ');

const VehiclePicker: React.FC<{
  value: string | null; onChange: (vehicleid: string | null, row: Row | null) => void; on?: string; label?: string;
  width?: number | string; size?: 'small' | 'medium';
}> = ({ value, onChange, on, label = 'Vehicle (name or registration)', width = 340, size = 'small' }) => {
  const [input, setInput] = useState('');
  const [options, setOptions] = useState<Row[]>([]);
  const [picked, setPicked] = useState<Row | null>(null);

  useEffect(() => {
    let live = true;
    const t = setTimeout(async () => {
      try {
        const qs = `q=${encodeURIComponent(input)}${on ? `&on=${on}` : ''}`;
        const r = await api<Row[]>('get', `/fleet/search?${qs}`);
        if (live) setOptions(r || []);
      } catch { if (live) setOptions([]); }
    }, 200);
    return () => { live = false; clearTimeout(t); };
  }, [input, on]);
  useEffect(() => { if (!value) setPicked(null); }, [value]);

  return (
    <Autocomplete size={size} sx={{ width }} options={options} filterOptions={(x) => x} value={picked}
      isOptionEqualToValue={(a, b) => a.vehicleid === b.vehicleid} getOptionLabel={(o) => vehicleLabel(o)}
      onInputChange={(_, v) => setInput(v)} onChange={(_, v) => { setPicked(v); onChange(v ? v.vehicleid : null, v); }}
      renderOption={(props, o) => (
        <Box component="li" {...props} key={o.vehicleid} sx={{ display: 'block !important' }}>
          <Typography variant="body2"><b>{o.vehicle_name}</b> · {o.regn_no || 'no truck'}</Typography>
          <Typography variant="caption" color="text.secondary">
            {[o.vehicleid, o.size_name, o.temperature, o.vendor_name, o.brand_name || o.use_type, o.city_name].filter(Boolean).join(' · ')}
          </Typography>
        </Box>
      )}
      renderInput={(p) => <TextField {...p} label={label} placeholder="e.g. Desi farm 14, MH48CB3164, 3164" />} />
  );
};

export default VehiclePicker;
