        // ── Scheda del finale e curve (solo BRD) ──
        // Ultimi 10 / 5 / 1 km: riusa lo zoom dell'altimetria; la scheda si chiude se la selezione cambia.
        // «Curve»: mostra le curve di tutto il percorso su mappa e altimetria.
        (function () {
            const bar = document.getElementById('finale-bar');
            const card = document.getElementById('finale-card');
            if (!bar || !card) return;
            let attivo = null;   // { km, dominio }
            let segni = null;    // marker delle curve sulla mappa
            let tutte = false;   // pulsante «Curve»
            let cache = null;    // curve del percorso corrente: { punti, lista }

            // ── Transizioni (spente se il sistema chiede meno movimento) ──
            const moto = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            const CURVA_MOTO = 'cubic-bezier(.4,0,.2,1)';
            const chiusa = { height: '0px', opacity: 0, paddingTop: 0, paddingBottom: 0, marginBottom: 0, borderTopWidth: 0 };
            function nascondiScheda() {
                if (card.hidden) return;
                if (!moto) { card.hidden = true; return; }
                const da = card.offsetHeight;
                card.getAnimations().forEach(a => a.cancel());
                card.animate([{ height: da + 'px', opacity: 1 }, chiusa], { duration: 300, easing: CURVA_MOTO })
                    .onfinish = () => { card.hidden = true; };
            }
            // Riempie la scheda e la fa scorrere dall'altezza di prima alla nuova
            function mostraScheda(riempi) {
                const da = card.hidden ? 0 : card.offsetHeight;
                card.getAnimations().forEach(a => a.cancel());
                riempi();
                card.hidden = false;
                if (!moto) return;
                const a = card.offsetHeight;
                card.animate([da ? { height: da + 'px' } : chiusa, { height: a + 'px', opacity: 1 }], { duration: 400, easing: CURVA_MOTO });
            }

            const num = (v, dec = 1) => v.toFixed(dec).replace('.', ',');
            const perc = v => { const r = Math.round(v * 10) / 10 || 0; return (r > 0 ? '+' : '') + num(r) + '%'; };

            function chiudi() {
                attivo = null;
                if (apertaDaSe) aperta = apertaDaSe = false;
                nascondiScheda();
                bar.querySelectorAll('button[data-km]').forEach(b => b.setAttribute('aria-pressed', 'false'));
            }

            // Quota (leggermente lisciata) alla distanza d, in metri
            function lettoreQuota(punti) {
                const dist = punti.map(p => p.dist);
                const ele = smoothByDistance(punti.map(p => p.ele), dist, 25);
                return d => {
                    let lo = 0, hi = dist.length - 1;
                    while (lo < hi - 1) {
                        const mid = (lo + hi) >> 1;
                        if (dist[mid] < d) lo = mid; else hi = mid;
                    }
                    const tratto = dist[hi] - dist[lo];
                    const t = tratto > 0 ? Math.min(1, Math.max(0, (d - dist[lo]) / tratto)) : 0;
                    return ele[lo] + (ele[hi] - ele[lo]) * t;
                };
            }

            // Curve dalla geometria, stesso metodo di RouteSplitter (physics-core/cornerPower.ts):
            // apici = picchi di curvatura, cercati a due scale (blocchi di 20 m e passo di 5 m).
            const K_LARGA = 0.008;     // 1/m: raggio fino a ~125 m (soglia "in curva" di RouteSplitter)
            const K_FINE = 0.025;      // picchi stretti che la scala larga annulla (chicane)
            const K_BORDO = 0.006;     // sotto: rettilineo (rumore del GPS)
            const ANGOLO_MIN = 25;     // gradi

            // Grado 1 (strettissima) – 5 (larga), incrociando raggio e angolo.
            // Il raggio è indicativo: dipende da come è disegnato il GPX.
            const R_STRETTO = 25, R_MEDIO = 60;                     // m
            const A_POCO = 45, A_MOLTO = 90, A_TORNANTE = 135;      // gradi
            const GRADI = [[3, 2, 1], [4, 3, 2], [5, 4, 4]];        // [raggio][angolo]
            const VIOLA = {
                1: ['#4c1d95', '#fff'], 2: ['#6d28d9', '#fff'], 3: ['#8b5cf6', '#fff'],
                4: ['#c4b5fd', '#2e1065'], 5: ['#ffffff', '#5b21b6']
            };
            function gravita(raggio, angolo) {
                const r = raggio < R_STRETTO ? 0 : raggio <= R_MEDIO ? 1 : 2;
                const a = angolo < A_POCO ? 0 : angolo <= A_MOLTO ? 1 : 2;
                const grado = GRADI[r][a];
                return {
                    grado, colore: VIOLA[grado][0], testo: VIOLA[grado][1],
                    bordo: grado === 5 ? '#6d28d9' : '#fff',
                    tornante: raggio < R_STRETTO && angolo >= A_TORNANTE
                };
            }

            function curve(punti, inizio, fine) {
                const totale = punti[punti.length - 1].dist;
                function posizione(d) {
                    let lo = 0, hi = punti.length - 1;
                    while (hi - lo > 1) {
                        const mid = (lo + hi) >> 1;
                        if (punti[mid].dist <= d) lo = mid; else hi = mid;
                    }
                    const a = punti[lo], b = punti[hi];
                    const t = b.dist > a.dist ? Math.min(1, Math.max(0, (d - a.dist) / (b.dist - a.dist))) : 0;
                    return { lat: a.lat + (b.lat - a.lat) * t, lon: a.lon + (b.lon - a.lon) * t };
                }
                function rotta(d, corda) {
                    const a = posizione(Math.max(0, d - corda / 2)), b = posizione(Math.min(totale, d + corda / 2));
                    return Math.atan2((b.lon - a.lon) * Math.cos(a.lat * Math.PI / 180), b.lat - a.lat);
                }
                const giro = (r1, r2) => Math.atan2(Math.sin(r2 - r1), Math.cos(r2 - r1));   // + = destra

                const da = Math.max(0, Math.floor((inizio - 200) / 20) * 20);
                // Curvatura fine ogni 5 m: direzione su corda di 30 m, differenza fra -10 e +10 m
                const fini = [];
                for (let d = da; d <= totale; d += 5) {
                    const a = Math.max(0, d - 10), b = Math.min(totale, d + 10);
                    fini.push(b > a ? giro(rotta(a, 30), rotta(b, 30)) / (b - a) : 0);
                }
                const indice = d => Math.max(0, Math.min(fini.length - 1, Math.round((d - da) / 5)));
                // Curvatura larga a blocchi di 20 m: direzione su corda di 60 m
                const rotte = [];
                for (let d = da + 10; d < totale; d += 20) rotte.push(rotta(d, 60));
                const larghe = rotte.map((r, i) => (i && i < rotte.length - 1) ? giro(rotte[i - 1], rotte[i + 1]) / 40 : 0);

                const candidati = [];
                larghe.forEach((k, i) => {
                    if (Math.abs(k) < K_LARGA) return;
                    const verso = Math.sign(k);
                    for (let n = -5; n <= 5; n++) {
                        const o = larghe[i + n];
                        if (!n || o === undefined || Math.sign(o) === -verso) continue;
                        if (Math.abs(o) > Math.abs(k) || (Math.abs(o) === Math.abs(k) && n < 0)) return;
                    }
                    const centro = da + i * 20 + 10;
                    let m = centro, picco = 0;
                    for (let d = centro - 30; d <= centro + 30; d += 5) {   // sposta l'apice sul picco fine
                        const f = fini[indice(d)] * verso;
                        if (f > picco) { picco = f; m = d; }
                    }
                    candidati.push({ m, verso, k: picco || Math.abs(k) * 1.7 });
                });
                for (let q = 3; q < fini.length - 3; q++) {
                    const k = Math.abs(fini[q]);
                    if (k < K_FINE) continue;
                    const verso = Math.sign(fini[q]);
                    let massimo = true;
                    for (let n = -3; n <= 3; n++) {
                        const o = fini[q + n];
                        if (n && Math.sign(o) === verso && (Math.abs(o) > k || (Math.abs(o) === k && n < 0))) massimo = false;
                    }
                    if (massimo) candidati.push({ m: da + q * 5, verso, k });
                }

                // Dal più stretto: stesso verso ad almeno 100 m, verso opposto ad almeno 30 m
                const scelti = [];
                candidati.sort((a, b) => b.k - a.k).forEach(c => {
                    if (scelti.every(p => {
                        const d = Math.abs(p.m - c.m);
                        return d >= 100 || (p.verso === -c.verso && d >= 30 && c.k >= 0.2 * p.k);
                    })) scelti.push(c);
                });
                scelti.sort((a, b) => a.m - b.m);

                // Raggio del cerchio per tre punti (a -15, 0, +15 m), il più stretto attorno all'apice
                function raggio(apice) {
                    let minimo = Infinity;
                    for (let d = apice - 20; d <= apice + 20; d += 5) {
                        const [A, B, C] = [-15, 0, 15].map(n => posizione(Math.min(totale, Math.max(0, d + n))));
                        const k = 111195 * Math.cos(B.lat * Math.PI / 180);
                        const ax = (A.lon - B.lon) * k, ay = (A.lat - B.lat) * 111195;
                        const cx = (C.lon - B.lon) * k, cy = (C.lat - B.lat) * 111195;
                        const area2 = Math.abs(ax * cy - cx * ay);
                        if (area2 > 1e-6) minimo = Math.min(minimo, Math.hypot(ax, ay) * Math.hypot(cx, cy) * Math.hypot(cx - ax, cy - ay) / (2 * area2));
                    }
                    return minimo;
                }

                // Angolo: si allarga dall'apice finché la strada gira dallo stesso lato
                return scelti.map((c, i) => {
                    const min = i ? indice((scelti[i - 1].m + c.m) / 2) : 0;
                    const max = i < scelti.length - 1 ? indice((scelti[i + 1].m + c.m) / 2) : fini.length - 1;
                    let a = indice(c.m), b = a;
                    while (a > min && fini[a - 1] * c.verso > K_BORDO) a--;
                    while (b < max && fini[b + 1] * c.verso > K_BORDO) b++;
                    let angolo = 0;
                    for (let q = a; q <= b; q++) angolo += fini[q] * 5;
                    return { apice: c.m, a: da + b * 5, angolo: angolo * 180 / Math.PI, raggio: raggio(c.m) };
                }).filter(c => c.apice >= inizio && c.apice <= fine && Math.abs(c.angolo) >= ANGOLO_MIN);
            }

            // Tutte le curve del percorso, numerate. Nei circuiti si rilevano su un giro solo
            // e si ripetono identiche: stessa curva, stesso numero, stesso grado a ogni passaggio.
            function tutteLeCurve() {
                const punti = routeData.points;
                if (cache && cache.punti === punti) return cache.lista;
                const giri = window._displayLaps || 1;
                let lista;
                if (giri > 1) {
                    const giro = baseRouteData.points, lungo = baseRouteData.distance * 1000;
                    // Tre giri in fila, si tiene quello di mezzo: nessuna curva si perde sul traguardo
                    const tre = [0, 1, 2].flatMap(k => giro.slice(k ? 1 : 0).map(p => ({ ...p, dist: p.dist + k * lungo })));
                    const base = curve(tre, lungo, 2 * lungo - 0.01);
                    lista = [];
                    for (let k = 0; k < giri; k++) {
                        base.forEach((c, i) => lista.push({ ...c, n: i + 1,
                            apice: c.apice + (k - 1) * lungo, a: c.a + (k - 1) * lungo }));
                    }
                } else {
                    lista = curve(punti, 0, punti[punti.length - 1].dist).map((c, i) => ({ ...c, n: i + 1 }));
                }
                cache = { punti, lista };
                return lista;
            }

            // Curve da mostrare ora, con il loro numero. Con «Curve» acceso la numerazione
            // è quella dell'intero percorso, altrimenti riparte dall'inizio della finestra.
            function curveVisibili() {
                const punti = routeData.points;
                const fine = punti[punti.length - 1].dist;
                const lista = tutteLeCurve().filter(c => !attivo || c.apice >= fine - attivo.km * 1000);
                return lista.map(c => {
                    let lo = 0, hi = punti.length - 1;
                    while (hi - lo > 1) {
                        const mid = (lo + hi) >> 1;
                        if (punti[mid].dist < c.apice) lo = mid; else hi = mid;
                    }
                    const indice = c.apice - punti[lo].dist < punti[hi].dist - c.apice ? lo : hi;
                    const gradi = Math.round(Math.abs(c.angolo) / 5) * 5;
                    const mancano = Math.round((fine - c.apice) / 10) * 10;
                    const g = gravita(c.raggio, gradi);
                    return { ...c, indice, gradi, gravita: g, punto: punti[indice], mancano };
                });
            }

            // Riquadro in mappa con i dettagli della curva (staccato dai marker: sopravvive ai ridisegni)
            let riquadro = null;
            function apriRiquadro(c) {
                const v = c.gravita;
                const passaggi = tutteLeCurve().filter(x => x.n === c.n);
                const fine = routeData.points[routeData.points.length - 1].dist;
                // Due soli valori: dal via del (primo) giro e, all'ultimo passaggio, quanto manca
                const dalVia = num(passaggi[0].apice / 1000, 2);
                const mancano = num((fine - passaggi[passaggi.length - 1].apice) / 1000, 2);
                const inGiri = passaggi.length > 1;
                riquadro = L.popup({ className: 'finale-riquadro no-decode', offset: [0, -6], maxWidth: 240, minWidth: 150 })
                    .setLatLng([c.punto.lat, c.punto.lon])
                    .setContent(`<div class="testa"><b style="background:${v.colore};color:${v.testo};border-color:${v.grado === 5 ? v.bordo : v.colore}">${v.grado}</b>`
                        + `<strong>Curva ${c.n}</strong><span>${c.angolo > 0 ? '↱ destra' : '↰ sinistra'}${v.tornante ? ', tornante' : ''}</span></div>`
                        + `<div>Raggio <strong>${metri(c.raggio)}</strong> · angolo <strong>${c.gradi}°</strong></div>`
                        + `<div>Dal via${inGiri ? ' del giro' : ''}: <strong>${dalVia} km</strong></div>`
                        + `<div>All’arrivo${inGiri ? ' (ultimo giro)' : ''}: <strong>${mancano} km</strong></div>`)
                    .openOn(map);
            }

            function disegnaSuMappa(lista) {
                if (!lista.length && riquadro) { map.closePopup(riquadro); riquadro = null; }
                if (segni) {   // i marker di prima sfumano
                    const vecchi = segni;
                    segni = null;
                    if (moto && !lista.length) {
                        vecchi.eachLayer(m => m.getElement()?.firstChild.classList.add('esce'));
                        setTimeout(() => vecchi.remove(), 220);
                    } else vecchi.remove();
                }
                if (!lista.length) return;
                segni = L.layerGroup().addTo(map);
                const messi = new Set();
                lista.forEach(c => {
                    if (messi.has(c.n)) return;   // un solo marker per curva
                    messi.add(c.n);
                    const v = c.gravita;
                    const icona = L.divIcon({
                        className: '', iconSize: [18, 18], iconAnchor: [9, 9],
                        html: `<div class="finale-marker" style="background:${v.colore};color:${v.testo};border-color:${v.bordo};animation-delay:${Math.min(messi.size * 15, 500)}ms">${v.grado}</div>`
                    });
                    L.marker([c.punto.lat, c.punto.lon], { icon: icona, title: `Curva ${c.n}: grado ${v.grado}, raggio ${metri(c.raggio)}, ${c.gradi}°` })
                        .on('click', () => {
                            apriRiquadro(c);
                            if (!window._openSVPanel) return;
                            window._openSVPanel(c.punto);
                            // Il pannello Street View stringe la mappa: si ricentra sulla curva
                            setTimeout(() => { map.invalidateSize(); map.panTo([c.punto.lat, c.punto.lon], { animate: moto }); }, 500);
                        })
                        .addTo(segni);
                });
            }

            const metri = r => r > 500 ? '>500 m' : `~${Math.round(r)} m`;

            // Gradi sul profilo. Se i pallini sono troppo vicini si impilano (fino a 3 su
            // desktop), oltre non si disegnano: zoomando compaiono.
            function disegnaSuAltimetria(lista) {
                const g = window._elevG, x = window._elevXScale, y = window._elevYScale;
                const contenitore = document.getElementById('elevation-chart');
                if (!g || !contenitore) return;
                const vecchio = g.select('g.finale-strato');
                if (moto && !lista.length) vecchio.classed('esce', true).transition().delay(220).remove();
                else vecchio.remove();
                if (!lista.length) return;
                const scala = (contenitore.clientWidth || window._elevW) / window._elevW;
                const raggio = (contenitore.clientWidth < 600 ? 6 : 8) / scala;
                const punti = routeData.points;
                const quote = smoothByDistance(punti.map(p => p.ele), punti.map(p => p.dist), smoothingRadiusMeters());
                const [d0, d1] = x.domain();
                // ultima x occupata per livello (su telefono un livello solo)
                const livelli = contenitore.clientWidth < 600 ? [-Infinity] : [-Infinity, -Infinity, -Infinity];
                const strato = g.append('g').attr('class', 'finale-strato').attr('pointer-events', 'none');
                let quanti = 0;

                lista.forEach(c => {
                    const km = c.apice / 1000;
                    if (km < d0 || km > d1) return;
                    const cx = x(km), cy = y(quote[c.indice]);
                    const livello = livelli.findIndex(ultima => cx - ultima >= 2 * raggio);
                    if (livello < 0) return;
                    livelli[livello] = cx;
                    const alto = cy - livello * 2 * raggio;
                    const v = c.gravita;
                    const punto = strato.append('g').attr('class', 'finale-punto')
                        .style('animation-delay', `${Math.min(quanti++ * 15, 500)}ms`);
                    punto.append('circle').attr('cx', cx).attr('cy', alto).attr('r', raggio)
                        .attr('fill', v.colore).attr('stroke', v.bordo).attr('stroke-width', 1.5 / scala);
                    punto.append('text').attr('x', cx).attr('y', alto).attr('dy', '0.35em')
                        .attr('text-anchor', 'middle')
                        .style('fill', v.testo).style('font-size', `${raggio * 1.25}px`).style('font-weight', 700)
                        .text(v.grado);
                });
            }

            // ── Sezione «Curve rilevate» ──
            const sezione = document.getElementById('curve-section');
            const apri = document.getElementById('curve-menu-apri');
            const elenco = document.getElementById('curve-elenco');
            let aperta = false;       // sezione espansa
            let apertaDaSe = false;   // aperta da un finale: si richiude con lui

            // Con la sezione aperta a mano le curve sono accese; chiudendo tornano com'erano
            const bottoneCurve = bar.querySelector('button[data-curve]');
            let primaDiAprire = null;   // stato di «Curve» da ripristinare
            function accendi(si) {
                tutte = si;
                bottoneCurve.setAttribute('aria-pressed', String(si));
            }
            function apriSezione(si) {
                aperta = si;
                apertaDaSe = false;
                const eraAccese = tutte;
                if (si && primaDiAprire === null) { primaDiAprire = tutte; accendi(true); }
                else if (!si && primaDiAprire !== null) { accendi(primaDiAprire); primaDiAprire = null; }
                if (tutte === eraAccese) mostraSezione(); else aggiornaCurve();
                if (si) setTimeout(portaInVista, moto ? 420 : 0);
            }

            // Aperta a mano ma fuori schermo (o coperta dal profilo agganciato): la si porta in vista
            function portaInVista() {
                if (!aperta) return;
                const coperto = parseFloat(document.documentElement.style.getPropertyValue('--elev-sticky-h')) || 0;
                const alto = sezione.getBoundingClientRect().top;
                if (alto < coperto || alto > window.innerHeight - 220) {
                    window.scrollBy({ top: alto - coperto - 8, behavior: moto ? 'smooth' : 'auto' });
                }
            }

            // Curva sotto il mouse nella lista: in risalto su mappa e profilo
            let risalto = null;
            function evidenzia(c) {
                if (risalto) { risalto.remove(); risalto = null; }
                window._elevG?.select('g.finale-risalto').remove();
                if (!c) return;
                const v = c.gravita;
                const icona = L.divIcon({
                    className: '', iconSize: [30, 30], iconAnchor: [15, 15],
                    html: `<div class="finale-marker grande" style="background:${v.colore};color:${v.testo}">${v.grado}</div>`
                });
                risalto = L.marker([c.punto.lat, c.punto.lon], { icon: icona, interactive: false, zIndexOffset: 2000 }).addTo(map);

                const g = window._elevG, x = window._elevXScale, y = window._elevYScale;
                const contenitore = document.getElementById('elevation-chart');
                const km = c.apice / 1000;
                if (!g || !contenitore || km < x.domain()[0] || km > x.domain()[1]) return;
                const scala = (contenitore.clientWidth || window._elevW) / window._elevW;
                const punti = routeData.points;
                const quote = smoothByDistance(punti.map(p => p.ele), punti.map(p => p.dist), smoothingRadiusMeters());
                const cx = x(km), cy = y(quote[c.indice]), raggio = 13 / scala;
                const strato = g.append('g').attr('class', 'finale-risalto').attr('pointer-events', 'none');
                strato.append('line').attr('x1', cx).attr('x2', cx).attr('y1', 0).attr('y2', y.range()[0])
                    .attr('stroke', '#4c1d95').attr('stroke-width', 1.5 / scala);
                strato.append('circle').attr('cx', cx).attr('cy', cy).attr('r', raggio)
                    .attr('fill', v.colore).attr('stroke', '#fc5200').attr('stroke-width', 3 / scala);
                strato.append('text').attr('x', cx).attr('y', cy).attr('dy', '0.35em').attr('text-anchor', 'middle')
                    .style('fill', v.testo).style('font-size', `${raggio * 1.2}px`).style('font-weight', 700)
                    .text(v.grado);
            }

            function mostraSezione() {
                const si = aperta && !apri.disabled;
                apri.setAttribute('aria-expanded', String(si));
                if (si === (sezione.dataset.aperta === '1')) return;
                sezione.dataset.aperta = si ? '1' : '';
                const da = sezione.hidden ? 0 : sezione.offsetHeight;
                sezione.getAnimations().forEach(a => a.cancel());
                sezione.hidden = false;
                if (!moto) { sezione.hidden = !si; return; }
                const piena = { height: sezione.offsetHeight + 'px', opacity: 1 };
                const passi = si ? [da ? { height: da + 'px' } : chiusa, piena]
                    : [{ height: da + 'px', opacity: 1 }, chiusa];
                const anim = sezione.animate(passi, { duration: 400, easing: CURVA_MOTO });
                if (!si) anim.onfinish = () => { sezione.hidden = true; };
            }

            // Una riga per ogni curva (della finestra, se un finale è attivo)
            function aggiornaElenco(lista) {
                evidenzia(null);
                apri.disabled = !lista.length;
                document.getElementById('curve-conta').textContent =
                    `(${lista.length} ${lista.length === 1 ? 'curva' : 'curve'}${attivo ? `, ultimi ${attivo.km} km` : ''})`;
                elenco.replaceChildren(...lista.map((c, i) => {
                    const v = c.gravita;
                    const riga = document.createElement('button');
                    riga.type = 'button';
                    riga.className = 'curve-riga';
                    riga.title = 'Mostra sulla mappa';
                    riga.style.setProperty('--d', v.grado === 5 ? v.bordo : v.colore);
                    riga.style.setProperty('--i', Math.min(i, 12));
                    riga.innerHTML = `<span>${String(c.n).padStart(2, '0')}</span><b style="background:${v.colore};color:${v.testo};border-color:${v.grado === 5 ? v.bordo : v.colore}">${v.grado}</b>`
                        + `<span>${c.mancano >= 1000 ? num(c.mancano / 1000, 2) + '<i>km</i>' : c.mancano + '<i>m</i>'}</span>`
                        + `<span>${c.angolo > 0 ? '↱ Destra' : '↰ Sinistra'}${v.tornante ? '<i>tornante</i>' : ''}</span>`
                        + `<span>${c.raggio > 500 ? '&gt;500' : Math.round(c.raggio)}<i>m</i></span>`
                        + `<span>${c.gradi}<i>°</i></span>`;
                    riga.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') evidenzia(c); });
                    riga.addEventListener('pointerleave', () => evidenzia(null));
                    riga.addEventListener('click', () => {
                        document.getElementById('map').scrollIntoView({ behavior: 'smooth', block: 'center' });
                        map.once('moveend', () => apriRiquadro(c));
                        map.flyTo([c.punto.lat, c.punto.lon], 17, { animate: moto, duration: 0.9 });
                    });
                    return riga;
                }));
                mostraSezione();
            }

            // Ridisegna solo le curve (mappa, profilo, menu)
            function aggiornaCurve() {
                const lista = curveVisibili();
                const accese = tutte || attivo ? lista : [];   // i numeri solo se richiesti
                disegnaSuMappa(accese);
                disegnaSuAltimetria(accese);
                aggiornaElenco(lista);
            }

            function voce(titolo, valore) {
                return `<div class="finale-voce"><span>${titolo}</span><strong>${valore}</strong></div>`;
            }

            function scheda(km) {
                const punti = routeData.points;
                const fine = punti[punti.length - 1].dist;
                const inizio = fine - km * 1000;
                const quota = lettoreQuota(punti);

                let su = 0, giu = 0, prec = null;
                for (const p of punti) {
                    if (p.dist < inizio) continue;
                    if (prec !== null) {
                        if (p.ele > prec) su += p.ele - prec; else giu += prec - p.ele;
                    }
                    prec = p.ele;
                }
                let max = -Infinity;
                for (let d = inizio; d <= fine - 100 + 0.5; d += 10) {
                    max = Math.max(max, quota(d + 100) - quota(d));   // metri su 100 m = %
                }

                let html = '<div class="finale-voci">'
                    + voce('Dislivello +', Math.round(su) + ' m')
                    + voce('Dislivello −', Math.round(giu) + ' m')
                    + voce('Pendenza media', perc((quota(fine) - quota(inizio)) / (km * 10)))
                    + voce('Max su 100 m', perc(max))
                    + '</div>';

                if (km === 1) {
                    html += '<div class="finale-cento">';
                    for (let i = 0; i < 10; i++) {
                        const g = quota(inizio + (i + 1) * 100) - quota(inizio + i * 100);
                        const arrot = Math.round(g) || 0;   // niente "-0"
                        html += `<div><b style="background:${getGradientColor(g)}">${arrot}%</b><span>${1000 - i * 100} m</span></div>`;
                    }
                    html += '</div>';
                }

                const salita = detectedClimbs[detectedClimbs.length - 1];
                let testo = 'Nessuna salita rilevata sul percorso.';
                if (salita) {
                    const alTermine = (fine - punti[salita.endIndex].dist) / 1000;
                    testo = `Ultima salita: <strong>${num(salita.distance)} km al ${num(salita.avgGrade)}%</strong>, `
                        + (alTermine < 0.1 ? 'termina all’arrivo.' : `termina a <strong>${num(alTermine)} km</strong> dall’arrivo.`);
                }
                html += `<p class="finale-salita">${testo}</p>`;
                const ultima = km === 1 && curveVisibili().pop();
                if (ultima) html += `<p class="finale-salita">Rettilineo finale: circa ${Math.round((fine - ultima.a) / 10) * 10} m</p>`;
                mostraScheda(() => { card.innerHTML = html; });
            }

            bar.addEventListener('click', e => {
                const bottone = e.target.closest('button');
                if (!bottone || !routeData) return;
                if (bottone === apri) {
                    apriSezione(!aperta);
                    return;
                }
                if ('curve' in bottone.dataset) {
                    if (primaDiAprire !== null) {   // spegnerle a sezione aperta la chiude
                        primaDiAprire = false;
                        apriSezione(false);
                        return;
                    }
                    accendi(!tutte);
                    aggiornaCurve();   // senza ridisegnare il profilo
                    return;
                }
                const km = Number(bottone.dataset.km);
                if (attivo && attivo.km === km) {   // secondo click: percorso intero
                    chiudi();
                    buildElevationChart(null);
                    map.flyToBounds(routeData.points.map(p => [p.lat, p.lon]), { padding: [40, 40], animate: moto, duration: 0.8 });
                    return;
                }
                const fine = routeData.points[routeData.points.length - 1].dist / 1000;
                if (fine < km) return;
                chiudi();
                // Via i valori di un trascinamento precedente
                ['sel-dist', 'sel-gain', 'sel-loss', 'sel-grade'].forEach(id => { document.getElementById(id).style.display = 'none'; });
                attivo = { km, dominio: [fine - km, fine] };
                if (!aperta) aperta = apertaDaSe = true;   // nei finali le curve si vedono subito
                buildElevationChart(attivo.dominio);
                bottone.setAttribute('aria-pressed', 'true');
                scheda(km);
            });

            // Trascinamento, doppio clic o cambio giri: la scheda non vale più
            const base = buildElevationChart;
            let ultimoTratto = null;   // per animare solo quando il tratto cambia
            buildElevationChart = function (dominio, ...altro) {
                if (attivo && (!dominio || dominio[0] !== attivo.dominio[0] || dominio[1] !== attivo.dominio[1])) chiudi();
                const punti = routeData.points;
                bar.querySelectorAll('button[data-km]').forEach(b => {   // percorso più corto della finestra
                    b.disabled = punti[punti.length - 1].dist < b.dataset.km * 1000;
                });
                const tratto = JSON.stringify(dominio || null);
                const cambiato = moto && ultimoTratto !== null && tratto !== ultimoTratto;
                ultimoTratto = tratto;
                // La mappa vola sul tratto invece di saltarci
                const salto = map.fitBounds;
                if (cambiato) map.fitBounds = (b, o) => map.flyToBounds(b, { ...o, duration: 0.8 });
                const esito = base.call(this, dominio, ...altro);
                map.fitBounds = salto;
                if (cambiato) {   // il profilo si ridisegna come al caricamento
                    document.querySelector('#elevation-chart g[clip-path]')?.animate(
                        [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0% 0 0)' }],
                        { duration: 700, easing: 'cubic-bezier(.45,0,.55,1)' });
                }
                aggiornaCurve();
                return esito;
            };
        })();
