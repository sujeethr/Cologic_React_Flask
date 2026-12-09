/** Trip Board › live map: pickup, drop, the road between them and the truck's GPS trail (device / driver app later; simulated now). */
import React, { useEffect, useRef, useState } from 'react';
import { Alert, Box, Button, LinearProgress, Stack, Typography } from '@mui/material';
import { LocalShipping } from '@mui/icons-material';
import { errMsg, istText, Row, tapi } from './tkit';

type P = { lat: number; lng: number };
const g = () => (window as any).google;

/** Points every ~`step` metres along a path, so the simulated truck moves at an even pace. */
const resample = (path: P[], n: number): P[] => {
  if (path.length < 2) return path;
  const d = (a: P, b: P) => Math.hypot(a.lat - b.lat, (a.lng - b.lng) * Math.cos((a.lat * Math.PI) / 180));
  const seg = path.slice(1).map((p, i) => d(path[i], p));
  const total = seg.reduce((a, b) => a + b, 0) || 1;
  const out: P[] = [];
  for (let k = 0; k <= n; k++) {
    let want = (k / n) * total, i = 0;
    while (i < seg.length - 1 && want > seg[i]) { want -= seg[i]; i++; }
    const f = seg[i] ? Math.min(1, want / seg[i]) : 0;
    out.push({ lat: path[i].lat + (path[i + 1].lat - path[i].lat) * f, lng: path[i].lng + (path[i + 1].lng - path[i].lng) * f });
  }
  return out;
};

/** A place's map point: its saved latitude / longitude, else geocoded from its address or city (approximate, not saved). */
const point = async (G: any, t: Row, end: 'from' | 'to'): Promise<(P & { approx?: boolean }) | null> => {
  if (t[`${end}_lat`] != null && t[`${end}_lng`] != null) return { lat: Number(t[`${end}_lat`]), lng: Number(t[`${end}_lng`]) };
  const geo = new G.maps.Geocoder();
  for (const address of [t[`${end}_address`], t[`${end}_city`] && `${t[`${end}_city`]}, India`].filter(Boolean)) {
    try {
      const r = await geo.geocode({ address, region: 'in' });
      const loc = r.results?.[0]?.geometry?.location;
      if (loc) return { lat: loc.lat(), lng: loc.lng(), approx: true };
    } catch { /* try the next */ }
  }
  return null;
};

const TripMap: React.FC<{ tripId: number; stage: string; onArrived?: () => void }> = ({ tripId, stage, onArrived }) => {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<any>(null);
  const truck = useRef<any>(null);
  const trail = useRef<any>(null);
  const road = useRef<P[]>([]);
  const [info, setInfo] = useState<Row | null>(null);
  const [err, setErr] = useState('');
  const [sim, setSim] = useState<{ i: number; n: number } | null>(null);
  const stop = useRef(false);

  const draw = (pos: Row[]) => {
    const path = pos.map((p) => ({ lat: Number(p.lat), lng: Number(p.lng) }));
    trail.current?.setPath(path);
    if (path.length) {
      truck.current?.setPosition(path[path.length - 1]);
      truck.current?.setVisible(true);
    }
  };

  useEffect(() => {
    let alive = true;
    tapi('get', `/trips/${tripId}/track`).then(async (t: Row) => {
      if (!alive) return;
      setInfo(t);
      const G = g();
      if (!G?.maps) { setErr('Google Maps did not load.'); return; }
      const [a, b] = await Promise.all([point(G, t, 'from'), point(G, t, 'to')]);
      if (!alive) return;
      if (!a || !b) { setErr('The pickup or drop could not be placed on the map: give it an address or map point in Distribution – Warehouses / Stores.'); return; }
      const rough = [a.approx && t.from_name, b.approx && t.to_name].filter(Boolean);
      if (rough.length) setErr(`No map point saved for ${rough.join(' and ')}: shown at an approximate place from the address / city. Set the exact point in Distribution – Warehouses.`);
      const m = new G.maps.Map(box.current, { center: a, zoom: 9, mapTypeControl: false, streetViewControl: false, fullscreenControl: true });
      map.current = m;
      const bounds = new G.maps.LatLngBounds(); bounds.extend(a); bounds.extend(b); m.fitBounds(bounds, 40);
      new G.maps.Marker({ map: m, position: a, label: { text: 'A', color: '#fff' }, title: `Pickup: ${t.from_name}` });
      new G.maps.Marker({ map: m, position: b, label: { text: 'B', color: '#fff' }, title: `Drop: ${t.to_name}` });
      trail.current = new G.maps.Polyline({ map: m, strokeColor: '#16a34a', strokeWeight: 6, strokeOpacity: 0.9, zIndex: 3 });
      truck.current = new G.maps.Marker({
        map: m, visible: false, zIndex: 9, title: 'Truck',
        icon: { path: G.maps.SymbolPath.CIRCLE, scale: 9, fillColor: '#2563eb', fillOpacity: 1, strokeColor: '#fff', strokeWeight: 3 },
      });
      draw(t.positions || []);
      new G.maps.DirectionsService().route({ origin: a, destination: b, travelMode: G.maps.TravelMode.DRIVING }, (res: any, status: string) => {
        const pts: P[] = status === 'OK' ? res.routes[0].overview_path.map((p: any) => ({ lat: p.lat(), lng: p.lng() })) : [a, b];
        road.current = pts;
        new G.maps.Polyline({ map: m, path: pts, strokeColor: '#64748b', strokeWeight: 4, strokeOpacity: 0.6, zIndex: 1,
          icons: status === 'OK' ? [] : [{ icon: { path: 'M 0,-1 0,1', strokeOpacity: 1, scale: 3 }, offset: '0', repeat: '14px' }] });
      });
    }).catch((e) => setErr(errMsg(e)));
    return () => { alive = false; stop.current = true; };
  }, [tripId]); // eslint-disable-line react-hooks/exhaustive-deps

  /** Drive the truck along the road, posting a GPS fix every step (what a GPS device / driver app will send). */
  const simulate = async () => {
    const done = (info?.positions || []).length;
    const pts = resample(road.current.length ? road.current : [], 60);
    if (!pts.length) return;
    stop.current = false;
    const trailPts: Row[] = [...(info?.positions || [])];
    for (let i = Math.min(done, pts.length - 1); i < pts.length && !stop.current; i++) {
      setSim({ i, n: pts.length - 1 });
      const speed = i === 0 || i === pts.length - 1 ? 0 : 38 + Math.round(Math.random() * 22);
      try {
        await tapi('post', `/trips/${tripId}/positions`, { ...pts[i], speed_kmh: speed, source: 'simulated' });
      } catch (e) { setErr(errMsg(e)); break; }
      trailPts.push({ ...pts[i], speed_kmh: speed, at: new Date().toISOString() });
      draw(trailPts);
      map.current?.panTo(pts[i]);
      await new Promise((r) => setTimeout(r, 250));
    }
    setInfo((x) => (x ? { ...x, positions: trailPts } : x));
    setSim(null);
    if (!stop.current) onArrived?.();
  };

  const pos: Row[] = info?.positions || [];
  const last = pos[pos.length - 1];
  return (
    <Box>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
        <LocalShipping color="primary" />
        <Typography variant="overline" sx={{ flex: 1 }}>
          Live location · {info ? `${info.from_name} → ${info.to_name}` : ''}
        </Typography>
        {last && <Typography variant="caption" color="text.secondary">Last fix {istText(last.at)} · {last.speed_kmh ?? 0} km/h · {pos.length} fixes ({last.source})</Typography>}
        {stage === 'Started' && !sim && <Button size="small" variant="outlined" onClick={simulate}>{pos.length ? 'Continue GPS drive (simulated)' : 'Simulate GPS drive'}</Button>}
        {sim && <Button size="small" color="warning" onClick={() => { stop.current = true; }}>Pause</Button>}
      </Stack>
      {sim && <LinearProgress variant="determinate" value={(100 * sim.i) / sim.n} sx={{ mb: 1 }} />}
      {err && <Alert severity="warning" sx={{ mb: 1 }}>{err}</Alert>}
      <Box ref={box} sx={{ height: 360, borderRadius: 1, border: '1px solid', borderColor: 'grey.300', bgcolor: 'grey.100' }} />
      <Typography variant="caption" color="text.secondary">
        A pickup · B drop · grey: the road · green: where the truck has been · blue dot: the truck now. Fixes come from the GPS device or driver app once connected; until then the simulator posts them.
      </Typography>
    </Box>
  );
};

export default TripMap;
