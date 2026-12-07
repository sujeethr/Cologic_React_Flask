import React, { useState } from 'react';
import { Alert, Box, Button, Card, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from '@mui/material';
import { ReasonDialog } from './QuotesPage';
import { dateText, errMsg, istText, PageTitle, route, Row, rupees, Section, tapi, useNotice, useT } from './tkit';

/** Transport › Rate Approvals: vendor rates above the limit (and hailed trucks) wait here for an approver. */
const RateApprovalsPage: React.FC = () => {
  const ap = useT<Row>('/approvals', { pending: [], history: [], can_decide: false, approver_roles: [], limit_pct: 10, message: '' });
  const [ask, setAsk] = useState<{ trip: Row; decision: string } | null>(null);
  const [notice, notify] = useNotice();
  const decide = async (trip: Row, decision: string, note = '') => {
    try {
      await tapi('post', '/approvals/decide', { trip_id: trip.trip_id, decision, note });
      notify(`${trip.trip_no}: ${decision}`, true);
    } catch (e) { notify(errMsg(e)); }
    ap.reload();
  };
  const d = ap.data;
  return (
    <Box>
      <PageTitle title="Rate Approvals" hint={`A vendor rate more than ${d.limit_pct}% above the quote waits here. Approve, ask operations to renegotiate (reason needed), or drop the trip (reason needed).`} />
      {ap.error && <Alert severity="error" sx={{ mb: 1 }}>{ap.error}</Alert>}
      {d.message && <Alert severity="info" sx={{ mb: 1.5 }}>{d.message}</Alert>}
      {!ap.loading && !d.pending.length && <Alert severity="success" sx={{ mb: 2 }}>Nothing waiting for approval.</Alert>}
      {d.pending.map((t: Row) => (
        <Card key={t.trip_id} sx={{ p: 2, mb: 1.5 }}>
          <Stack direction={{ xs: 'column', md: 'row' }} spacing={3}>
            <Box sx={{ flex: 1 }}>
              <Typography variant="h6">{t.trip_no} · {t.brand_name}</Typography>
              <Typography variant="body2">{route(t)} · {t.size_name} · pickup {dateText(t.pickup_date)}</Typography>
              <Typography variant="body2" sx={{ mt: 1 }}>
                Quote <b>{rupees(t.quoted_rate)}</b> · vendor <b>{rupees(t.vendor_rate)}</b> ({t.vendor_name}, {t.regn_no}) ·{' '}
                <b style={{ color: '#ed6c02' }}>{t.rate_gap_pct > 0 ? '+' : ''}{t.rate_gap_pct}%</b>
              </Typography>
              <Typography variant="body2" color="text.secondary">{t.rate_reason}</Typography>
              <Typography variant="caption" color="text.secondary">
                Entered by {t.assigned_by} on {istText(t.assigned_at)} · waiting {t.days_waiting ?? 0} day(s) · renegotiated {t.renegotiations} time(s)
                {t.last_refused_rate ? ` · last refused ${rupees(t.last_refused_rate)}` : ''}
              </Typography>
            </Box>
            <Box sx={{ width: { md: 380 } }}>
              <Typography variant="caption" color="text.secondary">Last rates on this route and size</Typography>
              {t.route_history.length ? (
                <Table size="small">
                  <TableBody>
                    {t.route_history.map((h: Row) => (
                      <TableRow key={h.trip_no}><TableCell>{h.trip_no}</TableCell><TableCell>{dateText(h.pickup_date)}</TableCell>
                        <TableCell>{h.vendor_name}</TableCell><TableCell align="right">{rupees(h.vendor_rate)}</TableCell></TableRow>
                    ))}
                  </TableBody>
                </Table>
              ) : <Typography variant="body2" color="text.secondary">None yet.</Typography>}
            </Box>
          </Stack>
          <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}>
            <Button variant="contained" color="success" disabled={!d.can_decide} onClick={() => decide(t, 'Approved')}>Approve</Button>
            <Button variant="outlined" disabled={!d.can_decide} onClick={() => setAsk({ trip: t, decision: 'Renegotiate' })}>Renegotiate…</Button>
            <Button color="error" disabled={!d.can_decide} onClick={() => setAsk({ trip: t, decision: 'Dropped' })}>Drop trip…</Button>
          </Stack>
        </Card>
      ))}
      <Section title="Decided">
        <Table size="small">
          <TableHead><TableRow><TableCell>When</TableCell><TableCell>Trip</TableCell><TableCell>Customer</TableCell><TableCell>Decision</TableCell>
            <TableCell align="right">Vendor / quote</TableCell><TableCell>By</TableCell><TableCell>Note</TableCell></TableRow></TableHead>
          <TableBody>
            {d.history.map((h: Row) => (
              <TableRow key={h.decision_id}><TableCell>{istText(h.decided_at)}</TableCell><TableCell>{h.trip_no}</TableCell><TableCell>{h.brand_name}</TableCell>
                <TableCell>{h.decision}</TableCell><TableCell align="right">{rupees(h.vendor_rate)} / {rupees(h.quoted_rate)} ({h.gap_pct}%)</TableCell>
                <TableCell>{h.decided_by}</TableCell><TableCell>{h.note}</TableCell></TableRow>
            ))}
            {!d.history.length && <TableRow><TableCell colSpan={7}><Typography color="text.secondary">No decisions yet.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table>
      </Section>
      {ask && (
        <ReasonDialog title={ask.decision === 'Renegotiate' ? `Renegotiate ${ask.trip.trip_no}: why?` : `Drop ${ask.trip.trip_no}: why?`}
          okLabel={ask.decision === 'Renegotiate' ? 'Renegotiate' : 'Drop trip'} onClose={() => setAsk(null)}
          onOk={(r) => { const a = ask; setAsk(null); decide(a.trip, a.decision, r); }} />
      )}
      {notice}
    </Box>
  );
};

export default RateApprovalsPage;
