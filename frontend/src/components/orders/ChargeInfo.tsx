import React from 'react';
import { Alert, Box, Chip, Stack, Tooltip, Typography } from '@mui/material';
import { WarningAmber as WarnIcon } from '@mui/icons-material';
import { OrderCharge } from '../../types/contracts';

/** What Cologic charges the brand for a drop, from Contract Management (contract → rate contract → city rate). */

const rupees = (n: number | null | undefined) =>
  n === null || n === undefined ? '—' : '₹' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });

const STAGE_LABEL: Record<OrderCharge['stage'], string> = {
  estimate: 'Estimate',
  planned: 'Planned',
  final: 'Final',
};

export const chargeExplanation = (c: OrderCharge): string => {
  if (c.same_drop_as) return `Same drop as ${c.same_drop_as} (same store, trip and brand) — charged once there.`;
  switch (c.basis) {
    case 'included':
      return `On the brand's dedicated vehicle (contract #${c.contract_id}). Included in the contract, nothing extra.`;
    case 'contract':
      return `Contract #${c.contract_id} rate ${rupees(c.rate)}.`;
    case 'rate_contract':
      return `${c.service_name}: city rate ${rupees(c.city_rate)} less ${c.discount_perc}% rate contract = ${rupees(c.rate)}.`;
    case 'city_rate':
      return `${c.service_name}: standard city rate ${rupees(c.city_rate)} (no discount for this brand).`;
    case 'market':
      return 'Billed at actuals.';
    default:
      return c.warning || c.basis_label;
  }
};

/** Compact cell for tables: amount + tooltip with the reasoning. */
export const ChargeCell: React.FC<{ charge?: OrderCharge | null }> = ({ charge }) => {
  if (!charge) return <Typography variant="body2" color="text.disabled">—</Typography>;
  const tip = (
    <Box>
      <div><b>{charge.basis_label}</b> · {STAGE_LABEL[charge.stage]}</div>
      <div>{chargeExplanation(charge)}</div>
      {charge.note && <div style={{ marginTop: 4 }}>{charge.note}</div>}
    </Box>
  );
  const unpriced = charge.amount === null && !charge.same_drop_as;
  return (
    <Tooltip title={tip} arrow>
      <Stack direction="row" spacing={0.5} alignItems="center" justifyContent="flex-end" sx={{ cursor: 'help' }}>
        {unpriced ? (
          <><WarnIcon fontSize="small" color="warning" /><Typography variant="body2" color="warning.main">No rate</Typography></>
        ) : charge.same_drop_as ? (
          <Typography variant="body2" color="text.secondary">same drop</Typography>
        ) : charge.basis === 'included' ? (
          <Typography variant="body2" color="success.main">Included</Typography>
        ) : (
          <Typography variant="body2" sx={{ fontStyle: charge.stage === 'estimate' ? 'italic' : 'normal', fontWeight: 500 }}>
            {charge.stage === 'estimate' ? '~' : ''}{rupees(charge.amount)}
          </Typography>
        )}
      </Stack>
    </Tooltip>
  );
};

/** Detailed block for the order screen / booking form. */
export const ChargePanel: React.FC<{ charge?: OrderCharge | null; title?: string }> = ({ charge, title }) => {
  if (!charge) return null;
  const unpriced = charge.amount === null && !charge.same_drop_as;
  return (
    <Box sx={{ p: 1.5, border: 1, borderColor: unpriced ? 'warning.light' : 'divider', borderRadius: 1, bgcolor: 'background.paper' }}>
      <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 0.5 }}>
        <Typography variant="subtitle2">{title || 'Delivery charge to the brand'}</Typography>
        <Chip size="small" label={charge.basis_label}
          color={charge.basis === 'included' ? 'success' : unpriced ? 'warning' : 'default'} />
        <Chip size="small" variant="outlined" label={STAGE_LABEL[charge.stage]} />
        <Box flexGrow={1} />
        <Typography variant="h6" sx={{ fontSize: 18 }}>
          {charge.same_drop_as ? '₹0' : charge.basis === 'included' ? 'Included' : rupees(charge.amount)}
        </Typography>
      </Stack>
      <Typography variant="body2" color="text.secondary">{chargeExplanation(charge)}</Typography>
      {charge.note && <Typography variant="caption" color="text.secondary" display="block">{charge.note}</Typography>}
      {unpriced && (
        <Alert severity="warning" sx={{ mt: 1, py: 0 }}>
          {charge.warning} The order can still go ahead; add the rate in Contract Management → City Rates.
        </Alert>
      )}
    </Box>
  );
};

export default ChargeCell;
