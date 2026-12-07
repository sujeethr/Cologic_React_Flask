import React, { useEffect, useState } from 'react';
import {
  Alert, Box, Button, Checkbox, FormControlLabel, MenuItem, Stack, Switch, Table, TableBody, TableCell, TableHead, TableRow,
  TextField, Typography,
} from '@mui/material';
import { errMsg, PageTitle, Row, Section, tapi, useNotice, useT, useTOptions } from './tkit';

const STAGES = ['Confirmed', 'Started', 'Ended', 'Billed', 'Rate', 'Lost'];

/** Transport › Settings: approval limits, who approves, alerts, e-way bill provider, CoLo roles per login, drivers. */
const TransportSettingsPage: React.FC = () => {
  const st = useT<Row>('/settings', { settings: {}, roles: [], logins: [], eway_providers: [] });
  const [s, setS] = useState<Row>({});
  const [notice, notify] = useNotice();
  useEffect(() => { setS(st.data.settings || {}); }, [st.data]);
  const on = (k: string) => String(s[k]).toLowerCase() === 'true';
  const list = (k: string) => String(s[k] || '').split(',').map((x) => x.trim()).filter(Boolean);
  const toggleIn = (k: string, v: string) => setS({ ...s, [k]: (list(k).includes(v) ? list(k).filter((x) => x !== v) : [...list(k), v]).join(',') });
  const save = async () => {
    try { await tapi('post', '/settings', s); notify('Settings saved', true); st.reload(); } catch (e) { notify(errMsg(e)); }
  };
  const grant = async (login_id: number, role_code: string, grant: boolean) => {
    try { await tapi('post', '/settings/roles', { login_id, role_code, grant }); st.reload(); } catch (e) { notify(errMsg(e)); }
  };
  return (
    <Box>
      <PageTitle title="Transport Settings" />
      {st.error && <Alert severity="error" sx={{ mb: 1 }}>{st.error}</Alert>}
      <Section title="Rate approval" hint="A vendor rate more than the limit above the quote needs an approver. Low rates can need approval too.">
        <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap" useFlexGap>
          <TextField size="small" label="Limit above the quote %" value={s.TRANSPORT_RATE_APPROVAL_LIMIT_PCT ?? ''} onChange={(e) => setS({ ...s, TRANSPORT_RATE_APPROVAL_LIMIT_PCT: e.target.value })} sx={{ width: 200 }} />
          <FormControlLabel control={<Switch checked={on('TRANSPORT_APPROVE_LOW_RATES')} onChange={(e) => setS({ ...s, TRANSPORT_APPROVE_LOW_RATES: e.target.checked })} />} label="Low rates need approval too" />
          <TextField size="small" label="… when below the quote by %" value={s.TRANSPORT_LOW_RATE_LIMIT_PCT ?? ''} disabled={!on('TRANSPORT_APPROVE_LOW_RATES')} onChange={(e) => setS({ ...s, TRANSPORT_LOW_RATE_LIMIT_PCT: e.target.value })} sx={{ width: 220 }} />
          <FormControlLabel control={<Switch checked={on('TRANSPORT_HAIL_NEEDS_APPROVAL')} onChange={(e) => setS({ ...s, TRANSPORT_HAIL_NEEDS_APPROVAL: e.target.checked })} />} label="Trucks hailed without a confirmed quote need approval" />
        </Stack>
        <Typography variant="body2" sx={{ mt: 1.5 }}>Roles that may approve (no role chosen = nobody can):</Typography>
        <Stack direction="row" spacing={1}>
          {st.data.roles.map((r: Row) => (
            <FormControlLabel key={r.role_code} control={<Checkbox size="small" checked={list('TRANSPORT_RATE_APPROVER_ROLES').includes(r.role_code)} onChange={() => toggleIn('TRANSPORT_RATE_APPROVER_ROLES', r.role_code)} />} label={r.name} />
          ))}
        </Stack>
      </Section>
      <Section title="Alerts and screen access">
        <Typography variant="body2">Alert stages that would also be emailed (email is not set up yet; alerts always show on the Sales Dashboard):</Typography>
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
          {STAGES.map((x) => <FormControlLabel key={x} control={<Checkbox size="small" checked={list('TRANSPORT_ALERT_STAGES').includes(x)} onChange={() => toggleIn('TRANSPORT_ALERT_STAGES', x)} />} label={x} />)}
          <FormControlLabel control={<Switch checked={on('TRANSPORT_ALERT_EMAIL_ENABLED')} onChange={(e) => setS({ ...s, TRANSPORT_ALERT_EMAIL_ENABLED: e.target.checked })} />} label="Email alerts" />
        </Stack>
        <FormControlLabel sx={{ mt: 1 }} control={<Switch checked={on('TRANSPORT_ENFORCE_SCREEN_ROLES')} onChange={(e) => setS({ ...s, TRANSPORT_ENFORCE_SCREEN_ROLES: e.target.checked })} />}
          label="Limit screens by role (Quotes and Dashboard: Sales · Trip Board: Operations · Approvals: Approver or Operations · Billing: Finance · Settings: Admin)" />
      </Section>
      <Section title="E-way bill" hint="Generating and verifying e-way bills needs a GST Suvidha Provider account with API access (credentials go in the server's .env, never here). Until then, record the number from the portal on each trip.">
        <Stack direction="row" spacing={2}>
          <TextField select size="small" label="Provider" value={s.EWAY_PROVIDER || ''} onChange={(e) => setS({ ...s, EWAY_PROVIDER: e.target.value })} sx={{ width: 220 }}>
            <MenuItem value="">Not set up</MenuItem>
            {st.data.eway_providers.map((p: string) => <MenuItem key={p} value={p}>{p}</MenuItem>)}
          </TextField>
          <TextField size="small" label="Our GSTIN" value={s.EWAY_GSTIN || ''} onChange={(e) => setS({ ...s, EWAY_GSTIN: e.target.value.toUpperCase() })} sx={{ width: 220 }} />
        </Stack>
      </Section>
      <Stack direction="row" sx={{ mb: 2 }}><Button variant="contained" onClick={save}>Save settings</Button></Stack>
      <Section title="CoLo roles" hint="Who does what in Transport. Ticking saves at once.">
        <Table size="small">
          <TableHead><TableRow><TableCell>Login</TableCell>{st.data.roles.map((r: Row) => <TableCell key={r.role_code}>{r.name}</TableCell>)}</TableRow></TableHead>
          <TableBody>
            {st.data.logins.map((l: Row) => (
              <TableRow key={l.login_id}>
                <TableCell>{l.email}</TableCell>
                {st.data.roles.map((r: Row) => (
                  <TableCell key={r.role_code}><Checkbox size="small" checked={(l.roles || []).includes(r.role_code)} onChange={(e) => grant(l.login_id, r.role_code, e.target.checked)} /></TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
      <Drivers notify={notify} />
      {notice}
    </Box>
  );
};

const Drivers: React.FC<{ notify: (m: string, ok?: boolean) => void }> = ({ notify }) => {
  const d = useT<Row[]>('/drivers', []);
  const opts = useTOptions();
  const [v, setV] = useState<Row>({});
  const add = async () => {
    try { await tapi('post', '/drivers', v); setV({}); d.reload(); notify('Driver added', true); } catch (e) { notify(errMsg(e)); }
  };
  const upd = async (id: number, p: Row) => {
    try { await tapi('put', `/drivers/${id}`, p); d.reload(); } catch (e) { notify(errMsg(e)); }
  };
  return (
    <Section title="Drivers" hint="Drivers of our own and vendors' trucks. Only the last 4 digits of the Aadhaar are kept. Phone OTP check comes later (needs an SMS provider).">
      <Table size="small">
        <TableHead><TableRow><TableCell>Name</TableCell><TableCell>Mobile</TableCell><TableCell>Vendor</TableCell><TableCell>Licence</TableCell>
          <TableCell>Valid until</TableCell><TableCell>Aadhaar</TableCell><TableCell align="right">Trips</TableCell><TableCell>Active</TableCell></TableRow></TableHead>
        <TableBody>
          {d.data.map((r) => (
            <TableRow key={r.driver_id}>
              <TableCell>{r.name}</TableCell><TableCell>{r.phone}</TableCell><TableCell>{r.vendor_name || 'Our employee'}</TableCell>
              <TableCell>{r.licence_no || '—'}</TableCell><TableCell>{r.licence_valid_until || '—'}</TableCell>
              <TableCell>{r.aadhaar_last4 ? `xxxx ${r.aadhaar_last4}` : '—'}</TableCell><TableCell align="right">{r.trips}</TableCell>
              <TableCell><Switch size="small" checked={!!r.active} onChange={(e) => upd(r.driver_id, { active: e.target.checked })} /></TableCell>
            </TableRow>
          ))}
          <TableRow>
            <TableCell><TextField size="small" placeholder="Name" value={v.name || ''} onChange={(e) => setV({ ...v, name: e.target.value })} /></TableCell>
            <TableCell><TextField size="small" placeholder="Mobile" value={v.phone || ''} onChange={(e) => setV({ ...v, phone: e.target.value })} sx={{ width: 130 }} /></TableCell>
            <TableCell>
              <TextField select size="small" value={v.vendor_id || ''} onChange={(e) => setV({ ...v, vendor_id: e.target.value })} sx={{ width: 170 }} SelectProps={{ displayEmpty: true }}>
                <MenuItem value="">Our employee</MenuItem>
                {opts.data.vendors.map((x) => <MenuItem key={x.vendor_id} value={x.vendor_id}>{x.name}</MenuItem>)}
              </TextField>
            </TableCell>
            <TableCell><TextField size="small" placeholder="Licence no" value={v.licence_no || ''} onChange={(e) => setV({ ...v, licence_no: e.target.value })} sx={{ width: 140 }} /></TableCell>
            <TableCell><TextField size="small" type="date" value={v.licence_valid_until || ''} onChange={(e) => setV({ ...v, licence_valid_until: e.target.value })} /></TableCell>
            <TableCell><TextField size="small" placeholder="Last 4" value={v.aadhaar_last4 || ''} onChange={(e) => setV({ ...v, aadhaar_last4: e.target.value })} sx={{ width: 80 }} /></TableCell>
            <TableCell colSpan={2}><Button size="small" variant="outlined" disabled={!v.name || !v.phone} onClick={add}>Add driver</Button></TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </Section>
  );
};

export default TransportSettingsPage;
