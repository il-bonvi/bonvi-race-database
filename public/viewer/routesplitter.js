// Pagina RouteSplitter (solo BRD): tratti automatici, velocità o W/kg, passaggi.
const SUGGERIMENTI_WKG = [4, 5, 6, 7];   // provvisori: in futuro per categoria
const RS_MIN_GRADE = 4;                 // % media minima per usare i W/kg nei settori custom
const RS_KEY = 'brd-routesplitter-' + new URLSearchParams(location.search).get('gara');
let RS = { avg: null, climbs: null, wkg: '', start: '', add: [], del: [], rows: {}, det: {} };
try { Object.assign(RS, JSON.parse(localStorage.getItem(RS_KEY))); } catch (e) {}
const rsSave = () => { try { localStorage.setItem(RS_KEY, JSON.stringify(RS)); } catch (e) {} };
const $ = id => document.getElementById(id);
let rsClimbs = [], rsCuts = [], rsAuto = [];   // rsAuto: salite come rilevate

// Stessi filtri di detectAndDisplayClimbs (core-climbs), senza la sua interfaccia
function rsDetect() {
    const d = { ...CLIMB_PARAMS_DEFAULTS, ...RS.det }, pts = routeData.points;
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
        const grade = len ? (pts[b].ele - pts[a].ele) / len * 100 : 0;
        // Salite rilevate intatte: sempre. Settori custom: solo dalla pendenza minima in su
        const canW = rsAuto.some(c => c.startIndex === a && c.endIndex === b) || Math.round(grade * 10) / 10 >= RS_MIN_GRADE;
        const mode = canW ? (o.mode || (climb ? 'wkg' : 'vel')) : 'vel';
        const own = mode === 'wkg' ? o.wkg : o.v;
        const val = parseFloat(own || (mode === 'wkg' ? RS.wkg : ''));
        let time = null;
        if (val > 0 && mode === 'vel') time = len / (val / 3.6);
        if (val > 0 && mode === 'wkg') time = predictSegments({ startIndex: a, endIndex: b })
            .reduce((t, x) => t + x.length / predictSpeed(val * p.weight, x.grade, x.ele, p), 0);
        return { a, b, len, up, down, ci, climb, canW, grade, key, mode, own, time, km0: pts[a].dist / 1000, km1: pts[b].dist / 1000,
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
    rows.forEach((r, k) => {
        const l = Math.floor((r.km0 + r.km1) * 500 / rsLapLength()) + 1;
        if (laps > 1 && l !== lap) html += `<tr class="lap"><th colspan="${RS.start ? 9 : 8}">Giro ${lap = l}</th></tr>`;
        const pass = ok ? rsClock(total) : '';   // ora di inizio tratto
        if (r.time === null) ok = false; else total += r.time;
        const calc = r.canW ? `<select data-f="mode"><option value="wkg">W/kg</option><option value="vel"${r.mode === 'vel' ? ' selected' : ''}>Velocità</option></select>` : 'Velocità';
        dist += r.len; cg += r.up; cl += r.down;
        const two = (x, y) => `<td>${x}<small>${y}</small></td>`;
        const power = r.mode === 'wkg'
            ? `<input type="number" step="0.5" data-f="wkg" value="${r.own || RS.wkg}" placeholder="W/kg"${r.own ? '' : ' class="inherit"'}>${+(r.own || RS.wkg) ? `<small>${Math.round((r.own || RS.wkg) * predictParams().weight)} W</small>` : ''}`
            : '—';
        const kmh = r.time ? (r.len / r.time * 3.6).toFixed(1) : '';
        const speed = r.mode === 'vel' ? `<input type="number" step="0.1" min="0" data-f="v" value="${r.own || ''}" placeholder="${flat.speed ? flat.speed.toFixed(1) : 'auto'}">` : (kmh ? kmh + ' km/h' : '—');
        const km = (f, v, fixed, label) => fixed ? v.toFixed(2)
            : `<input type="number" step="0.1" min="0" data-f="${f}" value="${v.toFixed(2)}" aria-label="${label}, km">`;
        const range = `km ${km('da', r.km0, !r.a, 'Inizio')} – ${km('a', r.km1, r.b === pts.length - 1, 'Fine')}`;
        html += `<tr data-key="${r.key}" class="${r.climb ? 'climb' : ''}">
<td><input type="text" data-f="nome" value="${r.nome.replace(/[&"<]/g, c => '&#' + c.charCodeAt(0) + ';')}"> <span class="rs-pts">${k + 1} → ${k + 2}</span><small>${range}</small></td>`
            + two((r.len / 1000).toFixed(1) + ' km', (dist / 1000).toFixed(1) + ' km')
            + two(`+${Math.round(r.up)} −${Math.round(r.down)}`, `+${Math.round(cg)} −${Math.round(cl)}`)
            + two(`<b style="color:${getGradientColor(r.grade)}">${r.grade.toFixed(1)}%</b>`, r.canW && r.time ? Math.round((pts[r.b].ele - pts[r.a].ele) / r.time * 3600) + ' m/h' : '')
            + `<td>${calc}</td><td>${power}</td>`
            + two(speed, ok && total ? (dist / total * 3.6).toFixed(1) : '')
            + two(r.time === null ? '—' : predictFormatTime(r.time), ok ? predictFormatTime(total) : '—')
            + `${RS.start ? `<td class="tm">${pass}</td>` : ''}</tr>`;
        r.end = ok ? total : null;
    });
    const active = document.activeElement, field = active && active.closest('#rs-rows') && active.dataset.f;
    const rowN = field && active.closest('tr').sectionRowIndex;
    $('rs-rows').innerHTML = html;
    if (field) $('rs-rows').rows[rowN]?.querySelector(`[data-f="${field}"]`)?.focus({ preventScroll: true });
    const km = routeData.points[routeData.points.length - 1].dist / 1000;
    // Con tratti automatici il totale è quello della media scelta, anche senza W/kg
    const tot = flat.len ? flat.target : ok ? total : null;
    let msg = '';
    if (flat.len && flat.missing) msg = 'Inserisci i W/kg di tutti i tratti calcolati a W/kg per avere la velocità degli altri.';
    else if (flat.len && !flat.speed) msg = 'Media non raggiungibile: salite e tratti fissati superano già il tempo totale.';
    else if (flat.speed > 60 || flat.speed < 15) msg = 'La velocità fuori salita è poco realistica: controlla media e W/kg.';
    const up = rows.reduce((t, r) => t + r.up, 0), down = rows.reduce((t, r) => t + r.down, 0);
    const card = (l, v, c) => `<span style="--c:${c}">${l}<b>${v}</b></span>`;
    $('rs-summary').innerHTML = card('Distanza', km.toFixed(1) + ' km', '#2563eb') + card('Dislivello +', Math.round(up) + ' m', '#ea580c')
        + card('Dislivello −', Math.round(down) + ' m', '#0d9488') + card('Tempo totale', tot ? predictFormatTime(tot) : '—', '#7c3aed')
        + card('Media totale', tot ? (km / tot * 3600).toFixed(1) + ' km/h' : '—', '#7c3aed')
        + card('Fuori salita', flat.speed ? flat.speed.toFixed(1) + ' km/h' : '—', '#16181d')
        + (RS.start && tot ? card('Arrivo', rsClock(tot), '#16181d') : '') + (msg ? `<p>${msg}</p>` : '');
    $('rs-foot').innerHTML = `<tr><th>Totale</th><th>${km.toFixed(1)} km</th><th>+${Math.round(up)} −${Math.round(down)}</th><th colspan="3"></th><th>${tot ? (km / tot * 3600).toFixed(1) + ' km/h' : '—'}</th><th>${ok ? predictFormatTime(total) : '—'}</th>${RS.start ? `<th class="tm">${ok ? rsClock(total) : ''}</th>` : ''}</tr>`;
    $('rs-th-pass').hidden = !RS.start;
    $('rs-reset').hidden = !(RS.add.length || RS.del.length || RS.climbs);
    $('rs-info').textContent = '';
    rsProfile(rows);
    rsScrollHint();
}

// Sfumatura finché ci sono colonne a destra; ombra sulla prima colonna quando si scorre
function rsScrollHint() {
    const s = $('rs-scroll'), w = $('rs-tablewrap').classList;
    w.toggle('more', s.scrollWidth - s.clientWidth - s.scrollLeft > 2);
    w.toggle('scrolled', s.scrollLeft > 2);
}

let rsZoom = null, rsZoomShown = null, rsMarkers = null, rsClickTimer = null, rsSel = null;
// Punto sulla mappa che segue il cursore dell'altimetria
const rsHover = L.circleMarker([0, 0], { radius: 7, color: '#fff', weight: 2, fillColor: '#fc5200', fillOpacity: 1, interactive: false });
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
        m.append('circle').attr('cy', 0).attr('r', i === rsSel ? 12 : 9).attr('fill', color).attr('stroke', i === rsSel ? '#16181d' : '#fff').attr('stroke-width', i === rsSel ? 3 : 2);
        m.append('text').attr('y', 4).attr('text-anchor', 'middle').attr('font-size', 10).attr('font-weight', 700).style('fill', '#fff').text(n + 1);
    });
    const narrow = r => x(pts[r.b].dist) - x(pts[r.a].dist) < (r.canW ? 30 : 64);   // le salite (W/kg) mostrano i valori anche se strette
    const label = (r, parent, mid, top) => {
        const lg = parent.append('g').attr('transform', `translate(${mid},${top})`);
        [r.nome, (r.len / 1000).toFixed(1) + ' km', `+${Math.round(r.up)} m · ${r.grade.toFixed(1)}%`,
            r.time ? predictFormatTime(r.time) : '', r.time ? (r.len / r.time * 3.6).toFixed(1) + ' km/h' : ''].forEach((t, k) =>
            lg.append('text').attr('text-anchor', 'middle').attr('y', k ? 1 + k * 11 : 0).attr('font-size', k ? 9.5 : 12)
                .attr('font-weight', k ? 600 : 800).style('fill', k ? '#64748b' : '#334155')
                .attr('stroke', '#fff').attr('stroke-width', 3).attr('paint-order', 'stroke').text(t));
        return lg;
    };
    rows.forEach(r => {
        const mid = (x(pts[r.a].dist) + x(pts[r.b].dist)) / 2;
        if (!narrow(r) && mid >= 0 && mid <= W) label(r, c, mid, 26);
    });
    const sel = c.append('rect').attr('height', H).attr('fill', 'rgba(252,82,0,.15)').attr('stroke', '#fc5200');
    const cross = g.append('line').attr('y2', H).attr('stroke', '#555').attr('stroke-dasharray', '4,3').attr('opacity', 0);
    const dot = g.append('circle').attr('r', 5).attr('fill', '#fc5200').attr('stroke', '#fff').attr('stroke-width', 2).attr('opacity', 0);
    const peek = g.append('g').attr('pointer-events', 'none');   // valori di un tratto stretto sotto il cursore
    const hit = g.append('rect').attr('width', W).attr('height', H).attr('fill', 'transparent').style('cursor', 'crosshair');
    const at = ev => Math.max(d[0], Math.min(d[1], x.invert(d3.pointer(ev, g.node())[0])));
    const tip = $('rs-tip');
    let from = null;
    rsScale = { x, d, node: g.node() };
    const near = m => rsCuts.slice(1, -1).find(i => Math.abs(x(pts[i].dist) - x(m)) < 9);
    const off = () => { from = null; peek.html(''); rsHover.remove(); cross.attr('opacity', 0); dot.attr('opacity', 0); sel.attr('width', 0); tip.hidden = true; };
    svg.on('pointerdown', ev => {
            const m = at(ev), point = near(m);
            if (point === undefined) { from = m; return; }
            ev.preventDefault();
            off();
            rsStartDrag(point, ev);
        })
        .on('pointerleave', () => { if (!rsDragging) off(); })
        .on('pointermove', ev => {
            if (rsDragging) return;
            const m = at(ev), i = rsIndex(m), j = rsIndex(m + 100);
            cross.attr('x1', x(m)).attr('x2', x(m)).attr('opacity', 1);
            dot.attr('cx', x(m)).attr('cy', y(pts[i].ele)).attr('opacity', 1);
            rsHover.setLatLng([pts[i].lat, pts[i].lon]).addTo(map);
            hit.style('cursor', near(m) === undefined ? 'crosshair' : 'ew-resize');
            const dragged = from !== null && Math.abs(x(m) - x(from)) > 6;
            let text;
            peek.html('');
            if (dragged) {
                const a = rsIndex(Math.min(m, from)), b = rsIndex(Math.max(m, from)), len = pts[b].dist - pts[a].dist;
                sel.attr('x', x(pts[a].dist)).attr('width', x(pts[b].dist) - x(pts[a].dist));
                text = `Selezione ${(len / 1000).toFixed(2)} km\nPendenza ${(len ? (pts[b].ele - pts[a].ele) / len * 100 : 0).toFixed(1)}%`;
            } else {
                const r = rows.find(o => m <= pts[o.b].dist);
                if (r && narrow(r)) {
                    const lg = label(r, peek, 0, 34), b = lg.node().getBBox(), half = b.width / 2 + 8;
                    lg.insert('rect', 'text').attr('x', b.x - 8).attr('y', b.y - 5).attr('width', b.width + 16).attr('height', b.height + 10)
                        .attr('rx', 6).attr('fill', '#fff').attr('stroke', '#fc5200').attr('stroke-width', 1.5);
                    const mid = (x(pts[r.a].dist) + x(pts[r.b].dist)) / 2;
                    lg.attr('transform', `translate(${Math.max(half, Math.min(W - half, mid))},34)`);
                }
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
            const m = at(ev), a = from, dragged = Math.abs(x(m) - x(a)) > 6;
            off();
            if (dragged) { rsZoom = [Math.min(a, m), Math.max(a, m)]; return rsRender(); }
            // con un punto selezionato, il clic nel vuoto lo deseleziona soltanto
            if (rsSel !== null) { rsSel = null; return rsRender(); }
            // attesa breve: se arriva un doppio clic non si aggiunge nulla
            if (rsClickTimer) return;
            rsClickTimer = setTimeout(() => {
                rsClickTimer = null;
                rsAddPoint(m);
                rsBuildCuts(); rsSave(); rsRender();
            }, 280);
        });
    box.ondblclick = () => { clearTimeout(rsClickTimer); rsClickTimer = null; rsZoom = null; rsRender(); };
    $('rs-unzoom').hidden = !rsZoom;
    const selN = rsCuts.indexOf(rsSel);
    if (selN < 1) rsSel = null;
    $('rs-del').hidden = rsSel === null;
    $('rs-del').textContent = `Elimina il punto ${selN + 1}`;
    // La mappa segue lo zoom dell'altimetria, solo quando cambia
    if (rsZoom !== rsZoomShown) {
        rsZoomShown = rsZoom;
        const part = pts.slice(rsIndex(d[0]), rsIndex(d[1]) + 1);
        map.fitBounds(part.map(q => [q.lat, q.lon]), { padding: [30, 30] });
    }
    if (rsMarkers) rsMarkers.remove();
    rsMarkers = L.layerGroup(rsCuts.slice(1, -1).map((i, n) => L.marker([pts[i].lat, pts[i].lon], {
        icon: L.divIcon({ className: 'rs-pin', html: String(n + 2), iconSize: [18, 18] }), interactive: false
    }))).addTo(map);
    if (rsZoom) [['Inizio', d[0], '#3b82f6'], ['Fine', d[1], '#8b5cf6']].forEach(([label, m, color]) => {
        const q = pts[rsIndex(m)];
        L.marker([q.lat, q.lon], { zIndexOffset: 1000, icon: L.divIcon({ className: '', iconSize: [12, 12], iconAnchor: [6, 6],
            html: `<div style="width:12px;height:12px;background:${color};border:2px solid #fff;border-radius:50%;box-shadow:0 1px 4px rgba(0,0,0,0.5)"></div>` }) })
            .bindTooltip(`${label} selezione: ${(m / 1000).toFixed(2)} km`).addTo(rsMarkers);
    });
}

// Trascinamento di un punto: a ogni fotogramma si riparte dallo stato iniziale e si applica lo spostamento,
// così il risultato è lo stesso di un unico spostamento. Gli eventi sono su window perché il profilo si ridisegna.
let rsScale = null, rsDragging = false;
function rsStartDrag(i, ev) {
    const start = ev.clientX, snap = JSON.stringify([RS, rsClimbs, rsSel]), tip = $('rs-tip');
    let last = ev, moved = false, frame = 0;
    const apply = () => {
        frame = 0;
        [RS, rsClimbs, rsSel] = JSON.parse(snap);
        rsBuildCuts();
        const pts = routeData.points, k = rsCuts.indexOf(i), { x, d, node } = rsScale;
        const m = Math.max(d[0], Math.min(d[1], x.invert(d3.pointer(last, node)[0])));
        // il punto si ferma contro quelli vicini
        const n = Math.max(rsCuts[k - 1] + 1, Math.min(rsCuts[k + 1] - 1, rsIndex(m)));
        rsSel = i;
        rsMovePoint(i, pts[n].dist);
        rsHover.setLatLng([pts[n].lat, pts[n].lon]).addTo(map);
        tip.textContent = `Sposta il punto ${k + 1}\nkm ${(pts[n].dist / 1000).toFixed(2)}`;
        tip.hidden = false;
        tip.style.left = Math.min(last.clientX + 14, window.innerWidth - 160) + 'px';
        tip.style.top = last.clientY + 14 + 'px';
    };
    const move = e => {
        last = e;
        if (Math.abs(e.clientX - start) > 6) moved = true;
        if (moved && !frame) frame = requestAnimationFrame(apply);
    };
    const end = e => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', end);
        window.removeEventListener('pointercancel', end);
        cancelAnimationFrame(frame);
        rsDragging = false;
        document.body.classList.remove('rs-dragging');
        if (moved) {
            if (e.type === 'pointerup') { last = e; apply(); }
        } else if (e.type === 'pointerup') {
            rsSel = rsSel === i ? null : i;
            rsRender();
        }
        tip.hidden = true;
        rsHover.remove();
    };
    rsDragging = true;
    document.body.classList.add('rs-dragging');
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', end);
}

// Sposta il punto di indice `i` alla distanza `m`, senza superare i punti vicini
function rsMovePoint(i, m) {
    const pts = routeData.points, rows = rsRows(), k = rows.findIndex(r => r.b === i);
    const prev = rows[k], next = rows[k + 1], n = rsIndex(m);
    if (!next || !(m >= 0) || n <= prev.a || n >= next.b) {
        rsRender();
        $('rs-info').textContent = 'Un punto non può superare quelli vicini: elimina prima il punto di mezzo.';
        return;
    }
    if (n === i) return rsRender();
    RS.del = RS.del.filter(v => rsIndex(v) !== n);
    if (rsClimbs.some(c => c.startIndex === i || c.endIndex === i)) {
        rsClimbs.forEach(c => { if (c.startIndex === i) c.startIndex = n; if (c.endIndex === i) c.endIndex = n; });
        RS.climbs = rsClimbs.map(c => [pts[c.startIndex].dist, pts[c.endIndex].dist]);
    } else {
        rsDelPoint(pts[i].dist);
        rsAddPoint(pts[n].dist);
    }
    rsBuildCuts();
    if (rsSel === i) rsSel = n;
    // i due tratti ai lati cambiano chiave: si portano dietro nome e valori
    const moved = rsRows();
    [[prev, moved.find(o => o.a === prev.a)], [next, moved.find(o => o.b === next.b)]]
        .forEach(([old, now]) => { if (now && RS.rows[old.key]) RS.rows[now.key] = RS.rows[old.key]; });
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
    rsAuto = rsDetect();
    rsClimbs = RS.climbs ? RS.climbs.map(([m0, m1]) => ({ startIndex: rsIndex(m0), endIndex: rsIndex(m1) })) : rsAuto.map(c => ({ ...c }));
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
$('rs-reset').onclick = () => { rsSel = null; RS.add = []; RS.del = []; RS.climbs = null; rsClimbs = rsAuto.map(c => ({ ...c })); rsBuildCuts(); rsSave(); rsRender(); };
$('rs-del').onclick = () => {
    if (rsSel === null) return;
    rsDelPoint(routeData.points[rsSel].dist);
    rsSel = null;
    rsBuildCuts(); rsSave(); rsRender();
};
window.addEventListener('keydown', e => {
    if ((e.key === 'Delete' || e.key === 'Backspace') && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) $('rs-del').onclick();
});
$('rs-rows').onchange = e => {
    const key = e.target.closest('tr').dataset.key, f = e.target.dataset.f;
    if (f === 'da' || f === 'a') {
        const row = rsRows().find(r => r.key === key);
        return rsMovePoint(f === 'da' ? row.a : row.b, parseFloat(e.target.value) * 1000);
    }
    (RS.rows[key] = RS.rows[key] || {})[f] = e.target.value;
    rsSave(); rsRender();
};
window.addEventListener('resize', () => rsRender());
$('rs-scroll').addEventListener('scroll', rsScrollHint, { passive: true });

// Ingranaggio: parametri del calcolo in salita (gli stessi del dettaglio salita)
// Etichette e unità diverse da quelle del dettaglio salita (core-predict è condiviso, non si tocca)
const RS_NOMI = { crr: ['Crr', ''], loss: ['Drivetrain loss', '%'] };
const RS_FIELDS = [['weight', 'Peso', 'kg', 40, 110, 1], ...PREDICT_FIELDS]
    .map(f => RS_NOMI[f[0]] ? [f[0], ...RS_NOMI[f[0]], ...f.slice(3)] : f);
// Spiegazione dei parametri di calcolo (pulsante i); traduzioni in brd-en.js, stessi testi nella guida
const RS_INFO = {
    weight: 'Peso del solo atleta, senza bici né equipaggiamento. In salita è il dato che conta di più: con i W/kg determina anche i watt.',
    bike: 'Bici, casco, scarpe, borracce e ricambi al via. Massa totale = atleta + bici.',
    cda: 'Area frontale × coefficiente aerodinamico.\nValori tipici: crono 0,20–0,25 · strada in presa bassa 0,30–0,35 · sulle leve 0,35–0,40 · posizione eretta 0,45 m² e oltre.',
    crr: 'Coefficiente di resistenza al rotolamento.\nSu asfalto liscio: copertoni veloci 0,002–0,003 · standard 0,004–0,005 · asfalto rovinato o gravel 0,006–0,010.',
    loss: 'Quota di potenza persa fra pedali e ruota posteriore.\nCatena pulita e lubrificata: 2–3% · bagnata: circa 5% · fangosa e asciutta: circa 7% · senza lubrificante: 8–10%.',
    wind: 'Vento costante su tutto il percorso: positivo se contrario, negativo se a favore. Non tiene conto della direzione della strada.',
    temp: 'Con la quota del percorso serve a calcolare la densità dell’aria: con caldo e altitudine l’aria è meno densa e, a pari watt, si va un po’ più veloci.'
};
// Nome del parametro con link alla fonte, come in Bonvi Cycling Tools
const RS_LINK = {
    cda: 'https://www.mdpi.com/2076-3417/10/23/8635',
    crr: 'https://www.bicyclerollingresistance.com/road-bike-reviews/compare',
    loss: 'https://www.cyclingabout.com/how-much-does-a-dirty-bicycle-chain-slow-you-down/'
};
const rsNome = (k, t) => RS_LINK[k] ? `<a href="${RS_LINK[k]}" target="_blank" rel="noopener">${t}</a>` : t;
const rsI = k => `<button type="button" class="rs-i" data-i="${k}" title="Cos’è?">i</button>`;
function rsInfo(b) {
    const box = $(b.closest('.rs-bar').id + '-info'), k = b.dataset.i;
    box.hidden = !box.hidden && box.dataset.k === k;
    box.dataset.k = k;
    box.textContent = RS_INFO[k];
}
function rsFillParams() {
    const p = predictParams();
    $('rs-params').innerHTML = RS_FIELDS.map(([k, label, unit, min, max, step]) =>
        `<label>${rsNome(k, label)} <input type="number" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${p[k]}"> ${unit}${rsI(k)}</label>`).join('')
        + '<button type="button">Valori iniziali</button>';
}
rsFillParams();
$('rs-params').onchange = e => {
    const v = parseFloat(e.target.value), k = e.target.dataset.k;
    if (Number.isFinite(v) && (k !== 'weight' || v > 0)) _predictSaved[k] = v;
    predictSave(); rsRender();
};
// Parametri di rilevamento: [chiave, etichetta, unità, min, max, passo, fattore di visualizzazione]
const RS_DET = [
    ['smoothM', 'Smoothing quota', 'm', 0, 150, 5],
    ['refGrade', 'Pendenza di riferimento', '%', 0, 6, 0.5],
    ['dropTol', 'Tolleranza', 'm', 2, 80, 1],
    ['minAvgGrade', 'Pendenza media min.', '%', 0, 12, 0.5],
    ['mergePausePct', 'Unisci: pausa max', '%', 0, 100, 5],
    ['mergeDropPct', 'Unisci: calo max', '%', 0, 100, 5],
    ['minSegments', 'Lunghezza min.', 'm', 100, 1500, 50, 50],
    ['minDifficulty', 'Difficoltà min.', '', 1, 200, 5]
];
function rsFillDet() {
    const d = { ...CLIMB_PARAMS_DEFAULTS, ...RS.det };
    $('rs-det').innerHTML = RS_DET.map(([k, label, unit, min, max, step, f = 1]) =>
        `<label>${label} <input type="number" data-k="${k}" min="${min}" max="${max}" step="${step}" value="${d[k] * f}"> ${unit}</label>`).join('')
        + '<button type="button">Valori iniziali</button>';
}
function rsRedetect() {
    rsSave(); rsFillDet();
    if (!routeData) return;
    rsAuto = rsDetect();
    rsClimbs = rsAuto.map(c => ({ ...c }));
    RS.climbs = null; rsSel = null;
    rsBuildCuts(); rsSave(); rsRender();
}
rsFillDet();
$('rs-det').onchange = e => {
    const k = e.target.dataset.k, [, , , min, max, , f = 1] = RS_DET.find(x => x[0] === k);
    const v = parseFloat(e.target.value);
    if (!Number.isFinite(v)) return rsFillDet();
    RS.det[k] = Math.min(max, Math.max(min, v)) / f;
    rsRedetect();
};
$('rs-det').onclick = e => {
    if (e.target.tagName === 'BUTTON') { RS.det = {}; rsRedetect(); }
};
$('rs-params').onclick = e => {
    if (e.target.dataset.i) return rsInfo(e.target);
    if (e.target.tagName !== 'BUTTON') return;
    RS_FIELDS.forEach(([k]) => delete _predictSaved[k]);
    predictSave(); rsFillParams(); rsRender();
};
$('rs-gear').onclick = () => {
    $('rs-settings').hidden = !$('rs-settings').hidden;
    $('rs-gear').setAttribute('aria-expanded', !$('rs-settings').hidden);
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
    rsZoomShown = undefined;   // la mappa cambia forma: va ricentrata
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
