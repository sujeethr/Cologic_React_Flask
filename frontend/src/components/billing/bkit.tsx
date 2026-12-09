/**
 * Shared pieces of the Billing screens (stage 1: transaction records). API: backend/billing_api.py at /billing/*.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { Chip } from '@mui/material';
import apiService from '../../services/api';
import { errMsg } from '../admin/pricebook/kit';

export { errMsg, rupees, useNotice, PageTitle, Section } from '../admin/pricebook/kit';
export type { Row } from '../admin/pricebook/kit';

export async function bapi<T = any>(method: 'get' | 'post' | 'delete', path: string, body?: any): Promise<T> {
  const url = `/billing${path}`;
  const r: any = method === 'get' ? await apiService.get(url) : method === 'delete' ? await apiService.delete(url) : await apiService.post(url, body);
  return r?.data as T;
}

export function useB<T = any>(path: string | null, initial: T) {
  const [data, setData] = useState<T>(initial);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const reload = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try {
      setData(await bapi<T>('get', path));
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

export const thisMonth = (): string => new Date().toISOString().slice(0, 7);
export const monthText = (m: string): string => new Date(m.slice(0, 7) + '-01T00:00:00').toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });
export const dayText = (v: any): string => (v ? new Date(String(v).slice(0, 10) + 'T00:00:00').toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) : '—');

export const SOURCE_LABEL: Record<string, string> = {
  contract_month: 'Contract month', transport_trip: 'Transport trip', distribution_trip: 'Distribution trip', inward: 'Storage per day', manual: 'Other',
};
const STATUS_COLOR: Record<string, 'default' | 'warning' | 'success' | 'error'> = { draft: 'warning', completed: 'success', cancelled: 'error' };
export const StatusChip: React.FC<{ status: string; source?: string }> = ({ status, source }) => (
  <Chip size="small" variant="outlined" color={STATUS_COLOR[status] || 'default'}
    label={status === 'draft' ? (source === 'contract_month' ? 'Running' : source === 'inward' ? 'In store' : 'In progress') : status === 'completed' ? 'Completed' : 'Cancelled'} />
);
export const SourceChip: React.FC<{ source: string }> = ({ source }) => <Chip size="small" label={SOURCE_LABEL[source] || source} />;
