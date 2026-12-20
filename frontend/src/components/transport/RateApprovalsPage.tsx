import React, { useState } from 'react';
import { Alert, Box, Button, Card, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from '@mui/material';
import { ReasonDialog } from './QuotesPage';
import { dateText, errMsg, istText, PageTitle, route, Row, rupees, Section, tapi, useNotice, useT } from './tkit';

/** Transport › Rate Approvals: quotes below the Rate Card floor and vendor rates above the limit (and hailed trucks) wait here
 *  for an approver (v2 approvals log, 049). */
const RateApprovalsPage: React.FC = () => {
  const ap = useT<Row>('/approvals', { pending: [], quotes: [], history: [], can_decide: false, approver_roles: [], limit_pct: 10, message: '' });
  const [ask, setAsk] = useState<{ trip: Row; decision: string } | null>(null);
  const [refuse, setRefuse] = useState<Row | null>(null);
  const [notice, notify] = useNotice();
  const decide = async (trip: Row, decision: string, note = '') => {
    try {
      await tapi('post', '/approvals/decide', { trip_id: trip.trip_id, decision, note });
      notify(`${trip.trip_no}: ${decision}`, true);
    } catch (e) { notify(errMsg(e)); }
    ap.reload();
  };
  const decideQuote = async (qt: Row, decision: string, note = '') => {
    try {
      await tapi('post', '/approvals/decide', { quote_id: qt.quote_id, decision, note });
      notify(`${qt.quote_no}: ${decision}`, true);
    } catch (e) { notify(errMsg(e)); }
    ap.reload();
  };
  const d = ap.data;
  return (
    <Box>
      <PageTitle title="Rate Approvals" hint={`A quote below the Rate Card floor waits here before it can be sent (approve or refuse, reason needed). A vendor rate more than ${d.limit_pct}% above the quote waits here too: approve, ask operations to renegotiate (reason needed), or drop the trip (reason needed).`} />
      {ap.error && <Alert severity="error" sx={{ mb: 1 }}>{ap.error}</Alert>}
      {d.message && <Alert severity="info" sx={{ mb: 1.5 }}>{d.message}</Alert>}
      {d.quotes.map((qt: Row) => (
        <Card key={`q${qt.quote_id}`} sx={{ p: 2, mb: 1.5 }}>
          <Typography variant="h6">{qt.quote_no} · {qt.brand_name} <Typography component="span" variant="body2" color="text.secondary">quote below the floor</Typography></Typography>
          <Typography variant="body2" sx={{ mt: 0.5 }}>{qt.reason}</Typography>
          <Typography variant="caption" color="text.secondary">
            {qt.lines} trip(s), total {rupees(qt.total_rate)} · asked by {qt.requested_by} on {istText(qt.requested_at)} · waiting {qt.days_waiting ?? 0} day(s)
          </Typography>
          <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}>
            <Button variant="contained" color="success" disabled={!d.can_decide} onClick={() => decideQuote(qt, 'Approved')}>Approve price</Button>
            <Button color="error" disabled={!d.can_decide} onClick={() => setRefuse(qt)}>Refuse…</Button>
          </Stack>
        </Card>
      ))}
      {!ap.loading && !d.pending.length && !d.quotes.length && <Alert severity="success" sx={{ mb: 2 }}>Nothing waiting for approval.</Alert>}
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
          <TableHead><TableRow><TableCell>When</TableCell><TableCell>Trip / quote</TableCell><TableCell>Customer</TableCell><TableCell>Decision</TableCell>
            <TableCell align="right">Vendor / quote</TableCell><TableCell>By</TableCell><TableCell>Note</TableCell></TableRow></TableHead>
          <TableBody>
            {d.history.map((h: Row) => (
              <TableRow key={h.approval_id}><TableCell>{istText(h.decided_at)}</TableCell><TableCell>{h.ref}</TableCell><TableCell>{h.brand_name}</TableCell>
                <TableCell>{h.decision}</TableCell>
                <TableCell align="right">{h.object_type === 'quote' ? 'below floor' : `${rupees(h.vendor_rate)} / ${rupees(h.quoted_rate)} (${h.gap_pct}%)`}</TableCell>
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
      {refuse && (
        <ReasonDialog title={`Refuse the price on ${refuse.quote_no}: why?`} okLabel="Refuse" onClose={() => setRefuse(null)}
          onOk={(r) => { const qt = refuse; setRefuse(null); decideQuote(qt, 'Refused', r); }} />
      )}
      {notice}
    </Box>
  );
};

export default RateApprovalsPage;
