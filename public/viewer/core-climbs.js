        // ── Anteprima hover (non persistente) di inizio/fine salita ───────────────
        let _climbHoverLayers = [];

        function clearClimbHoverPreview() {
            _climbHoverLayers.forEach(l => map.removeLayer(l));
            _climbHoverLayers = [];
            const svg = d3.select('#elevation-chart svg');
            if (svg.node()) svg.selectAll('.climb-hover-marker').remove();
        }

        function showClimbHoverPreview(climb, index, card) {
            clearClimbHoverPreview();
            if (!routeData || !routeData.points) return;
            if (card && card.classList.contains('highlighted')) return; // già evidenziata col click

            const pts = routeData.points;
            const grads = smoothGradient(pts.map(p => p.gradient), 6);
            const ends = [climb.startIndex, climb.endIndex]
                .map(idx => ({ pt: pts[idx], color: getGradientColor(grads[idx]) }));

            // Planimetria: stessi marker della selezione (senza zoom né popup)
            ends.forEach(o => {
                const m = L.circleMarker([o.pt.lat, o.pt.lon], {
                    radius: 8, fillColor: o.color, color: '#000', weight: 2,
                    opacity: 1, fillOpacity: 0.9, interactive: false
                }).addTo(map);
                _climbHoverLayers.push(m);
            });

            // Altimetria (solo i punti dentro l'intervallo visibile)
            const svg = d3.select('#elevation-chart svg');
            const chartGroup = svg.select('g');
            const xS = window._elevXScale, yS = window._elevYScale;
            if (!svg.node() || !chartGroup.node() || !xS || !yS) return;
            const [d0, d1] = xS.domain();
            ends.forEach(o => {
                const km = o.pt.dist / 1000;
                if (km < d0 || km > d1) return;
                const cx = xS(km), cy = yS(o.pt.ele);
                chartGroup.append('circle')
                    .attr('class', 'climb-hover-marker')
                    .attr('cx', cx).attr('cy', cy)
                    .attr('r', 7).attr('fill', o.color)
                    .attr('stroke', '#fff').attr('stroke-width', 2)
                    .style('pointer-events', 'none');
            });
        }

        function redrawClimbElevationMarkers() {
            if (!_selectedClimbMarkers) return;
            const { climb, startColor, endColor } = _selectedClimbMarkers;
            const svg = d3.select('#elevation-chart svg');
            if (!svg.node()) return;
            const chartGroup = svg.select('g');
            if (!chartGroup.node()) return;
            const xS = window._elevXScale;
            const yS = window._elevYScale;
            if (!xS || !yS) return;

            svg.selectAll('.climb-elevation-marker').remove();

            const pts = routeData.points;
            const startPt = pts[climb.startIndex];
            const endPt   = pts[climb.endIndex];
            const [d0, d1] = xS.domain();

            if (startPt.dist / 1000 >= d0 && startPt.dist / 1000 <= d1) {
                chartGroup.append('circle')
                    .attr('class', 'climb-elevation-marker')
                    .attr('cx', xS(startPt.dist / 1000))
                    .attr('cy', yS(startPt.ele))
                    .attr('r', 7).attr('fill', startColor)
                    .attr('stroke', '#fff').attr('stroke-width', 2)
                    .style('pointer-events', 'none');
            }
            if (endPt.dist / 1000 >= d0 && endPt.dist / 1000 <= d1) {
                chartGroup.append('circle')
                    .attr('class', 'climb-elevation-marker')
                    .attr('cx', xS(endPt.dist / 1000))
                    .attr('cy', yS(endPt.ele))
                    .attr('r', 7).attr('fill', endColor)
                    .attr('stroke', '#fff').attr('stroke-width', 2)
                    .style('pointer-events', 'none');
            }
        }

        
        // Climb Detection Functions
        const CLIMB_PARAMS_DEFAULTS = {
            minSegments: 7,
            minDifficulty: 20,
            smoothM: 30,
            refGrade: 3,
            dropTol: 12,
            minAvgGrade: 3,
            mergePausePct: 15,
            mergeDropPct: 5
        };

        // Legge un numero da un input rispettando lo 0 (a differenza di `|| default`)
        function readParamNum(id, def) {
            const el = document.getElementById(id);
            const v = el ? parseFloat(el.value) : NaN;
            return Number.isFinite(v) ? v : def;
        }


        // ── Altimetria fissa in alto durante lo scroll ───────────────────────────
        // L'altimetria si aggancia in alto, ma non dal bordo della card: lo spazio vuoto sopra la quota
        // massima (il "cap" di 300 m sopra il picco) scorre fuori dallo schermo. L'agganciamento avviene
        // quando in cima resta solo una fascia di ELEV_STICKY_HEADROOM_M metri sopra il picco (sempre
        // la stessa, qualunque sia il percorso); se il bordo cadrebbe a metà di un'etichetta dell'asse,
        // viene alzato quel tanto che basta a lasciarla intera.
        const ELEV_STICKY_HEADROOM_M = 45;
        let _elevStickyHidden = null;
        let _elevStickyIO = null;

        function observeElevSticky(hiddenPx) {
            const panel = document.getElementById('elev-panel');
            const sentinel = document.getElementById('elev-sticky-sentinel');
            if (!panel || !sentinel || !('IntersectionObserver' in window)) return;
            if (_elevStickyIO) _elevStickyIO.disconnect();
            // Ombra "staccata" solo quando l'altimetria è davvero agganciata (rootMargin = parte nascosta)
            _elevStickyIO = new IntersectionObserver(([e]) => {
                panel.classList.toggle('is-stuck', !e.isIntersecting && e.boundingClientRect.top < 0);
            }, { rootMargin: `${Math.round(hiddenPx)}px 0px 0px 0px`, threshold: [0] });
            _elevStickyIO.observe(sentinel);
        }

        function updateElevStickyOffset() {
            const panel = document.getElementById('elev-panel');
            const chart = document.getElementById('elevation-chart');
            if (!panel || !chart) return;
            let hidden = 0;
            const yS = window._elevYScale, m = window._elevMargin;
            if (yS && m && window._elevMaxEle != null && chart.clientWidth > 0) {
                const k = chart.clientWidth / window._elevW;                       // px per unità del viewBox
                const yMax = yS.domain()[1];
                const svgPerM = Math.abs(yS(1) - yS(0));                 // unità del viewBox per metro
                let topVal = Math.min(yMax, window._elevMaxEle + ELEV_STICKY_HEADROOM_M);
                const ticks = typeof yS.ticks === 'function' ? yS.ticks(6) : [];   // stesse linee dell'asse Y
                const cut = ticks.find(tk => Math.abs(tk - topVal) * svgPerM < 9);
                if (cut !== undefined) topVal = Math.min(yMax, cut + 10 / svgPerM);
                hidden = Math.max(0, (m.top + yS(topVal)) * k);
            }
            hidden = Math.round(hidden);
            const root = document.documentElement.style;
            root.setProperty('--elev-hidden-h', hidden + 'px');                           // overlay interni al grafico
            root.setProperty('--elev-sticky-h', Math.max(0, panel.offsetHeight - hidden) + 'px'); // altezza visibile da agganciata
            if (hidden !== _elevStickyHidden) {
                _elevStickyHidden = hidden;
                panel.style.top = (-hidden) + 'px';
                observeElevSticky(hidden);
            }
        }

        function initStickyElevation() {
            const panel = document.getElementById('elev-panel');
            if (!panel) return;
            if ('ResizeObserver' in window) {
                new ResizeObserver(() => updateElevStickyOffset()).observe(panel);
            }
            updateElevStickyOffset();
        }
        initStickyElevation();

        function toggleClimbParams() {
            const panel = document.getElementById('climbs-params-panel');
            const btn = document.getElementById('climbs-params-btn');
            panel.classList.toggle('open');
            btn.style.color = panel.classList.contains('open') ? '#fc5200' : '';
            btn.style.borderColor = panel.classList.contains('open') ? '#fc5200' : '';
        }

        function applyClimbParams() {
            // Reset slider initialization so it recalculates on next climb selection
            const slider = document.getElementById('sections-slider');
            if (slider) slider.removeAttribute('data-initialized');
            // Hide detail chart
            closeClimbDetail();
            // Re-run detection
            detectAndDisplayClimbs();
        }

        function resetClimbParams() {
            document.getElementById('param-smooth-m').value       = CLIMB_PARAMS_DEFAULTS.smoothM;
            document.getElementById('param-ref-grade').value      = CLIMB_PARAMS_DEFAULTS.refGrade;
            document.getElementById('param-drop-tol').value       = CLIMB_PARAMS_DEFAULTS.dropTol;
            document.getElementById('param-min-avg-grade').value  = CLIMB_PARAMS_DEFAULTS.minAvgGrade;
            document.getElementById('param-merge-pause').value    = CLIMB_PARAMS_DEFAULTS.mergePausePct;
            document.getElementById('param-merge-drop').value     = CLIMB_PARAMS_DEFAULTS.mergeDropPct;
            document.getElementById('param-min-segments').value   = CLIMB_PARAMS_DEFAULTS.minSegments;
            document.getElementById('param-min-difficulty').value = CLIMB_PARAMS_DEFAULTS.minDifficulty;
            applyClimbParams();
        }

        // ── Rilevamento per PROMINENZA ───────────────────────────────────────────
        // Idea: profilo altimetrico smussato (a distanza costante) + "inclinato" di una
        // pendenza di riferimento g0:  f(d) = quota(d) - g0*d.
        // Una salita è un tratto in cui f sale da un minimo a un massimo, e viene chiusa solo
        // quando f perde più di `tol` metri (discesa O tratto piatto lungo). Così:
        //  - inizio/fine cadono sui veri cambi di pendenza (nessuna griglia da 50 m)
        //  - attacchi e finali piatti vengono tagliati da soli
        //  - piccole discese/falsipiani interni non spezzano la salita
        function zigzagPivots(f, tol) {
            const piv = [];
            const n = f.length;
            if (n < 2) return piv;
            let dir = 0, minI = 0, maxI = 0, extI = 0;
            for (let i = 1; i < n; i++) {
                if (dir === 0) {
                    if (f[i] < f[minI]) minI = i;
                    if (f[i] > f[maxI]) maxI = i;
                    if (f[i] - f[minI] >= tol)      { piv.push({ i: minI, t: 'min' }); dir = 1;  extI = i; }
                    else if (f[maxI] - f[i] >= tol) { piv.push({ i: maxI, t: 'max' }); dir = -1; extI = i; }
                } else if (dir === 1) {
                    if (f[i] > f[extI]) extI = i;
                    else if (f[extI] - f[i] >= tol) { piv.push({ i: extI, t: 'max' }); dir = -1; extI = i; }
                } else {
                    if (f[i] < f[extI]) extI = i;
                    else if (f[i] - f[extI] >= tol) { piv.push({ i: extI, t: 'min' }); dir = 1; extI = i; }
                }
            }
            if (dir !== 0) piv.push({ i: extI, t: dir === 1 ? 'max' : 'min' });
            return piv;
        }

        // Ritorna { sections, climbs } nello stesso formato del metodo classico.
        // Le sezioni da 50 m vengono costruite DENTRO ogni salita, a partire dal suo inizio
        // esatto, e concatenate (così grafico di dettaglio e pendenza max restano compatibili).
        function detectClimbsByProminence(opts) {
            const pts = routeData.points;
            const n = pts.length;
            const dist = pts.map(p => p.dist);
            const eleS = smoothByDistance(pts.map(p => p.ele), dist, opts.smoothM);
            const g0 = opts.refGrade / 100;
            const f = eleS.map((e, i) => e - g0 * dist[i]);

            const piv = zigzagPivots(f, opts.dropTol);
            const SECTION_LENGTH = 50;
            const MIN_LAST = 25;           // ultima sezione più corta di così viene fusa con la precedente
            const sections = [];
            const climbs = [];

            const cand = [];
            for (let k = 0; k + 1 < piv.length; k++) {
                if (piv[k].t === 'min' && piv[k + 1].t === 'max' && piv[k + 1].i > piv[k].i) {
                    cand.push({ s: piv[k].i, e: piv[k + 1].i });
                }
            }

            // Unione di salite vicine. Gli estremi restano decisi dalla pendenza di riferimento
            // (inizi/fini netti), ma due salite separate da una pausa BREVE rispetto alla loro
            // lunghezza (e senza vera discesa) sono una salita sola. La regola è relativa alla
            // più corta delle due, così una salitella non si "attacca" a una grande salita lontana.
            // Avviene prima dei filtri di lunghezza/difficoltà, quindi non perde salite spezzate.
            if (opts.mergePausePct > 0) {
                let merged = true;
                while (merged) {
                    merged = false;
                    for (let k = 0; k + 1 < cand.length; k++) {
                        const A = cand[k], B = cand[k + 1];
                        const lenA = dist[A.e] - dist[A.s], lenB = dist[B.e] - dist[B.s];
                        const gap = dist[B.s] - dist[A.e];
                        const gainA = eleS[A.e] - eleS[A.s], gainB = eleS[B.e] - eleS[B.s];
                        let minEle = eleS[A.e];
                        for (let i = A.e; i <= B.s; i++) if (eleS[i] < minEle) minEle = eleS[i];
                        const drop = eleS[A.e] - minEle;
                        if (gap <= (opts.mergePausePct / 100) * Math.min(lenA, lenB) &&
                            drop <= (opts.mergeDropPct / 100) * Math.min(gainA, gainB)) {
                            cand.splice(k, 2, { s: A.s, e: B.e });
                            merged = true;
                            break;
                        }
                    }
                }
            }

            for (const { s, e } of cand) {

                // confini delle sezioni da 50 m dentro la salita
                const bounds = [s];
                let cs = s;
                for (let i = s + 1; i <= e; i++) {
                    if (dist[i] - dist[cs] >= SECTION_LENGTH || i === e) {
                        bounds.push(i);
                        cs = i;
                    }
                }
                // fondi un'ultima sezione troppo corta
                if (bounds.length > 2 && dist[bounds[bounds.length - 1]] - dist[bounds[bounds.length - 2]] < MIN_LAST) {
                    bounds.splice(bounds.length - 2, 1);
                }

                const firstSeg = sections.length;
                for (let b = 0; b + 1 < bounds.length; b++) {
                    const a = bounds[b], z = bounds[b + 1];
                    const d = dist[z] - dist[a];
                    const dz = pts[z].ele - pts[a].ele;
                    sections.push({
                        sectionIndex: sections.length,
                        startIndex: a,
                        endIndex: z,
                        distance: d,
                        elevation: dz,
                        grade: d > 0 ? (dz / d) * 100 : 0
                    });
                }
                if (sections.length - 1 >= firstSeg) {
                    climbs.push({ startSegment: firstSeg, endSegment: sections.length - 1 });
                }
            }
            return { sections, climbs };
        }

        function detectAndDisplayClimbs() {
            if (!routeData || !routeData.points) return;

            // Reset stato visuale prima di ridisegnare
            climbPolylines.forEach(marker => map.removeLayer(marker));
            climbPolylines = [];
            closeClimbDetail();
            detectedClimbs = [];

            // Read params from UI (with fallback to defaults)
            const pMinSegments   = parseInt(document.getElementById('param-min-segments')?.value)      || CLIMB_PARAMS_DEFAULTS.minSegments;
            const pMinDifficulty = parseFloat(document.getElementById('param-min-difficulty')?.value)  || CLIMB_PARAMS_DEFAULTS.minDifficulty;
            const pSmoothM       = readParamNum('param-smooth-m',      CLIMB_PARAMS_DEFAULTS.smoothM);
            const pRefGrade      = readParamNum('param-ref-grade',     CLIMB_PARAMS_DEFAULTS.refGrade);
            const pDropTol       = readParamNum('param-drop-tol',      CLIMB_PARAMS_DEFAULTS.dropTol);
            const pMinAvgGrade   = readParamNum('param-min-avg-grade', CLIMB_PARAMS_DEFAULTS.minAvgGrade);
            const pMergePause    = readParamNum('param-merge-pause',   CLIMB_PARAMS_DEFAULTS.mergePausePct);
            const pMergeDrop     = readParamNum('param-merge-drop',    CLIMB_PARAMS_DEFAULTS.mergeDropPct);

            const SECTION_LENGTH = 50; // meters
            const MIN_SEGMENTS = pMinSegments;
            const MIN_DIFFICULTY = pMinDifficulty;

            const { sections, climbs } = detectClimbsByProminence({
                smoothM: pSmoothM, refGrade: pRefGrade, dropTol: pDropTol,
                mergePausePct: pMergePause, mergeDropPct: pMergeDrop
            });
            
            detectedClimbs = [];
            climbs.forEach((climb, idx) => {
                const startIndex = sections[climb.startSegment].startIndex;
                const endIndex = sections[climb.endSegment].endIndex;
                
                const distMeters = routeData.points[endIndex].dist - routeData.points[startIndex].dist;
                const elevationGain = routeData.points[endIndex].ele - routeData.points[startIndex].ele;
                const avgGrade = (elevationGain / distMeters) * 100;
                const difficultyCoefficient = Math.pow(avgGrade, 2) * (distMeters / 1000);
                
                // Confronto sul valore mostrato nella card (Diff arrotondata a intero)
                if (Math.round(difficultyCoefficient) < MIN_DIFFICULTY) return;
                if (Math.round(avgGrade * 10) / 10 < pMinAvgGrade || distMeters < MIN_SEGMENTS * SECTION_LENGTH) return;
                
                // Get max gradient over 100m windows (2 × 50m sections) to avoid GPS noise
                let maxGrade = 0;
                for (let s = climb.startSegment; s <= climb.endSegment; s++) {
                    const next = Math.min(s + 1, climb.endSegment);
                    const combinedDist = sections[s].distance + sections[next].distance;
                    const combinedEle  = sections[s].elevation + sections[next].elevation;
                    const combinedGrade = combinedDist > 0 ? (combinedEle / combinedDist) * 100 : 0;
                    if (combinedGrade > maxGrade) maxGrade = combinedGrade;
                }
                
                const coords = [];
                for (let i = startIndex; i <= endIndex; i++) {
                    coords.push([routeData.points[i].lat, routeData.points[i].lon]);
                }
                
                detectedClimbs.push({
                    startIndex,
                    endIndex,
                    startSegment: climb.startSegment,
                    endSegment: climb.endSegment,
                    distance: distMeters / 1000,
                    elevation: elevationGain,
                    avgGrade: avgGrade,
                    maxGrade: maxGrade,
                    difficulty: difficultyCoefficient,
                    coordinates: coords
                });
            });
            
            // La sezione resta sempre visibile (anche con 0 salite): serve il pulsante Parametri per ricalcolare.
            // Senza salite resta solo l'intestazione: niente lista vuota né legenda Diff.
            const climbsSection = document.getElementById('climbs-section');
            const hasClimbs = detectedClimbs.length > 0;
            climbsSection.style.display = 'block';
            climbsSection.classList.toggle('is-empty', !hasClimbs);
            document.getElementById('climbs-list').style.display = hasClimbs ? '' : 'none';
            const diffLegend = climbsSection.querySelector('.difficulty-legend');
            if (diffLegend) diffLegend.style.display = hasClimbs ? 'block' : 'none';
            if (hasClimbs) {
                displayClimbsUI(sections);
                drawClimbsOnMap();
            } else {
                document.getElementById('climbs-count').textContent = '(0 salite)';
                restoreClimbDetailHome();
                document.getElementById('climbs-list').innerHTML = '';
            }
        }
        
        // Il dettaglio salita vive dentro la lista mentre e' aperto: prima di svuotarla lo rimetto sopra la sezione
        function restoreClimbDetailHome() {
            const el = document.getElementById('climb-detail-chart');
            const sec = document.getElementById('climbs-section');
            if (el && sec && el.parentNode !== sec.parentNode) sec.parentNode.insertBefore(el, sec);
        }

        function getDifficultyColor(difficulty) {
            if (difficulty < 75) return '#9aca3c';
            if (difficulty < 150) return '#ffa500';
            if (difficulty < 300) return '#ff8c00';
            if (difficulty < 600) return '#ff4500';
            if (difficulty < 900) return '#b22222';
            if (difficulty < 1200) return '#800000';
            return '#000000';
        }
        
        
        function displayClimbsUI(sections) {
            const climbsList = document.getElementById('climbs-list');
            const climbsCount = document.getElementById('climbs-count');
            
            climbsCount.textContent = `(${detectedClimbs.length} ${detectedClimbs.length === 1 ? 'salita' : 'salite'})`;
            restoreClimbDetailHome();
            climbsList.innerHTML = '';

            // Intestazione colonne (una sola volta, le righe mostrano solo i numeri)
            const cols = document.createElement('div');
            cols.className = 'climbs-cols';
            cols.innerHTML = '<span>#</span><span>Distanza</span><span>D+</span><span>Media</span><span>Max</span><span>Diff.</span>';
            climbsList.appendChild(cols);

            detectedClimbs.forEach((climb, index) => {
                const card = document.createElement('div');
                card.className = 'climb-card';
                const color = getDifficultyColor(climb.difficulty);
                card.style.setProperty('--d', color);

                card.innerHTML = `
                    <span class="climb-number">${String(index + 1).padStart(2, '0')}</span>
                    <span class="climb-cell">${climb.distance.toFixed(2)}<span class="u">km</span></span>
                    <span class="climb-cell">${climb.elevation.toFixed(0)}<span class="u">m</span></span>
                    <span class="climb-cell">${climb.avgGrade.toFixed(1)}<span class="u">%</span></span>
                    <span class="climb-cell">${climb.maxGrade.toFixed(1)}<span class="u">%</span></span>
                    <span class="climb-diff" style="color: ${color}">${climb.difficulty.toFixed(0)}</span>
                `;
                
                card.addEventListener('pointerenter', (ev) => {
                    if (ev.pointerType && ev.pointerType !== 'mouse') return;
                    showClimbHoverPreview(climb, index, card);
                });
                card.addEventListener('pointerleave', () => clearClimbHoverPreview());

                card.addEventListener('click', () => {
                    // Check if this card is already highlighted - if so, deselect
                    const wasHighlighted = card.classList.contains('highlighted');
                    
                    // Remove previous highlights and markers
                    clearClimbHoverPreview();
                    _selectedClimbMarkers = null;
                    document.querySelectorAll('.climb-card').forEach(c => c.classList.remove('highlighted'));
                    climbPolylines.forEach(marker => map.removeLayer(marker));
                    climbPolylines = [];
                    
                    // Remove elevation markers
                    const svg = d3.select('#elevation-chart svg');
                    svg.selectAll('.climb-elevation-marker').remove();
                    
                    // Hide detail chart
                    document.getElementById('climb-detail-chart').classList.remove('active');
                    
                    // If was already highlighted, just deselect and return
                    if (wasHighlighted) {
                        if (card.matches(':hover')) showClimbHoverPreview(climb, index, card);
                        return;
                    }
                    
                    // Highlight this card
                    card.classList.add('highlighted');
                    
                    // Il dettaglio si espande sotto la riga cliccata; mostralo PRIMA di disegnare, così clientWidth è corretto
                    const detailEl = document.getElementById('climb-detail-chart');
                    card.after(detailEl);
                    detailEl.classList.add('active');
                    
                    // Draw the detail chart for this climb
                    drawClimbDetailChart(climb, index, sections);

                    // Desktop: porta in vista il dettaglio appena aperto, se finisce sotto il bordo dello schermo
                    if (window.innerWidth > 768) {
                        setTimeout(() => detailEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 150);
                    }

                    // Auto-scroll to chart on mobile
                    if (window.innerWidth <= 768) {
                        const chartEl = document.getElementById('climb-detail-chart');
                        if (chartEl) {
                            setTimeout(() => {
                                chartEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
                            }, 200);
                        }
                    }
                    
                    // Zoom to climb area
                    const bounds = L.latLngBounds(climb.coordinates);
                    map.fitBounds(bounds, { padding: [50, 50] });
                    
                    // Add start marker with original gradient color
                    const startPoint = routeData.points[climb.startIndex];
                    const startGradient = smoothGradient(routeData.points.map(p => p.gradient), 6)[climb.startIndex];
                    const startColor = getGradientColor(startGradient);
                    
                    const startMarker = L.circleMarker([startPoint.lat, startPoint.lon], {
                        radius: 8,
                        fillColor: startColor,
                        color: '#000',
                        weight: 2,
                        opacity: 1,
                        fillOpacity: 0.9
                    }).addTo(map);
                    startMarker.bindPopup(`<strong>Inizio Salita ${index + 1}</strong><br>Quota: ${startPoint.ele.toFixed(0)} m`);
                    climbPolylines.push(startMarker);
                    
                    // Add end marker with original gradient color
                    const endPoint = routeData.points[climb.endIndex];
                    const endGradient = smoothGradient(routeData.points.map(p => p.gradient), 6)[climb.endIndex];
                    const endColor = getGradientColor(endGradient);
                    
                    const endMarker = L.circleMarker([endPoint.lat, endPoint.lon], {
                        radius: 8,
                        fillColor: endColor,
                        color: '#000',
                        weight: 2,
                        opacity: 1,
                        fillOpacity: 0.9
                    }).addTo(map);
                    endMarker.bindPopup(`<strong>Fine Salita ${index + 1}</strong><br>Quota: ${endPoint.ele.toFixed(0)} m`);
                    climbPolylines.push(endMarker);

                    // Salva stato marker per il ridisegno dopo zoom/reset
                    _selectedClimbMarkers = { climb, startColor, endColor };
                    redrawClimbElevationMarkers();
                });
                
                climbsList.appendChild(card);
            });
        }
        
        function drawClimbsOnMap() {
            // Non disegniamo più le polyline colorate
            // Le salite saranno visualizzate solo quando selezionate
            climbPolylines = [];
        }

        function closeClimbDetail() {
            document.getElementById('climb-detail-chart').classList.remove('active');
            document.querySelectorAll('.climb-card').forEach(c => c.classList.remove('highlighted'));
            climbPolylines.forEach(marker => map.removeLayer(marker));
            climbPolylines = [];
            _selectedClimbMarkers = null;
            const svg = d3.select('#elevation-chart svg');
            svg.selectAll('.climb-elevation-marker').remove();
            clearClimbHoverPreview();
        }

        let currentClimbData = null; // Memorizza i dati della salita corrente
        
        function drawClimbDetailChart(climb, climbIndex, sections) {
            // Salva i dati per il ridisegno con lo slider
            currentClimbData = { climb, climbIndex, sections };
            
            // Get climb sections
            const climbSections = [];
            for (let s = climb.startSegment; s <= climb.endSegment; s++) {
                climbSections.push(sections[s]);
            }
            
            if (climbSections.length === 0) return;
            
            // CONFIGURA LO SLIDER in base alla lunghezza della salita
            const slider = document.getElementById('sections-slider');
            const totalSections = climbSections.length;
            
            const minBlocks = 2;
            const maxBlocks = totalSections;
            
            slider.min = minBlocks;
            slider.max = maxBlocks;
            
            if (!slider.hasAttribute('data-initialized')) {
                slider.value = Math.max(4, Math.ceil(maxBlocks / 3));
                slider.setAttribute('data-initialized', 'true');
            }
            
            const numBlocks = parseInt(slider.value);
            document.getElementById('slider-value').textContent = numBlocks;
            
            // DISTRIBUZIONE UNIFORME
            const groupedSections = [];
            
            if (numBlocks >= totalSections) {
                climbSections.forEach(s => {
                    groupedSections.push({
                        distance: s.distance,
                        elevation: s.elevation,
                        grade: s.grade
                    });
                });
            } else {
                const step = totalSections / numBlocks;
                
                for (let i = 0; i < numBlocks; i++) {
                    const startIdx = Math.floor(i * step);
                    const endIdx = Math.min(Math.floor((i + 1) * step), totalSections);
                    
                    const group = climbSections.slice(startIdx, endIdx);
                    
                    let totalDist = 0;
                    let weightedGrade = 0;
                    let totalEle = 0;
                    
                    group.forEach(s => {
                        totalDist += s.distance;
                        weightedGrade += s.grade * s.distance;
                        totalEle += s.elevation;
                    });
                    
                    const avgGrade = totalDist > 0 ? weightedGrade / totalDist : 0;
                    
                    groupedSections.push({
                        distance: totalDist,
                        elevation: totalEle,
                        grade: avgGrade
                    });
                }
            }
            
            const container = document.getElementById('climb-detail-svg');
            const isMobile = window.innerWidth <= 768;
            const height = isMobile ? 220 : 220;
            const margin = { top: 10, right: isMobile ? 48 : 80, bottom: isMobile ? 32 : 50, left: isMobile ? 42 : 80 };
            // Use parent width - don't rely on container.clientWidth which may also be 0
            const width = (container.parentElement ? container.parentElement.clientWidth : 0) || window.innerWidth || 800;
            // Set SVG size explicitly via attributes so layout is always correct regardless of CSS timing
            const svg = d3.select('#climb-detail-svg')
                .attr('width', width)
                .attr('height', height)
                .attr('viewBox', `0 0 ${width} ${height}`);
            svg.selectAll('*').remove();
            const chartWidth = width - margin.left - margin.right;
            const chartHeight = height - margin.top - margin.bottom;
            
            document.getElementById('climb-detail-title').textContent = 
                `Salita ${climbIndex + 1} - ${climb.distance.toFixed(2)} km, ${climb.elevation.toFixed(0)} m, ${climb.avgGrade.toFixed(1)}%`;
            
            // Prepara i dati - USA ALTITUDINI REALI non cumulative
            const sectionData = [];
            
            for (let i = 0; i < groupedSections.length; i++) {
                const section = groupedSections[i];
                
                // Trova gli indici delle sezioni originali
                let sectionStartIdx, sectionEndIdx;
                
                if (numBlocks >= totalSections) {
                    // Usa tutte le sezioni originali
                    const origSection = climbSections[i];
                    sectionStartIdx = origSection.startIndex;
                    sectionEndIdx = origSection.endIndex;
                } else {
                    // Trova l'intervallo per questo blocco raggruppato
                    const step = totalSections / numBlocks;
                    const startSectionIdx = Math.floor(i * step);
                    let endSectionIdx = Math.min(Math.floor((i + 1) * step) - 1, totalSections - 1);
                    
                    // FORZA l'ultimo blocco ad arrivare fino alla fine
                    if (i === groupedSections.length - 1) {
                        endSectionIdx = totalSections - 1;
                    }
                    
                    sectionStartIdx = climbSections[startSectionIdx].startIndex;
                    sectionEndIdx = climbSections[endSectionIdx].endIndex;
                }
                
                // Ottieni altitudini reali dai punti GPS
                const startEle = routeData.points[sectionStartIdx].ele;
                
                // Per l'ultimo blocco, usa SEMPRE climb.endIndex
                const actualEndIdx = (i === groupedSections.length - 1) ? climb.endIndex : sectionEndIdx;
                const endEle = routeData.points[actualEndIdx].ele;
                
                const startDist = (routeData.points[sectionStartIdx].dist - routeData.points[climb.startIndex].dist) / 1000;
                let endDist = (routeData.points[actualEndIdx].dist - routeData.points[climb.startIndex].dist) / 1000;
                
                // FORZA l'ultimo blocco ad arrivare esattamente a climb.distance
                if (i === groupedSections.length - 1) {
                    endDist = climb.distance;
                }
                
                sectionData.push({
                    index: i,
                    startDist: startDist,
                    endDist: endDist,
                    startEle: startEle,
                    endEle: endEle,
                    grade: section.grade,
                    distance: section.distance / 1000
                });
            }
            
            const totalDist = climb.distance; // Usa la lunghezza TOTALE della salita per riempire tutto
            const minEle = Math.min(...sectionData.map(s => Math.min(s.startEle, s.endEle)));
            const maxEle = Math.max(...sectionData.map(s => Math.max(s.startEle, s.endEle)));
            const eleRange = maxEle - minEle;
            
            // SCALES - USA TUTTA LA LARGHEZZA con la distanza totale della salita
            const xScale = d3.scaleLinear()
                .domain([0, totalDist])
                .range([0, chartWidth]);
            
            const yScale = d3.scaleLinear()
                .domain([minEle - eleRange * 0.05, maxEle + eleRange * 0.1])
                .range([chartHeight, 0]);
            
            const g = svg.append('g')
                .attr('transform', `translate(${margin.left},${margin.top})`);
            
            // Background
            const bgGradient = svg.append('defs')
                .append('linearGradient')
                .attr('id', 'bgGradient')
                .attr('x1', '0%').attr('y1', '0%')
                .attr('x2', '0%').attr('y2', '100%');
            
            bgGradient.append('stop')
                .attr('offset', '0%')
                .attr('stop-color', '#ffffff');
            
            bgGradient.append('stop')
                .attr('offset', '100%')
                .attr('stop-color', '#ffffff');
            
            g.append('rect')
                .attr('width', chartWidth)
                .attr('height', chartHeight)
                .attr('fill', 'url(#bgGradient)');
            
            // Clip-path per evitare che il grafico esca dall'area
            svg.select('defs').append('clipPath')
                .attr('id', 'chart-clip')
                .append('rect')
                .attr('x', 0)
                .attr('y', 0)
                .attr('width', chartWidth)
                .attr('height', chartHeight);
            
            // Gruppo con clip-path per tutti gli elementi del grafico
            const clippedG = g.append('g')
                .attr('clip-path', 'url(#chart-clip)');
            
            // Parametri 3D
            const depth = 35;
            const perspectiveAngle = 15;
            const offsetX = depth * Math.cos(perspectiveAngle * Math.PI / 180);
            const offsetY = depth * Math.sin(perspectiveAngle * Math.PI / 180);
            
            // Disegna ogni blocco stile Parlasco (profilo continuo pulito)
            sectionData.forEach((section, idx) => {
                const color = getGradientColor(section.grade);
                
                const x1 = xScale(section.startDist);
                const x2 = xScale(section.endDist);
                const y1 = yScale(section.startEle);
                const y2 = yScale(section.endEle);
                
                // Per l'ULTIMO blocco, estendi x2 fino al bordo (compensando l'offset 3D)
                const x2Final = (idx === sectionData.length - 1) ? x2 + offsetX : x2;
                
                // FACCIA FRONTALE - tutto il blocco colorato
                const frontPath = `M ${x1},${chartHeight} L ${x1},${y1} L ${x2Final},${y2} L ${x2Final},${chartHeight} Z`;
                
                clippedG.append('path')
                    .attr('d', frontPath)
                    .attr('fill', color)
                    .attr('stroke', 'none');
                
                // FACCIA SUPERIORE - più chiara
                const topPath = `M ${x1},${y1} L ${x2Final},${y2} L ${x2Final - offsetX},${y2 - offsetY} L ${x1 - offsetX},${y1 - offsetY} Z`;
                
                clippedG.append('path')
                    .attr('d', topPath)
                    .attr('fill', d3.color(color).brighter(0.4))
                    .attr('stroke', 'none');
                
                // FACCIA LATERALE DESTRA solo per l'ULTIMO blocco
                if (idx === sectionData.length - 1) {
                    const rightSidePath = `M ${x2Final},${y2} L ${x2Final},${chartHeight} L ${x2Final - offsetX},${chartHeight - offsetY} L ${x2Final - offsetX},${y2 - offsetY} Z`;
                    
                    clippedG.append('path')
                        .attr('d', rightSidePath)
                        .attr('fill', d3.color(color).darker(1.0))
                        .attr('stroke', 'none');
                }
                
            });
            
            // PERCENTUALI IN BASSO: se un blocco è troppo stretto per la sua scritta,
            // si unisce ai successivi e si mostra la pendenza media dell'intero tratto
            const gradeSize = isMobile ? 10.5 : 12;
            const gradeFont = "'Barlow Condensed', 'Arial Narrow', sans-serif";
            const measure = document.createElement('canvas').getContext('2d');
            measure.font = `600 ${gradeSize}px ${gradeFont}`;
            const gradeText = group => {
                const length = group.reduce((sum, s) => sum + s.distance, 0);
                const grade = group.reduce((sum, s) => sum + s.grade * s.distance, 0) / (length || 1);
                return `${grade.toFixed(1)}%`;
            };
            const groupStart = group => xScale(group[0].startDist);
            const groupEnd = group => xScale(group[group.length - 1].endDist);
            
            const labelGroups = [];
            let pending = [];
            sectionData.forEach(section => {
                pending.push(section);
                if (measure.measureText(gradeText(pending)).width + 3 <= groupEnd(pending) - groupStart(pending)) {
                    labelGroups.push(pending);
                    pending = [];
                }
            });
            // l'eventuale coda entra nell'ultimo tratto
            if (pending.length) labelGroups.push((labelGroups.pop() || []).concat(pending));
            
            labelGroups.forEach(group => {
                g.append('text')
                    .attr('x', (groupStart(group) + groupEnd(group)) / 2)
                    .attr('y', chartHeight + Math.round(margin.bottom * 0.45))
                    .attr('text-anchor', 'middle')
                    .attr('fill', '#333')
                    .attr('font-family', gradeFont)
                    .attr('font-size', `${gradeSize}px`)
                    .attr('font-weight', 600)
                    .text(gradeText(group));
            });
            
            // Se qualche scritta copre più blocchi, dei trattini segnano i limiti dei tratti
            if (labelGroups.length < sectionData.length) {
                [groupStart(labelGroups[0]), ...labelGroups.map(groupEnd)].forEach(x => {
                    g.append('line')
                        .attr('x1', x).attr('x2', x)
                        .attr('y1', chartHeight).attr('y2', chartHeight + 5)
                        .attr('stroke', '#555')
                        .attr('stroke-width', 1);
                });
            }
            
            // MARKER DI DISTANZA ogni 500m + finale
            const markers = [];
            for (let dist = 0; dist <= totalDist; dist += 0.5) {
                if (dist <= totalDist) markers.push(dist);
            }
            if (markers[markers.length - 1] !== totalDist) {
                markers.push(totalDist);
            }
            
            const distHalf = dist => dist.toFixed(1).length * 2.6;
            const endLeft = xScale(totalDist) - distHalf(totalDist);
            let lastDistRight = -Infinity;
            
            markers.forEach(dist => {
                const x = xScale(dist);
                let ele = minEle;
                for (const section of sectionData) {
                    if (dist >= section.startDist && dist <= section.endDist) {
                        const ratio = (dist - section.startDist) / (section.endDist - section.startDist);
                        ele = section.startEle + ratio * (section.endEle - section.startEle);
                        break;
                    }
                }
                const y = yScale(ele);
                
                // Linea tratteggiata
                g.append('line')
                    .attr('x1', x).attr('y1', y)
                    .attr('x2', x).attr('y2', chartHeight)
                    .attr('stroke', '#aaa')
                    .attr('stroke-width', 1)
                    .attr('stroke-dasharray', '2,3')
                    .attr('opacity', 0.6);
                
                // Label distanza
                if (dist !== totalDist && (x - distHalf(dist) < lastDistRight + 4 || x + distHalf(dist) + 4 > endLeft)) return;
                lastDistRight = x + distHalf(dist);
                g.append('text')
                    .attr('x', x)
                    .attr('y', chartHeight + Math.round(margin.bottom * 0.79))
                    .attr('text-anchor', 'middle')
                    .attr('fill', '#888')
                    .attr('font-size', '9px')
                    .text(dist.toFixed(1));
            });
            
            // SCALA GRADIENTE a destra
            const legendWidth = isMobile ? 14 : 20;
            const legendHeight = isMobile ? 100 : 120;
            const legendX = chartWidth + (isMobile ? 8 : 20);
            const legendY = (chartHeight - legendHeight) / 2;
            
            // Crea gradiente per la legenda
            const legendGradient = svg.select('defs').append('linearGradient')
                .attr('id', 'legendGradient')
                .attr('x1', '0%').attr('y1', '100%')
                .attr('x2', '0%').attr('y2', '0%');
            
            // Aggiungi colori della scala
            const gradientStops = [
                { offset: 0, grade: -5 },
                { offset: 20, grade: 0 },
                { offset: 40, grade: 3 },
                { offset: 60, grade: 6 },
                { offset: 80, grade: 10 },
                { offset: 100, grade: 15 }
            ];
            
            gradientStops.forEach(stop => {
                legendGradient.append('stop')
                    .attr('offset', `${stop.offset}%`)
                    .attr('stop-color', getGradientColor(stop.grade));
            });
            
            // Disegna rettangolo legenda
            g.append('rect')
                .attr('x', legendX)
                .attr('y', legendY)
                .attr('width', legendWidth)
                .attr('height', legendHeight)
                .attr('fill', 'url(#legendGradient)')
                .attr('stroke', '#999')
                .attr('stroke-width', 1);
            
            // Aggiungi etichette percentuali
            const legendLabels = [
                { y: legendY + legendHeight, text: '0%' },
                { y: legendY + legendHeight * 0.67, text: '5%' },
                { y: legendY + legendHeight * 0.33, text: '10%' },
                { y: legendY, text: '15%+' }
            ];
            
            legendLabels.forEach(label => {
                g.append('text')
                    .attr('x', legendX + legendWidth + (isMobile ? 4 : 8))
                    .attr('y', label.y + 4)
                    .attr('fill', '#666')
                    .attr('font-size', isMobile ? '8px' : '10px')
                    .text(label.text);
            });
            
            // Titolo legenda
            g.append('text')
                .attr('x', legendX + legendWidth / 2)
                .attr('y', legendY - (isMobile ? 6 : 10))
                .attr('text-anchor', 'middle')
                .attr('fill', '#444')
                .attr('font-size', isMobile ? '8px' : '10px')
                .attr('font-weight', 'bold')
                .text('Pendenza');
            
            // Asse Y
            const yAxis = d3.axisLeft(yScale)
                .ticks(isMobile ? 4 : 6)
                .tickFormat(d => Math.round(d) + ' m');
            
            g.append('g')
                .call(yAxis)
                .style('font-size', isMobile ? '8px' : '10px');
            
            // Linea base
            g.append('line')
                .attr('x1', 0).attr('y1', chartHeight)
                .attr('x2', chartWidth).attr('y2', chartHeight)
                .attr('stroke', '#333')
                .attr('stroke-width', 2);
            
            document.getElementById('climb-detail-chart').classList.add('active');
            if (typeof updateClimbPrediction === 'function') updateClimbPrediction(climb);
        }
        
        // Event listener per lo slider
        document.addEventListener('DOMContentLoaded', () => {
            const slider = document.getElementById('sections-slider');
            if (slider) {
                slider.addEventListener('input', (e) => {
                    document.getElementById('slider-value').textContent = e.target.value;
                    if (currentClimbData) {
                        drawClimbDetailChart(
                            currentClimbData.climb, 
                            currentClimbData.climbIndex, 
                            currentClimbData.sections
                        );
                    }
                });
                // Rotella attiva su tutto il controllo (etichetta, slider, valore), non solo sul pallino
                (slider.parentElement || slider).addEventListener('wheel', (e) => {
                    e.preventDefault();
                    const delta = e.deltaY < 0 ? 1 : -1;
                    const newVal = Math.min(slider.max, Math.max(slider.min, parseInt(slider.value) + delta));
                    if (newVal !== parseInt(slider.value)) {
                        slider.value = newVal;
                        slider.dispatchEvent(new Event('input'));
                    }
                }, { passive: false });
            }
        });
