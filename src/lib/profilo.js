// Mini profili altimetrici: SVG statici generati in build (/profilo/<slug>.svg).
// Asse y con le regole di gara.html; colori e smoothing presi da core-data.js.
import coreData from '../../public/viewer/core-data.js?raw';
import { resolveGpxSlug } from './gare.js';

const { getGradientColor, smoothByDistance } =
  new Function(`${coreData}\nreturn { getGradientColor, smoothByDistance };`)();

const files = (m) => Object.entries(m).map(([path, mod]) => [path.split('/').pop(), mod.default ?? mod]);
const gare = files(import.meta.glob('../../gare-sorgenti/dettagli/*.json', { eager: true })).map(([, g]) => g);
const gpx = new Map(files(import.meta.glob('../../gare-sorgenti/gpx/*-gpx.json', { eager: true }))
  .map(([name, d]) => [name.replace(/-gpx\.json$/, ''), d.gpx_points ?? []]));
const bySlug = new Map(gare.map((g) => [g.slug, g]));

// slug di gara o tappa → { key: traccia, giri }
export const profili = new Map();
for (const voce of [...gare.flatMap((g) => g.tappe ?? []), ...gare.filter((g) => !g.tappe?.length)]) {
  const g = { ...bySlug.get(voce.slug), ...voce };
  const key = resolveGpxSlug(g.gpx_reference || g.slug, bySlug);
  if (gpx.get(key)?.length > 1) profili.set(g.slug, { key, giri: g.giri || 1 });
}

function metri(a, b) {
  const r = Math.PI / 180;
  const h = Math.sin((b.lat - a.lat) * r / 2) ** 2
    + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2;
  return 12742000 * Math.asin(Math.sqrt(h));
}

export function profiloSvg(slug) {
  const { key, giri } = profili.get(slug);
  const raw = gpx.get(key).map((p) => ({ lat: p.lat, lon: p.lon, ele: p.ele || 0 }));
  const pts = [];
  let m = 0, min = Infinity, max = -Infinity;
  for (let giro = 0; giro < giri; giro++) {
    raw.forEach((p, i) => {
      if (i) m += metri(raw[i - 1], p);
      pts.push({ m, ele: p.ele });
      min = Math.min(min, p.ele); max = Math.max(max, p.ele);
    });
  }
  const gain = max - min;
  const bottom = min >= 100 ? 80 : Math.max(0, min * 0.5);
  const yMin = Math.floor((min - bottom) / 50) * 50;
  const yMax = Math.min(
    Math.ceil((yMin + Math.max(gain * 1.5, gain + 300) + bottom + 300) / 50) * 50,
    Math.ceil((max + 300) / 50) * 50);

  const grades = smoothByDistance(pts.map((p, i) => {
    const d = i ? p.m - pts[i - 1].m : 0;
    return d > 0 ? (p.ele - pts[i - 1].ele) / d * 100 : 0;
  }), pts.map((p) => p.m), 50);

  const xy = (p) => `${(2 + 296 * p.m / (m || 1)).toFixed(1)} ${(54 - 52 * (p.ele - yMin) / (yMax - yMin || 1)).toFixed(1)}`;
  const paths = {}; // un path per colore
  let from = 0, sum = 0;
  for (let i = 1; i < pts.length; i++) {
    sum += grades[i];
    if (pts[i].m - pts[from].m >= m / 140 || i === pts.length - 1) {
      const color = getGradientColor(sum / (i - from));
      const mid = pts[Math.floor((from + i) / 2)];
      paths[color] = (paths[color] ?? '') + `M${xy(pts[from])}L${xy(mid)} ${xy(pts[i])}`;
      from = i; sum = 0;
    }
  }
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 56" preserveAspectRatio="none" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    + Object.entries(paths).map(([c, d]) => `<path stroke="${c}" vector-effect="non-scaling-stroke" d="${d}"/>`).join('')
    + '</svg>';
}
