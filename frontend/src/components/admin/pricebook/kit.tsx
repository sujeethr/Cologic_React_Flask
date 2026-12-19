/**
 * Shared pieces of the Admin › Price Book screens (the one-time price book form, rebuilt in CoLo).
 * Edit in place: a cell saves when it loses focus (text / number) or on change (select / checkbox / chips).
 * API: backend/admin_api.py at /admin/*.
 */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Card, CardContent, Checkbox, Chip, ClickAwayListener, MenuItem, Snackbar, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import apiService from '../../../services/api';

export type Row = Record<string, any>;
export type Opt = [string | number, string];

export const errMsg = (e: any): string => e?.response?.data?.message || e?.message || 'Something went wrong';
export const rupees = (n: any): string =>
  n === null || n === undefined || n === '' ? '—' : '₹' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });

export async function api<T = any>(method: 'get' | 'post' | 'put' | 'delete', path: string, body?: any): Promise<T> {
  const r: any = method === 'get' ? await apiService.get(`/admin${path}`) : await (apiService as any)[method](`/admin${path}`, body);
  return r?.data as T;
}

/** Load once (and on reload()); error shown by the caller. */
export function useLoad<T = any>(path: string, initial: T) {
  const [data, setData] = useState<T>(initial);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const reload = useCallback(async () => {
    try {
      setData(await api<T>('get', path));
      setError('');
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [path]);
  useEffect(() => { reload(); }, [reload]);
  return { data, setData, loading, error, reload };
}

export interface Options {
  cities: { city_id: number; city_name: string }[];
  warehouses: { warehouse_id: number; warehouse_name: string; city_id: number; city_name: string }[];
  customers: { brand_id: number; brand_name: string; customer_code: string }[];
  brands: { brand_id: number; brand_name: string; customer_code: string | null }[];
  lookups: { kind: string; code: string; name: string; value: number | null; per: string | null; applies_to: string[] | null; is_active: boolean }[];
  transport_resources: { code: string; name: string; per_km: number | null; per_hour: number | null; is_active: boolean }[];
  warehouse_resources: { code: string; name: string; counted_in: string; is_active: boolean }[];
  transport_addons: { code: string; name: string; unit: string | null; is_active: boolean }[];
  warehouse_addons: { code: string; name: string; unit: string | null; is_active: boolean }[];
  transport_bundles: { code: string; name: string; is_active: boolean }[];
  warehouse_bundles: { code: string; name: string; is_active: boolean }[];
  /** v2 masters (037) */
  vehicle_types: { vehicle_type_id: number; code: string; name: string; legacy_code: string | null; is_active: boolean }[];
  parties: { party_id: number; party_type: 'customer' | 'vendor' | 'both'; code: string | null; name: string; active: boolean }[];
}

export const EMPTY_OPTIONS: Options = {
  cities: [], warehouses: [], customers: [], brands: [], lookups: [], transport_resources: [], warehouse_resources: [],
  transport_addons: [], warehouse_addons: [], transport_bundles: [], warehouse_bundles: [], vehicle_types: [], parties: [],
};

export const useOptions = () => useLoad<Options>('/options', EMPTY_OPTIONS);

/** Lookup options of one kind (duration, temperature, service, included_km, included_hours), optionally for T / WH only. */
export const lookupOpts = (o: Options, kind: string, appliesTo?: string): Opt[] =>
  o.lookups.filter((l) => l.kind === kind && l.is_active && (!appliesTo || !l.applies_to || l.applies_to.includes(appliesTo)))
    .map((l) => [l.code, kind.startsWith('included') && l.per ? `${l.name} a ${l.per}` : l.name]);

export const nameOf = (opts: Opt[], v: any): string => (opts.find(([k]) => String(k) === String(v)) || [null, v ?? ''])[1] as string;

/** A titled card with the form's explanation under the title. */
export const Section: React.FC<{ title: string; hint?: React.ReactNode; action?: React.ReactNode; children?: React.ReactNode }> =
  ({ title, hint, action, children }) => (
    <Card sx={{ mb: 2 }}>
      <CardContent>
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: hint ? 0.5 : 1 }}>
          <Typography variant="h6">{title}</Typography>
          {action}
        </Stack>
        {hint && <Typography component="div" variant="body2" color="text.secondary" sx={{ mb: 1.5, maxWidth: 1100 }}>{hint}</Typography>}
        {children}
      </CardContent>
    </Card>
  );

export const PageTitle: React.FC<{ title: string; hint?: React.ReactNode; children?: React.ReactNode }> = ({ title, hint, children }) => (
  <Box sx={{ mb: 2 }}>
    <Stack direction="row" alignItems="center" spacing={2}>
      <Typography variant="h4">{title}</Typography>
      {children}
    </Stack>
    {hint && <Typography component="div" variant="body2" color="text.secondary" sx={{ mt: 0.5, maxWidth: 1100 }}>{hint}</Typography>}
  </Box>
);

/** Snackbar for save results; returns [element, notify]. */
export function useNotice(): [React.ReactElement, (msg: string, ok?: boolean) => void] {
  const [n, setN] = useState<{ msg: string; ok: boolean } | null>(null);
  const el = (
    <Snackbar open={!!n} autoHideDuration={n?.ok ? 1800 : 6000} onClose={() => setN(null)} anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}>
      <Alert severity={n?.ok ? 'success' : 'error'} variant="filled" onClose={() => setN(null)}>{n?.msg}</Alert>
    </Snackbar>
  );
  return [el, (msg, ok = false) => setN({ msg, ok })];
}

// ------------------------------------------------------------------ editable cells
export type ColType = 'text' | 'number' | 'select' | 'bool' | 'list' | 'chips' | 'date' | 'readonly';

export interface Col {
  field: string;
  label: string;
  type?: ColType;
  options?: Opt[] | ((row: Row) => Opt[]);
  width?: number | string;
  placeholder?: string;
  align?: 'left' | 'right';
  render?: (row: Row) => React.ReactNode;        // read-only display
  editable?: (row: Row) => boolean;
  tip?: string;
  blank?: string;                                 // label of the empty choice in a select ('' = none allowed)
}

const sx = { '& .MuiInputBase-input': { py: 0.6, px: 1, fontSize: '0.8125rem' } };

/** An editable cell. `lazy`: shown as plain text until clicked (or tabbed into), then the real input; big tables stay light
 * (a text box is ~8 page elements, a plain cell 1). */
export const EditCell: React.FC<{ col: Col; row: Row; onSave: (value: any) => Promise<void> | void; lazy?: boolean }> = ({ col, row, onSave, lazy }) => {
  const [editing, setEditing] = useState(false);
  const type = col.type || 'text';
  const readOnly = type === 'readonly' || !!col.render || (!!col.editable && !col.editable(row));
  if (lazy && !editing && !readOnly && type !== 'bool') return <CellText col={col} row={row} onOpen={() => setEditing(true)} />;
  return <LiveCell col={col} row={row} onSave={onSave} focus={lazy} onDone={lazy ? () => setEditing(false) : undefined} />;
};

const CellText: React.FC<{ col: Col; row: Row; onOpen: () => void }> = ({ col, row, onOpen }) => {
  const v = row[col.field];
  const type = col.type || 'text';
  const empty = v == null || v === '' || (Array.isArray(v) && !v.length);
  const text = empty ? '' : type === 'select' ? nameOf(resolve(col, row), v)
    : Array.isArray(v) ? v.map((k) => nameOf(resolve(col, row), k)).join(', ') : String(v);
  const right = (col.align || (type === 'number' ? 'right' : 'left')) === 'right';
  return (
    <Box tabIndex={0} role="button" title="Click to edit" onClick={onOpen} onFocus={onOpen}
      sx={{ minHeight: 31, px: 1, display: 'flex', alignItems: 'center', justifyContent: right ? 'flex-end' : 'flex-start', boxSizing: 'border-box',
        border: '1px solid', borderColor: 'grey.200', borderRadius: 1, cursor: 'text', fontSize: '0.8125rem', whiteSpace: 'nowrap',
        overflow: 'hidden', textOverflow: 'ellipsis', color: empty ? 'text.disabled' : 'inherit', '&:hover': { borderColor: 'grey.500' } }}>
      {empty ? (type === 'select' && col.blank ? col.blank : col.placeholder || '') : text}
    </Box>
  );
};

const LiveCell: React.FC<{ col: Col; row: Row; onSave: (value: any) => Promise<void> | void; focus?: boolean; onDone?: () => void }> =
  ({ col, row, onSave, focus, onDone }) => {
  const value = row[col.field];
  const [draft, setDraft] = useState<any>(value ?? '');
  const skip = useRef(false);    // Escape: leave without saving
  const saving = useRef(false);  // a select is saving: stay open until the new value is back
  useEffect(() => { setDraft(Array.isArray(value) ? value.join(', ') : value ?? ''); }, [value]);
  const type = col.type || 'text';
  const save = (v: any) => {
    saving.current = true;
    return Promise.resolve(onSave(v)).finally(() => { saving.current = false; onDone?.(); });
  };
  if (type === 'readonly' || col.render || (col.editable && !col.editable(row))) {
    return <>{col.render ? col.render(row) : type === 'select' ? nameOf(resolve(col, row), value) : Array.isArray(value) ? value.join(', ') : value ?? ''}</>;
  }
  if (type === 'bool') {
    return <Checkbox size="small" checked={!!value} onChange={(e) => onSave(e.target.checked)} sx={{ p: 0.25 }} />;
  }
  if (type === 'select') {
    const opts = resolve(col, row);
    return (
      <TextField select size="small" fullWidth value={value ?? ''} sx={sx} onChange={(e) => save(e.target.value === '' ? null : e.target.value)}
        SelectProps={{ displayEmpty: true, defaultOpen: !!focus, onClose: () => setTimeout(() => { if (!saving.current) onDone?.(); }, 0) }}>
        {col.blank !== undefined && <MenuItem value=""><em>{col.blank || '—'}</em></MenuItem>}
        {value != null && value !== '' && !opts.some(([k]) => String(k) === String(value)) && <MenuItem value={value}>{String(value)}</MenuItem>}
        {opts.map(([k, l]) => <MenuItem key={String(k)} value={k as any}>{l}</MenuItem>)}
      </TextField>
    );
  }
  if (type === 'chips') {
    const opts = resolve(col, row);
    const cur: string[] = Array.isArray(value) ? value : [];
    const ac = (
      <Autocomplete multiple size="small" options={opts.map(([k]) => String(k))} value={cur} openOnFocus
        getOptionLabel={(k) => nameOf(opts, k)} onChange={(_, v) => onSave(v)} disableClearable
        renderTags={(v, getTagProps) => v.map((k, i) => <Chip size="small" label={nameOf(opts, k)} {...getTagProps({ index: i })} key={k} />)}
        renderInput={(p) => <TextField {...p} autoFocus={focus} placeholder={cur.length ? '' : col.placeholder || '+ add'} sx={sx} />} />
    );
    return onDone ? <ClickAwayListener onClickAway={onDone}><div>{ac}</div></ClickAwayListener> : ac;
  }
  const changed = () => String(draft ?? '') !== String(Array.isArray(value) ? value.join(', ') : value ?? '');
  return (
    <TextField size="small" fullWidth value={draft} placeholder={col.placeholder} type={type === 'date' ? 'date' : 'text'} sx={sx} autoFocus={focus}
      inputProps={{ style: { textAlign: col.align || (type === 'number' ? 'right' : 'left') } }}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => {
        if (skip.current) { skip.current = false; setDraft(value ?? ''); onDone?.(); return; }
        if (changed()) save(draft === '' ? null : draft); else onDone?.();
      }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
        if (e.key === 'Escape') { skip.current = true; (e.target as HTMLInputElement).blur(); }
      }} />
  );
};

const resolve = (col: Col, row: Row): Opt[] => (typeof col.options === 'function' ? col.options(row) : col.options || []);

/** A table of rows with editable cells. onSave(row, field, value) persists one change. */
export const EditTable: React.FC<{
  cols: Col[]; rows: Row[]; rowKey: string; onSave: (row: Row, field: string, value: any) => Promise<void>;
  group?: (row: Row) => string; dim?: (row: Row) => boolean; maxHeight?: number; dense?: boolean; extra?: (row: Row) => React.ReactNode;
}> = ({ cols, rows, rowKey, onSave, group, dim, maxHeight, extra }) => {
  let last = '';
  return (
    <TableContainer sx={{ maxHeight: maxHeight || 'none', border: '1px solid', borderColor: 'grey.200', borderRadius: 1 }}>
      <Table size="small" stickyHeader>
        <TableHead>
          <TableRow>
            {cols.map((c) => (
              <TableCell key={c.field} sx={{ fontWeight: 600, whiteSpace: 'nowrap', width: c.width, textAlign: c.align || (c.type === 'number' ? 'right' : 'left'), bgcolor: 'grey.50' }}>
                {c.tip ? <Tooltip title={c.tip}><span style={{ textDecoration: 'underline dotted' }}>{c.label}</span></Tooltip> : c.label}
              </TableCell>
            ))}
            {extra && <TableCell sx={{ bgcolor: 'grey.50' }} />}
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((r) => {
            const g = group ? group(r) : '';
            const head = group && g !== last ? (last = g, (
              <TableRow key={'g-' + g}><TableCell colSpan={cols.length + (extra ? 1 : 0)} sx={{ bgcolor: 'grey.100', fontWeight: 600 }}>{g}</TableCell></TableRow>
            )) : null;
            return (
              <React.Fragment key={r[rowKey]}>
                {head}
                <TableRow sx={{ opacity: dim && dim(r) ? 0.5 : 1, verticalAlign: 'middle' }}>
                  {cols.map((c) => (
                    <TableCell key={c.field} sx={{ width: c.width, minWidth: c.width, py: 0.5, textAlign: c.align || (c.type === 'number' ? 'right' : 'left') }}>
                      <EditCell lazy col={c} row={r} onSave={(v) => onSave(r, c.field, v)} />
                    </TableCell>
                  ))}
                  {extra && <TableCell sx={{ py: 0.5, whiteSpace: 'nowrap' }}>{extra(r)}</TableCell>}
                </TableRow>
              </React.Fragment>
            );
          })}
          {!rows.length && <TableRow><TableCell colSpan={cols.length + 1}><Typography variant="body2" color="text.secondary">Nothing here yet.</Typography></TableCell></TableRow>}
        </TableBody>
      </Table>
    </TableContainer>
  );
};

/** One-line "add" form: fields shown inline, Add enabled when the required ones are filled. */
export const AddRow: React.FC<{ cols: Col[]; required: string[]; onAdd: (v: Row) => Promise<any>; label?: string; initial?: Row }> =
  ({ cols, required, onAdd, label, initial }) => {
    const [v, setV] = useState<Row>(initial || {});
    const [busy, setBusy] = useState(false);
    const ready = required.every((f) => v[f] !== undefined && v[f] !== null && v[f] !== '' && !(Array.isArray(v[f]) && !v[f].length));
    return (
      <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1.5, flexWrap: 'wrap', rowGap: 1 }}>
        {cols.map((c) => (
          <Box key={c.field} sx={{ width: c.width || 160 }}>
            {(c.type === 'select' || c.type === 'chips') ? (
              <EditCell col={{ ...c, blank: c.blank ?? c.label + '…' }} row={v} onSave={(x) => setV({ ...v, [c.field]: x })} />
            ) : c.type === 'bool' ? (
              <Stack direction="row" alignItems="center"><EditCell col={c} row={v} onSave={(x) => setV({ ...v, [c.field]: x })} /><Typography variant="body2">{c.label}</Typography></Stack>
            ) : (
              <TextField size="small" fullWidth placeholder={c.placeholder || c.label} value={v[c.field] ?? ''} sx={sx} type={c.type === 'date' ? 'date' : 'text'}
                onChange={(e) => setV({ ...v, [c.field]: e.target.value })} />
            )}
          </Box>
        ))}
        <Button size="small" variant="contained" disabled={!ready || busy}
          onClick={async () => { setBusy(true); try { await onAdd(v); setV(initial || {}); } finally { setBusy(false); } }}>
          {label || 'Add'}
        </Button>
      </Stack>
    );
  };

/** Standard save handler for a /t/<table> list: PUT the one field, replace the row with the server's copy. */
export function tableSaver(table: string, pk: string, setRows: (f: (rs: Row[]) => Row[]) => void, notify: (m: string, ok?: boolean) => void) {
  return async (row: Row, field: string, value: any) => {
    try {
      const fresh = await api<Row>('put', `/t/${table}/${row[pk]}`, { [field]: value });
      setRows((rs) => rs.map((r) => (r[pk] === row[pk] ? { ...r, ...fresh } : r)));   // keeps listed extras (names, counts)
      notify('Saved', true);
    } catch (e) {
      notify(errMsg(e));
      setRows((rs) => [...rs]);
    }
  };
}

export const ActiveChip: React.FC<{ active: boolean }> = ({ active }) =>
  active ? null : <Chip size="small" label="inactive" variant="outlined" sx={{ ml: 1 }} />;
