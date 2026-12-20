/**
 * Shared pieces of the Transport screens (quote -> trip -> bill). API: backend/transport_api.py at /transport/*.
 * Times are entered and shown in Indian time (the server stores UTC).
 */
import React, { useCallback, useEffect, useState } from 'react';
import { Chip } from '@mui/material';
import apiService from '../../services/api';
import { errMsg, Row } from '../admin/pricebook/kit';

export { errMsg, rupees, useNotice, PageTitle, Section } from '../admin/pricebook/kit';
export type { Row } from '../admin/pricebook/kit';

export async function tapi<T = any>(method: 'get' | 'post' | 'put', path: string, body?: any): Promise<T> {
  const r: any = method === 'get' ? await apiService.get(`/transport${path}`) : await (apiService as any)[method](`/transport${path}`, body);
  return r?.data as T;
}

export function useT<T = any>(path: string | null, initial: T) {
  const [data, setData] = useState<T>(initial);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const reload = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try {
      setData(await tapi<T>('get', path));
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

export interface TOptions {
  customers: { brand_id: number; brand_name: string; customer_code: string; colo_created: boolean }[];
  cities: { city_id: number; city_name: string }[];
  sizes: { vehicle_type_id: number; code: string; name: string }[];   // v2 vehicle types (043)
  temperatures: { code: string; name: string }[];
  vendors: { vendor_id: number; vendor_code: string; name: string; phone: string | null }[];
  drivers: { driver_id: number; name: string; phone: string; vendor_id: number | null; vendor_name: string | null }[];
  location_types: { location_type_id: number; code: string; name: string }[];
  logins: { login_id: number; email: string }[];
  me: number | null;
  my_roles: string[];
  can_decide: boolean;
  limit_pct: number;
  eway_ready: boolean;
}

export const EMPTY_T: TOptions = {
  customers: [], cities: [], sizes: [], temperatures: [], vendors: [], drivers: [], location_types: [], logins: [],
  me: null, my_roles: [], can_decide: false, limit_pct: 10, eway_ready: false,
};

export const useTOptions = () => useT<TOptions>('/options', EMPTY_T);

/** "2026-12-07T09:30:00+00:00" -> "07 Dec 2026, 15:00" in IST. */
export const istText = (v: any): string => {
  if (!v) return '—';
  const d = new Date(v);
  if (isNaN(d.getTime())) return String(v);
  return d.toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false });
};

/** Now in IST as the value of a datetime-local input ("2026-12-07T15:00"). */
export const istNowInput = (): string => {
  const d = new Date(Date.now() + 330 * 60000);
  return d.toISOString().slice(0, 16);
};

export const dateText = (v: any): string => (v ? new Date(String(v).slice(0, 10) + 'T00:00:00').toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }) : '—');

export const BUCKETS = ['Needs vendor', 'Pending approval', 'Ready to start', 'On road', 'Delivered', 'Billed', 'Lost'];

const BUCKET_COLOR: Record<string, 'default' | 'warning' | 'info' | 'primary' | 'success' | 'error' | 'secondary'> = {
  'Needs vendor': 'warning', 'Pending approval': 'secondary', 'Ready to start': 'info', 'On road': 'primary',
  Delivered: 'success', Billed: 'default', Lost: 'error',
};

export const BucketChip: React.FC<{ bucket: string }> = ({ bucket }) => (
  <Chip size="small" label={bucket} color={BUCKET_COLOR[bucket] || 'default'} variant={bucket === 'Billed' ? 'outlined' : 'filled'} />
);

const STAGE_COLOR: Record<string, 'default' | 'info' | 'success' | 'error'> = { Draft: 'default', Sent: 'info', Confirmed: 'success', Lost: 'error' };
export const StageChip: React.FC<{ stage: string }> = ({ stage }) => <Chip size="small" label={stage} color={STAGE_COLOR[stage] || 'default'} />;

export const TEMP_NAME: Record<string, string> = { TF: 'Frozen', TC: 'Chilled', TA: 'Ambient' };

export const route = (r: Row) => `${r.from_name || '?'} → ${r.to_name || '?'}`;

/** Download a CSV (the API answers a file, not JSON). */
export async function downloadCsv(path: string, fallbackName: string) {
  const base = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';
  const res = await fetch(`${base}/transport${path}`, { headers: { Authorization: `Bearer ${localStorage.getItem('access_token') || ''}` } });
  if (!res.ok) {
    let msg = `Export failed (${res.status})`;
    try { msg = (await res.json()).message || msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') || '')?.[1] || fallbackName;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}
