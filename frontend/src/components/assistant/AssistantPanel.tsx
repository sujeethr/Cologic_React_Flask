import React, { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Drawer,
  IconButton,
  Paper,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import {
  AutoAwesome as AssistantIcon,
  Close as CloseIcon,
  Download as DownloadIcon,
  RestartAlt as NewChatIcon,
  Send as SendIcon,
  TableChart as TableIcon,
} from '@mui/icons-material';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

interface ResultTable {
  title: string;
  columns: string[];
  rows: any[][];
  truncated: boolean;
}

interface ChatItem {
  role: 'user' | 'assistant';
  text: string;
  statuses?: string[];
  tables?: ResultTable[];
  error?: string;
  pending?: boolean;
}

const SUGGESTIONS = [
  'How many secondary orders are still Accepted, by city?',
  'Show order S-11-2026-8620',
  'Stock of Belgian Dark Chocolate in Mumbai',
  'Top 10 stores by invoice value this month',
  'Monthly value of each active contract, by customer',
];

const toCsv = (t: ResultTable) => {
  const cell = (v: any) => {
    const s = v === null || v === undefined ? '' : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [t.columns.map(cell).join(','), ...t.rows.map((r) => r.map(cell).join(','))].join('\n');
};

const downloadCsv = (t: ResultTable) => {
  const blob = new Blob([toCsv(t)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${(t.title || 'report').replace(/[^\w-]+/g, '_').slice(0, 60)}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
};

const TablePreview: React.FC<{ table: ResultTable }> = ({ table }) => {
  const preview = table.rows.slice(0, 8);
  return (
    <Paper variant="outlined" sx={{ mt: 1, overflow: 'hidden' }}>
      <Stack direction="row" alignItems="center" spacing={1} sx={{ px: 1.5, py: 0.75, bgcolor: 'grey.50' }}>
        <TableIcon fontSize="small" color="action" />
        <Typography variant="caption" sx={{ flexGrow: 1, fontWeight: 600 }} noWrap>
          {table.title} · {table.rows.length}
          {table.truncated ? '+' : ''} row{table.rows.length === 1 ? '' : 's'}
        </Typography>
        <Tooltip title="Download as CSV (opens in Excel)">
          <IconButton size="small" onClick={() => downloadCsv(table)} aria-label="Download CSV">
            <DownloadIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </Stack>
      <Box sx={{ overflowX: 'auto', maxHeight: 220 }}>
        <table style={{ borderCollapse: 'collapse', width: '100%', fontSize: '0.72rem' }}>
          <thead>
            <tr>
              {table.columns.map((c) => (
                <th key={c} style={{ textAlign: 'left', padding: '4px 8px', borderBottom: '1px solid #e0e0e0', whiteSpace: 'nowrap' }}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.map((r, i) => (
              <tr key={i}>
                {r.map((v, j) => (
                  <td key={j} style={{ padding: '3px 8px', borderBottom: '1px solid #f0f0f0', whiteSpace: 'nowrap' }}>
                    {v === null || v === undefined ? '' : String(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Box>
      {table.rows.length > preview.length && (
        <Typography variant="caption" color="text.secondary" sx={{ display: 'block', px: 1.5, py: 0.5 }}>
          Showing {preview.length} of {table.rows.length}; download for all rows
          {table.truncated ? ' (results were capped at 200 rows)' : ''}.
        </Typography>
      )}
    </Paper>
  );
};

const AssistantPanel: React.FC<{ open: boolean; onClose: () => void }> = ({ open, onClose }) => {
  const [items, setItems] = useState<ChatItem[]>([]);
  const [input, setInput] = useState('');
  const [running, setRunning] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [items]);

  const updateLast = (fn: (it: ChatItem) => ChatItem) =>
    setItems((prev) => [...prev.slice(0, -1), fn(prev[prev.length - 1])]);

  const send = async (question: string) => {
    const q = question.trim();
    if (!q || running) return;
    const history = [
      ...items
        .filter((it) => !it.pending && it.text)
        .map((it) => ({ role: it.role, content: it.text })),
      { role: 'user' as const, content: q },
    ];
    setItems((prev) => [...prev, { role: 'user', text: q }, { role: 'assistant', text: '', statuses: [], tables: [], pending: true }]);
    setInput('');
    setRunning(true);
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const response = await fetch(`${API_BASE_URL}/assistant/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${localStorage.getItem('access_token') || ''}`,
        },
        body: JSON.stringify({ messages: history }),
        signal: controller.signal,
      });
      if (!response.ok || !response.body) {
        const err = await response.json().catch(() => ({}));
        throw new Error(err.message || err.msg || `Request failed (${response.status})`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() || '';
        for (const part of parts) {
          const line = part.split('\n').find((l) => l.startsWith('data: '));
          if (!line) continue;
          const ev = JSON.parse(line.slice(6));
          if (ev.type === 'status') updateLast((it) => ({ ...it, statuses: [...(it.statuses || []), ev.text] }));
          else if (ev.type === 'table') updateLast((it) => ({ ...it, tables: [...(it.tables || []), ev] }));
          else if (ev.type === 'answer') updateLast((it) => ({ ...it, text: ev.text }));
          else if (ev.type === 'error') updateLast((it) => ({ ...it, error: ev.message }));
        }
      }
    } catch (e: any) {
      if (e.name !== 'AbortError') updateLast((it) => ({ ...it, error: e.message || 'Something went wrong' }));
    } finally {
      updateLast((it) => ({ ...it, pending: false }));
      setRunning(false);
      abortRef.current = null;
    }
  };

  const newChat = () => {
    abortRef.current?.abort();
    setItems([]);
  };

  return (
    <Drawer
      anchor="right"
      open={open}
      onClose={onClose}
      ModalProps={{ keepMounted: true }}
      // The app theme styles drawers as the dark sidebar; this panel uses the normal light surface
      PaperProps={{
        sx: {
          width: { xs: '100vw', sm: 480 },
          display: 'flex',
          flexDirection: 'column',
          backgroundColor: 'background.paper',
          color: 'text.primary',
        },
      }}
    >
      {/* Header */}
      <Stack direction="row" alignItems="center" spacing={1} sx={{ px: 2, py: 1.5, borderBottom: 1, borderColor: 'divider' }}>
        <AssistantIcon color="primary" />
        <Typography variant="h6" sx={{ flexGrow: 1, fontSize: '1.05rem' }}>
          AiCoLo
        </Typography>
        <Chip label="Read-only" size="small" variant="outlined" />
        <Tooltip title="New conversation">
          <span>
            <IconButton onClick={newChat} disabled={items.length === 0} aria-label="New conversation">
              <NewChatIcon />
            </IconButton>
          </span>
        </Tooltip>
        <IconButton onClick={onClose} aria-label="Close AiCoLo">
          <CloseIcon />
        </IconButton>
      </Stack>

      {/* Conversation */}
      <Box ref={scrollRef} sx={{ flex: 1, overflowY: 'auto', px: 2, py: 2, bgcolor: 'grey.50' }}>
        {items.length === 0 && (
          <Box sx={{ mt: 4, textAlign: 'center' }}>
            <AssistantIcon sx={{ fontSize: 40, color: 'primary.light' }} />
            <Typography variant="subtitle1" sx={{ mt: 1 }}>
              Ask about orders, trips, stock, agreements, transport or billing
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
              I can look things up and build reports. I can't change data yet.
            </Typography>
            <Stack spacing={1} alignItems="center">
              {SUGGESTIONS.map((s) => (
                <Chip key={s} label={s} onClick={() => send(s)} variant="outlined" sx={{ maxWidth: '100%' }} />
              ))}
            </Stack>
          </Box>
        )}
        {items.map((it, i) =>
          it.role === 'user' ? (
            <Box key={i} sx={{ display: 'flex', justifyContent: 'flex-end', mb: 1.5 }}>
              <Paper sx={{ px: 1.5, py: 1, maxWidth: '85%', bgcolor: 'primary.main', color: 'primary.contrastText' }}>
                <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                  {it.text}
                </Typography>
              </Paper>
            </Box>
          ) : (
            <Box key={i} sx={{ mb: 2 }}>
              {(it.statuses || []).map((s, j) => (
                <Typography key={j} variant="caption" color="text.secondary" sx={{ display: 'block', fontStyle: 'italic' }}>
                  {s}
                </Typography>
              ))}
              {it.pending && !it.text && !it.error && (
                <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 0.5 }}>
                  <CircularProgress size={14} />
                  <Typography variant="caption" color="text.secondary">
                    Working on it…
                  </Typography>
                </Stack>
              )}
              {it.text && (
                <Paper variant="outlined" sx={{ px: 1.5, py: 0.5, mt: 0.5, fontSize: '0.875rem', '& table': { borderCollapse: 'collapse', fontSize: '0.78rem' }, '& th, & td': { border: '1px solid #e0e0e0', px: 1, py: 0.25 }, '& p': { my: 1 } }}>
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{it.text}</ReactMarkdown>
                </Paper>
              )}
              {(it.tables || []).map((t, j) => (
                <TablePreview key={j} table={t} />
              ))}
              {it.error && (
                <Alert severity="warning" sx={{ mt: 1 }}>
                  {it.error}
                </Alert>
              )}
            </Box>
          )
        )}
      </Box>

      {/* Input */}
      <Stack direction="row" spacing={1} alignItems="flex-end" sx={{ p: 1.5, borderTop: 1, borderColor: 'divider' }}>
        <TextField
          fullWidth
          multiline
          maxRows={5}
          size="small"
          placeholder="Ask a question… (Enter to send, Shift+Enter for a new line)"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              send(input);
            }
          }}
          disabled={running}
        />
        <Button variant="contained" onClick={() => send(input)} disabled={running || !input.trim()} sx={{ minWidth: 0, px: 1.5 }} aria-label="Send">
          {running ? <CircularProgress size={20} color="inherit" /> : <SendIcon />}
        </Button>
      </Stack>
    </Drawer>
  );
};

export default AssistantPanel;
