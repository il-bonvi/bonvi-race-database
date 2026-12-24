// Pagina RouteSplitter (solo BRD): tratti automatici, velocità o W/kg, passaggi.
const SUGGERIMENTI_WKG = [4, 5, 6, 7];   // provvisori: in futuro per categoria
const RS_KEY = 'brd-routesplitter-' + new URLSearchParams(location.search).get('gara');
let RS = { avg: null, climbs: null, wkg: '', start: '', add: [], del: [], rows: {} };
try { Object.assign(RS, JSON.parse(localStorage.getItem(RS_KEY))); } catch (e) {}
const rsSave = () => { try { localStorage.setItem(RS_KEY, JSON.stringify(RS)); } catch (e) {} };
const $ = id => document.getElementById(id);
let rsClimbs = [], rsCuts = [];

// Stessi filtri di detectAndDisplayClimbs (core-climbs), senza la sua interfaccia
function rsDetect() {
    const d = CLIMB_PARAMS_DEFAULTS, pts = routeData.points;
    const { sections, climbs } = detectClimbsByProminence(d);
    return climbs.map(c => ({ startIndex: sections[c.startSegment].startIndex, endIndex: sections[c.endSegment].endIndex }))
        .filter(c => {
            const len = pts[c.endIndex].dist - pts[c.startIndex].dist;
            const g = (pts[c.endIndex].ele - pts[c.startIndex].ele) / len * 100;
            return Math.round(g * g * len / 1000) >= d.minDifficulty
                && Math.round(g * 10) / 10 >= d.minAvgGrade && len >= d.minSegments * 50;
        });
}

// Indice del primo punto alla distanza richiesta (metri)
const rsIndex = m => {
    const i = routeData.points.findIndex(p => p.dist >= m);
    return i < 0 ? routeData.points.length - 1 : i;
};
const rsLapLength = () => routeData.points[routeData.points.length - 1].dist / (window._displayLaps || 1);

function rsBuildCuts() {
    const last = routeData.points.length - 1;
    const set = new Set([0, last]);
    rsClimbs.forEach(c => { set.add(c.startIndex); set.add(c.endIndex); });
    for (let l = 1; l < (window._displayLaps || 1); l++) set.add(rsIndex(l * rsLapLength()));
    RS.del.forEach(m => { const i = rsIndex(m); if (i > 0 && i < last) set.delete(i); });
    RS.add.forEach(m => set.add(rsIndex(m)));
    rsCuts = [...set].sort((a, b) => a - b);
}

function rsRows() {
    const pts = routeData.points, p = predictParams();
    let n = 0, s = 0;
    return rsCuts.slice(1).map((b, k) => {
        const a = rsCuts[k], len = pts[b].dist - pts[a].dist;
        let up = 0, down = 0;
        for (let i = a + 1; i <= b; i++) { const d = pts[i].ele - pts[i - 1].ele; if (d > 0) up += d; else down -= d; }
        const ci = rsClimbs.findIndex(c => a >= c.startIndex && b <= c.endIndex), climb = ci >= 0;
        const key = Math.round(pts[a].dist) + '-' + Math.round(pts[b].dist);
        const o = RS.rows[key] || {};
        const mode = climb ? (o.mode || 'wkg') : 'vel';
        const own = mode === 'wkg' ? o.wkg : o.v;
        const val = parseFloat(own || (mode === 'wkg' ? RS.wkg : ''));
        let time = null;
        if (val > 0 && mode === 'vel') time = len / (val / 3.6);
        if (val > 0 && mode === 'wkg') time = predictSegments({ startIndex: a, endIndex: b })
            .reduce((t, x) => t + x.length / predictSpeed(val * p.weight, x.grade, x.ele, p), 0);
        return { a, b, len, up, down, ci, climb, key, mode, own, time, km0: pts[a].dist / 1000, km1: pts[b].dist / 1000,
            grade: len ? (pts[b].ele - pts[a].ele) / len * 100 : 0,
            nome: o.nome || (climb ? 'Salita ' + ++n : 'Tratto ' + ++s) };
    });
}

// Velocità dei tratti senza valore proprio: quella che fa tornare la media totale
function rsFlat(rows) {
    const auto = rows.filter(r => r.mode === 'vel' && r.time === null);
    const len = auto.reduce((t, r) => t + r.len, 0);
    const target = routeData.points[routeData.points.length - 1].dist / (parseFloat($('vel-input').value) / 3.6);
    const fixed = rows.reduce((t, r) => t + (r.time || 0), 0);
    const missing = rows.some(r => r.mode === 'wkg' && r.time === null);
    const speed = !missing && len && target > fixed ? len / (target - fixed) * 3.6 : null;
    if (speed) auto.forEach(r => r.time = r.len / (speed / 3.6));
    return { speed, len, missing, target };
}

const rsClock = sec => {
    if (!RS.start) return '';
    const [h, m] = RS.start.split(':').map(Number);
    const t = Math.round(h * 3600 + m * 60 + sec) % 86400;
    return [t / 3600, t % 3600 / 60].map(x => String(Math.floor(x)).padStart(2, '0')).join(':');
};

function rsRender() {
    if (!routeData) return;
    const pts = routeData.points, rows = rsRows(), flat = rsFlat(rows), laps = window._displayLaps || 1;
    let total = 0, ok = true, lap = 0, html = '', dist = 0, cg = 0, cl = 0;
    rows.forEach(r => {
        const l = Math.floor((r.km0 + r.km1) * 500 / rsLapLength()) + 1;
        if (laps > 1 && l !== lap) html += `<tr class="lap"><th colspan="${RS.start ? 10 : 9}">Giro ${lap = l}</th></tr>`;
        if (r.time === null) ok = false; else total += r.time;
        const calc = r.climb ? `<select data-f="mode"><option value="wkg">W/kg</option><option value="vel"${r.mode === 'vel' ? ' selected' : ''}>Velocità</option></select>` : 'Velocità';
        dist += r.len; cg += r.up; cl += r.down;
        const two = (x, y) => `<td>${x}<small>${y}</small></td>`;
        const power = r.mode === 'wkg'
            ? `<input type="number" step="0.1" min="0" data-f="wkg" value="${r.own || ''}" placeholder="${RS.wkg || 'W/kg'}">${+(r.own || RS.wkg) ? `<small>${Math.round((r.own || RS.wkg) * predictParams().weight)} W</small>` : ''}<div class="rs-chips">${SUGGERIMENTI_WKG.map(w => `<button type="button" data-wkg="${w}"${+(r.own || RS.wkg) === w ? ' class="on"' : ''}>${w}</button>`).join('')}</div>`
            : '—';
        const kmh = r.time ? (r.len / r.time * 3.6).toFixed(1) : '';
        const speed = r.mode === 'vel' ? `<input type="number" step="0.1" min="0" data-f="v" value="${r.own || ''}" placeholder="${flat.speed ? flat.speed.toFixed(1) : 'auto'}">` : (kmh ? kmh + ' km/h' : '—');
        const range = r.climb
            ? `<input type="number" step="0.1" data-f="da" value="${r.km0.toFixed(2)}" aria-label="Inizio salita, km">–<input type="number" step="0.1" data-f="a" value="${r.km1.toFixed(2)}" aria-label="Fine salita, km">`
            : `km ${r.km0.toFixed(1)}–${r.km1.toFixed(1)}`;
        const last = r.b === pts.length - 1;
        const limit = rsClimbs.some(c => c.startIndex === r.b || c.endIndex === r.b);
        html += `<tr data-key="${r.key}" class="${r.climb ? 'climb' : ''}">
<td><input type="text" data-f="nome" value="${r.nome.replace(/[&"<]/g, c => '&#' + c.charCodeAt(0) + ';')}"><small>${range}</small></td>`
            + two((r.len / 1000).toFixed(1) + ' km', (dist / 1000).toFixed(1) + ' km')
            + two(`+${Math.round(r.up)} −${Math.round(r.down)}`, `+${Math.round(cg)} −${Math.round(cl)}`)
            + two(`<b style="color:${getGradientColor(r.grade)}">${r.grade.toFixed(1)}%</b>`, r.climb && r.time ? Math.round((pts[r.b].ele - pts[r.a].ele) / r.time * 3600) + ' m/h' : '')
            + `<td>${calc}</td><td>${power}</td>`
            + two(speed, ok && total ? (dist / total * 3.6).toFixed(1) : '')
            + two(r.time === null ? '—' : predictFormatTime(r.time), ok ? predictFormatTime(total) : '—')
            + `${RS.start ? `<td class="tm">${ok ? rsClock(total) : ''}</td>` : ''}<td class="rs-adj">${last ? '' : [-100, -10, 10, 100].map(d => `<button type="button" data-nudge="${d}">${d > 0 ? '+' + d : '−' + -d}</button>`).join('') + (limit ? '' : '<button type="button" data-del title="Togli il punto">✕</button>')}</td></tr>`;
        r.end = ok ? total : null;
    });
    $('rs-rows').innerHTML = html;
    const km = routeData.points[routeData.points.length - 1].dist / 1000;
    // Con tratti automatici il totale è quello della media scelta, anche senza W/kg
    const tot = flat.len ? flat.target : ok ? total : null;
    let msg = '';
    if (flat.len && flat.missing) msg = 'Inserisci i W/kg di tutte le salite per avere la velocità fuori salita.';
    else if (flat.len && !flat.speed) msg = 'Media non raggiungibile: salite e tratti fissati superano già il tempo totale.';
    else if (flat.speed > 60 || flat.speed < 15) msg = 'La velocità fuori salita è poco realistica: controlla media e W/kg.';
    const up = rows.reduce((t, r) => t + r.up, 0), down = rows.reduce((t, r) => t + r.down, 0);
    const card = (l, v, c) => `<span style="--c:${c}">${l}<b>${v}</b></span>`;
    $('rs-summary').innerHTML = card('Distanza', km.toFixed(1) + ' km', '#2563eb') + card('Dislivello +', Math.round(up) + ' m', '#ea580c')
        + card('Dislivello −', Math.round(down) + ' m', '#0d9488') + card('Tempo totale', tot ? predictFormatTime(tot) : '—', '#7c3aed')
        + card('Media totale', tot ? (km / tot * 3600).toFixed(1) + ' km/h' : '—', '#7c3aed')
        + card('Fuori salita', flat.speed ? flat.speed.toFixed(1) + ' km/h' : '—', '#16181d')
        + (RS.start && tot ? card('Arrivo', rsClock(tot), '#16181d') : '') + (msg ? `<p>${msg}</p>` : '');
    $('rs-foot').innerHTML = `<tr><th>Totale</th><th>${km.toFixed(1)} km</th><th>+${Math.round(up)} −${Math.round(down)}</th><th colspan="4"></th><th>${ok ? predictFormatTime(total) : '—'}</th><th colspan="${RS.start ? 2 : 1}"></th></tr>`;
    $('rs-th-pass').hidden = !RS.start;
    $('rs-restore').hidden = !(RS.add.length || RS.del.length || RS.climbs);
    rsProfile(rows);
}

let rsZoom = null, rsMarkers = null, rsClickTimer = null;
// Stile dell'altimetria di RouteSplitter: area colorata per pendenza, punti numerati, etichette dei tratti
function rsProfile(rows) {
    const box = $('rs-profile'), pts = routeData.points, end = pts[pts.length - 1].dist;
    const TW = Math.max(box.clientWidth || 900, 600), TH = $('rs-stack').classList.contains('rs-side') ? 360 : Math.round(Math.max(290, Math.min(390, TW * .3)));
    const mg = { top: 20, right: 30, bottom: 34, left: 60 }, W = TW - mg.left - mg.right, H = TH - mg.top - mg.bottom;
    box.innerHTML = '';
    const svg = d3.select(box).append('svg').attr('viewBox', `0 0 ${TW} ${TH}`).style('width', '100%').style('display', 'block');
    const d = rsZoom || [0, end];
    const x = d3.scaleLinear(d, [0, W]);
    const lo = routeData.minElevation, hi = routeData.maxElevation;
    const yMin = Math.floor((lo - (lo >= 100 ? 80 : Math.max(0, lo * .5))) / 50) * 50;
    const gain = rows.reduce((t, r) => t + r.up, 0);
    const yMax = Math.min(Math.ceil((yMin + Math.max(gain * 1.5, gain + 300) + 380) / 50) * 50, Math.ceil((hi + 300) / 50) * 50);
    const y = d3.scaleLinear([yMin, Math.max(yMax, hi + 50)], [H, 0]);
    svg.append('clipPath').attr('id', 'rs-clip').append('rect').attr('width', W).attr('height', H);
    const g = svg.append('g').attr('transform', `translate(${mg.left},${mg.top})`);
    g.append('g').attr('class', 'rs-gridlines').call(d3.axisLeft(y).ticks(6).tickSize(-W).tickFormat(''));
    g.append('g').attr('transform', `translate(0,${H})`).call(d3.axisBottom(x).ticks(10).tickFormat(m => (m / 1000).toFixed(1) + ' km'));
    g.append('g').call(d3.axisLeft(y).ticks(6).tickFormat(v => v + ' m'));
    const c = g.append('g').attr('clip-path', 'url(#rs-clip)');
    // passi di circa 1.5 px, ciascuno col colore della sua pendenza
    let p = rsIndex(d[0]);
    const stop = rsIndex(d[1]);
    while (p < stop) {
        let q = p + 1;
        while (q < stop && x(pts[q].dist) - x(pts[p].dist) < 1.5) q++;
        const a = pts[p], b = pts[q], color = getGradientColor((b.ele - a.ele) / ((b.dist - a.dist) || 1) * 100);
        c.append('path').attr('d', `M${x(a.dist)},${H}L${x(a.dist)},${y(a.ele)}L${x(b.dist) + .4},${y(b.ele)}L${x(b.dist) + .4},${H}Z`).attr('fill', color).attr('opacity', .7);
        c.append('line').attr('x1', x(a.dist)).attr('y1', y(a.ele)).attr('x2', x(b.dist)).attr('y2', y(b.ele)).attr('stroke', color).attr('stroke-width', 1.5);
        p = q;
    }
    rsCuts.forEach((i, n) => {
        const fixed = n === 0 || n === rsCuts.length - 1, color = fixed ? '#3b82f6' : '#fc5200', px = x(pts[i].dist);
        c.append('line').attr('x1', px).attr('x2', px).attr('y1', 0).attr('y2', H).attr('stroke', color).attr('stroke-dasharray', '4,3');
        const m = g.append('g').attr('transform', `translate(${px},0)`).attr('display', px < 0 || px > W ? 'none' : null);
        m.append('circle').attr('cy', 0).attr('r', 9).attr('fill', color).attr('stroke', '#fff').attr('stroke-width', 2);
        m.append('text').attr('y', 4).attr('text-anchor', 'middle').attr('font-size', 10).attr('font-weight', 700).style('fill', '#fff').text(n + 1);
    });
    rows.forEach(r => {
        const x0 = x(pts[r.a].dist), x1 = x(pts[r.b].dist), mid = (x0 + x1) / 2;
        if (x1 - x0 < 64 || mid < 0 || mid > W) return;
        const lg = c.append('g').attr('transform', `translate(${mid},26)`);
        [r.nome, (r.len / 1000).toFixed(1) + ' km', `+${Math.round(r.up)} m · ${r.grade.toFixed(1)}%`,
            r.time ? predictFormatTime(r.time) : '', r.time ? (r.len / r.time * 3.6).toFixed(1) + ' km/h' : ''].forEach((t, k) =>
            lg.append('text').attr('text-anchor', 'middle').attr('y', k ? 1 + k * 11 : 0).attr('font-size', k ? 9.5 : 12)
                .attr('font-weight', k ? 600 : 800).style('fill', k ? '#64748b' : '#334155').text(t));
    });
    const sel = c.append('rect').attr('height', H).attr('fill', 'rgba(252,82,0,.15)').attr('stroke', '#fc5200');
    const cross = g.append('line').attr('y2', H).attr('stroke', '#555').attr('stroke-dasharray', '4,3').attr('opacity', 0);
    const dot = g.append('circle').attr('r', 5).attr('fill', '#fc5200').attr('stroke', '#fff').attr('stroke-width', 2).attr('opacity', 0);
    const hit = g.append('rect').attr('width', W).attr('height', H).attr('fill', 'transparent').style('cursor', 'crosshair');
    const at = ev => Math.max(d[0], Math.min(d[1], x.invert(d3.pointer(ev, g.node())[0])));
    const tip = $('rs-tip');
    let from = null;
    const off = () => { from = null; cross.attr('opacity', 0); dot.attr('opacity', 0); sel.attr('width', 0); tip.hidden = true; };
    svg.on('pointerdown', ev => { from = at(ev); })
        .on('pointerleave', off)
        .on('pointermove', ev => {
            const m = at(ev), i = rsIndex(m), j = rsIndex(m + 100);
            cross.attr('x1', x(m)).attr('x2', x(m)).attr('opacity', 1);
            dot.attr('cx', x(m)).attr('cy', y(pts[i].ele)).attr('opacity', 1);
            let text;
            if (from !== null && Math.abs(x(m) - x(from)) > 6) {
                const a = rsIndex(Math.min(m, from)), b = rsIndex(Math.max(m, from)), len = pts[b].dist - pts[a].dist;
                sel.attr('x', x(pts[a].dist)).attr('width', x(pts[b].dist) - x(pts[a].dist));
                text = `Selezione ${(len / 1000).toFixed(2)} km\nPendenza ${(len ? (pts[b].ele - pts[a].ele) / len * 100 : 0).toFixed(1)}%`;
            } else {
                const r = rows.find(o => m <= pts[o.b].dist);
                const sec = r && r.end !== null ? r.end - r.time * (pts[r.b].dist - m) / (r.len || 1) : null;
                text = `km ${(m / 1000).toFixed(2)}\n${Math.round(pts[i].ele)} m · ${(j > i ? (pts[j].ele - pts[i].ele) / (pts[j].dist - pts[i].dist) * 100 : 0).toFixed(1)}%`
                    + (sec === null ? '' : `\n${predictFormatTime(sec)}${RS.start ? ' · ore ' + rsClock(sec) : ''}`);
            }
            tip.textContent = text;
            tip.hidden = false;
            tip.style.left = Math.min(ev.clientX + 14, window.innerWidth - 160) + 'px';
            tip.style.top = ev.clientY + 14 + 'px';
        })
        .on('pointerup', ev => {
            if (from === null) return;
            const m = at(ev), a = from;
            off();
            if (Math.abs(x(m) - x(a)) > 6) { rsZoom = [Math.min(a, m), Math.max(a, m)]; return rsRender(); }
            const near = rsCuts.slice(1, -1).find(i => Math.abs(x(pts[i].dist) - x(m)) < 9);
            // attesa breve: se arriva un doppio clic i punti non si toccano
            if (rsClickTimer) return;
            rsClickTimer = setTimeout(() => {
                rsClickTimer = null;
                if (near === undefined) rsAddPoint(m); else rsDelPoint(pts[near].dist);
                rsBuildCuts(); rsSave(); rsRender();
            }, 280);
        });
    box.ondblclick = () => { clearTimeout(rsClickTimer); rsClickTimer = null; rsZoom = null; rsRender(); };
    $('rs-unzoom').hidden = !rsZoom;
    if (rsMarkers) rsMarkers.remove();
    rsMarkers = L.layerGroup(rsCuts.slice(1, -1).map((i, n) => L.marker([pts[i].lat, pts[i].lon], {
        icon: L.divIcon({ className: 'rs-pin', html: String(n + 2), iconSize: [18, 18] }), interactive: false
    }))).addTo(map);
}

// Sposta il punto di fine di una riga di `delta` metri
function rsNudge(key, delta) {
    const pts = routeData.points, rows = rsRows(), k = rows.findIndex(r => r.key === key), r = rows[k];
    const i = rsIndex(pts[r.b].dist + delta);
    const lo = r.a, hi = rows[k + 1].b;
    const n = i === r.b ? r.b + Math.sign(delta) : i;
    if (n <= lo || n >= hi) return;
    if (rsClimbs.some(c => c.startIndex === r.b || c.endIndex === r.b)) {
        rsClimbs.forEach(c => { if (c.startIndex === r.b) c.startIndex = n; if (c.endIndex === r.b) c.endIndex = n; });
        RS.climbs = rsClimbs.map(c => [pts[c.startIndex].dist, pts[c.endIndex].dist]);
    } else {
        rsDelPoint(pts[r.b].dist);
        rsAddPoint(pts[n].dist);
    }
    rsBuildCuts();
    rsRows().forEach((o, j) => { if (rows[j] && RS.rows[rows[j].key]) RS.rows[o.key] = RS.rows[rows[j].key]; });
    rsSave(); rsRender();
}

function rsAddPoint(m) {
    RS.del = RS.del.filter(v => rsIndex(v) !== rsIndex(m));
    RS.add.push(m);
}
function rsDelPoint(m) {
    RS.add = RS.add.filter(v => rsIndex(v) !== rsIndex(m));
    RS.del.push(m);
}

// Chiamata da initMap (core-map) quando percorso e mappa sono pronti
detectAndDisplayClimbs = function () {
    rsClimbs = RS.climbs ? RS.climbs.map(([m0, m1]) => ({ startIndex: rsIndex(m0), endIndex: rsIndex(m1) })) : rsDetect();
    if (RS.avg) $('vel-input').value = RS.avg;
    rsBuildCuts();
    rsRender();
};

$('rs-start').value = RS.start;
$('rs-wkg').value = RS.wkg;
$('rs-start').oninput = e => { RS.start = e.target.value; rsSave(); rsRender(); };
$('rs-wkg').onchange = e => { RS.wkg = e.target.value; rsSave(); rsRender(); };
$('vel-input').onchange = e => { RS.avg = e.target.value; rsSave(); rsRender(); };
SUGGERIMENTI_WKG.forEach(w => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = w;
    b.onclick = () => { $('rs-wkg').value = RS.wkg = String(w); rsSave(); rsRender(); };
    $('rs-hints').appendChild(b);
});
$('rs-reset').onclick = () => { RS.add = []; RS.del = []; RS.climbs = null; rsClimbs = rsDetect(); rsBuildCuts(); rsSave(); rsRender(); };
$('rs-rows').onclick = e => {
    if (e.target.dataset.nudge) return rsNudge(e.target.closest('tr').dataset.key, +e.target.dataset.nudge);
    if ('del' in e.target.dataset) {
        const r = rsRows().find(r => r.key === e.target.closest('tr').dataset.key);
        rsDelPoint(routeData.points[r.b].dist);
        rsBuildCuts(); rsSave(); return rsRender();
    }
    const w = e.target.dataset.wkg;
    if (!w) return;
    const key = e.target.closest('tr').dataset.key;
    (RS.rows[key] = RS.rows[key] || {}).wkg = w;
    rsSave(); rsRender();
};
$('rs-rows').onchange = e => {
    const key = e.target.closest('tr').dataset.key, f = e.target.dataset.f;
    if (f === 'da' || f === 'a') return rsMoveClimb(key, f, parseFloat(e.target.value) * 1000);
    (RS.rows[key] = RS.rows[key] || {})[f] = e.target.value;
    rsSave(); rsRender();
};
window.addEventListener('resize', () => rsRender());

// Sposta inizio o fine della salita che contiene la riga
function rsMoveClimb(key, f, m) {
    const pts = routeData.points;
    const row = rsRows().find(r => r.key === key), c = rsClimbs[row.ci];
    const i = rsIndex(m), start = f === 'da' ? i : c.startIndex, end = f === 'a' ? i : c.endIndex;
    const overlap = rsClimbs.some(o => o !== c && start < o.endIndex && end > o.startIndex);
    if (!(m >= 0) || start >= end || overlap) return rsRender();
    c.startIndex = start; c.endIndex = end;
    RS.climbs = rsClimbs.map(x => [pts[x.startIndex].dist, pts[x.endIndex].dist]);
    rsBuildCuts();
    // la riga cambia chiave: si porta dietro nome e valori
    const moved = rsRows().find(r => f === 'da' ? r.b === row.b : r.a === row.a);
    if (moved && RS.rows[key]) RS.rows[moved.key] = RS.rows[key];
    rsSave(); rsRender();
}

// Ingranaggio: parametri del calcolo in salita (gli stessi del dettaglio salita)
const RS_FIELDS = [['weight', 'Peso', 'kg', 40, 110, 1], ...PREDICT_FIELDS];
function rsFillParams() {
    const p = predictParams();
    $('rs-params').innerHTML = RS_FIELDS.map(([k, label, unit, min, max, step]) =>
        `<label>${label} <input type="number" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${p[k]}"> ${unit}</label>`).join('')
        + '<button type="button">Valori iniziali</button>';
}
rsFillParams();
$('rs-params').onchange = e => {
    const v = parseFloat(e.target.value), k = e.target.dataset.k;
    if (Number.isFinite(v) && (k !== 'weight' || v > 0)) _predictSaved[k] = v;
    predictSave(); rsRender();
};
$('rs-params').onclick = e => {
    if (e.target.tagName !== 'BUTTON') return;
    RS_FIELDS.forEach(([k]) => delete _predictSaved[k]);
    predictSave(); rsFillParams(); rsRender();
};
$('rs-gear').onclick = () => {
    $('rs-params').hidden = !$('rs-params').hidden;
    $('rs-gear').setAttribute('aria-expanded', !$('rs-params').hidden);
};
$('rs-unzoom').onclick = () => { rsZoom = null; rsRender(); };

// Altimetria e planimetria su una riga o su due, con spostamento animato (FLIP)
const RS_SIDE_KEY = 'brd-routesplitter-affiancati';
function rsSetSide(side, animate) {
    const panels = [...$('rs-stack').children];
    const before = panels.map(el => el.getBoundingClientRect());
    $('rs-stack').classList.toggle('rs-side', side);
    const label = side ? 'Rimetti su due righe' : 'Sposta sulla stessa riga';
    $('rs-move').title = label;
    $('rs-move').setAttribute('aria-label', label);
    $('rs-move').setAttribute('aria-pressed', side);
    if (map) map.invalidateSize();
    rsRender();
    if (!animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    panels.forEach((el, i) => {
        const a = before[i], b = el.getBoundingClientRect();
        el.animate([{ transformOrigin: '0 0', transform: `translate(${a.left - b.left}px, ${a.top - b.top}px) scale(${a.width / b.width}, ${a.height / b.height})` },
            { transformOrigin: '0 0', transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.2,.8,.2,1)' });
    });
}
try { if (localStorage.getItem(RS_SIDE_KEY) === '1') rsSetSide(true); } catch (e) {}
$('rs-move').onclick = () => {
    const side = !$('rs-stack').classList.contains('rs-side');
    try { localStorage.setItem(RS_SIDE_KEY, side ? '1' : '0'); } catch (e) {}
    rsSetSide(side, true);
};
$('rs-restore').onclick = () => $('rs-reset').onclick();
