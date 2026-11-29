import React from 'react';
import { Chip } from '@mui/material';
import { ContractState, DatedStatus, PricingType } from '../../types/contracts';

export const errMsg = (e: any): string =>
  e?.response?.data?.message || e?.message || 'Something went wrong';

export const rupees = (n: number | null | undefined): string =>
  n === null || n === undefined
    ? '-'
    : '₹' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });

export const fmtDate = (d: string | null | undefined): string =>
  d ? new Date(d + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '';

export const period = (from: string | null, to: string | null): string =>
  to ? `${fmtDate(from)} – ${fmtDate(to)}` : `from ${fmtDate(from)}`;

export const isoToday = (offsetDays = 0): string => {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${day}`;
};

export const PRICING_LABEL: Record<PricingType, string> = {
  contract: 'Contract',
  rate: 'Ad-hoc (rate contract)',
  market: 'Market rate',
};

export const PRICING_HELP: Record<PricingType, string> = {
  contract: 'Pre-booked resource. Only billable under a signed contract with the brand.',
  rate: 'Offered ad hoc in cities that have a rate. Brands may get a rate-contract discount.',
  market: 'Billed at actuals. Never rate-locked or discounted.',
};

export const PricingChip: React.FC<{ type: PricingType }> = ({ type }) => (
  <Chip
    size="small"
    label={PRICING_LABEL[type]}
    color={type === 'contract' ? 'primary' : type === 'rate' ? 'success' : 'default'}
    variant={type === 'market' ? 'outlined' : 'filled'}
  />
);

export const DatedChip: React.FC<{ status: DatedStatus }> = ({ status }) => (
  <Chip
    size="small"
    variant="outlined"
    label={status === 'current' ? 'Current' : status === 'scheduled' ? 'Scheduled' : 'Ended'}
    color={status === 'current' ? 'success' : status === 'scheduled' ? 'info' : 'default'}
  />
);

export const ContractStateChip: React.FC<{ state: ContractState }> = ({ state }) => {
  const map: Record<ContractState, { label: string; color: any }> = {
    active: { label: 'Active', color: 'success' },
    upcoming: { label: 'Starts later', color: 'info' },
    draft: { label: 'Draft', color: 'warning' },
    ended: { label: 'Ended', color: 'default' },
    cancelled: { label: 'Cancelled', color: 'error' },
  };
  return <Chip size="small" label={map[state].label} color={map[state].color} />;
};
