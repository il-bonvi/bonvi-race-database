
        // Larghezza del viewBox: 900, ma più larga se il grafico altrimenti supererebbe in altezza
        // metà finestra (o 445 px, come con la pagina a 1400 px). Così sugli schermi grandi si allunga senza ingrandirsi.
        function elevationViewWidth(container) {
            const maxH = Math.min(window.innerHeight * 0.5, 445);
            return Math.max(900, Math.round((container.clientWidth || 0) * 290 / maxH));
        }

        let _elevResizeTimer = null;
        window.addEventListener('resize', () => {
            clearTimeout(_elevResizeTimer);
            _elevResizeTimer = setTimeout(() => {
                const el = document.getElementById('elevation-chart');
                if (el && routeData && window._elevW && elevationViewWidth(el) !== window._elevW) {
                    buildElevationChart(window._currentZoomDomain);
                }
            }, 200);
        });

              function buildElevationChart(zoomDomain) {
            window._currentZoomDomain = zoomDomain || null;
            const pts = routeData.points;
            if (!pts || pts.length < 2) return;

            const container = document.getElementById('elevation-chart');
            container.innerHTML = '';

            // Rimuovi marker precedenti dalla mappa
            if (_hoverMapMarker) { map.removeLayer(_hoverMapMarker); _hoverMapMarker = null; }
            if (_zoomStartMarker) { map.removeLayer(_zoomStartMarker); _zoomStartMarker = null; }
            if (_zoomEndMarker)   { map.removeLayer(_zoomEndMarker);   _zoomEndMarker = null; }

            const totalW = elevationViewWidth(container);
            window._elevW = totalW;
            container.style.aspectRatio = `${totalW} / 290`;
            const totalH = 290;
            const margin = { top: 20, right: 30, bottom: 50, left: 60 };
            const W = totalW - margin.left - margin.right;
            const H = totalH - margin.top - margin.bottom;

            // Dati: dist in km, ele in m
            const ptDistances = pts.map(p => p.dist);
            const smEleFull = smoothByDistance(pts.map(p => p.ele), ptDistances, smoothingRadiusMeters());
            const fullData = pts.map((p, i) => ({ dist: p.dist / 1000, ele: p.ele, eleSmooth: smEleFull[i] }));
            const fullMaxDist = d3.max(fullData, d => d.dist);
            const isZoomed = !!zoomDomain;

            // Filtro dati per il dominio attuale
            const [d0, d1] = zoomDomain || [0, fullMaxDist];
            const data = fullData.filter(d => d.dist >= d0 && d.dist <= d1);
            if (data.length < 2) return;

            // Gradienti smoothed sull'intero dataset
            const rawG = [0];
            for (let i = 1; i < pts.length; i++) {
                const dDist = pts[i].dist - pts[i-1].dist;
                const dEle  = pts[i].ele  - pts[i-1].ele;
                rawG.push(dDist > 0 ? (dEle / dDist) * 100 : 0);
            }
            const smG = smoothByDistance(rawG, ptDistances, smoothingRadiusMeters());

            const xScale = d3.scaleLinear().domain([d0, d1]).range([0, W]);

            // Calculate Y scale with intelligent aspect ratio (Intervals.icu approach)
            // This ensures consistent elevation visualization regardless of elevation gain
            const elevations = data.map(d => d.eleSmooth);
            const minEle = Math.min(...elevations);
            const maxEle = Math.max(...elevations);

            // Elevation gain calculation
            const elevationGain = maxEle - minEle;

            // PADDING: fixed values, but smart about going negative
            const paddingTop = 300;    // fixed +300m
            const paddingBottom = minEle >= 100 ? 80 : Math.max(0, minEle * 0.5);

            // Y RANGE: based on actual elevation gain
            // rangeY ≈ max(elevGain × 1.5, elevGain + 300)
            const rangeY_base = Math.max(elevationGain * 1.5, elevationGain + 300);
            const rangeY_final = rangeY_base + paddingBottom + paddingTop;

            // ROUND values to nice numbers (no 137m nonsense)
            const roundTo = 50;
            const yMin = Math.floor((minEle - paddingBottom) / roundTo) * roundTo;
            const yMaxRaw = Math.ceil((yMin + rangeY_final) / roundTo) * roundTo;
            // Cap yMax relativo a maxEle: non più di paddingTop sopra la quota massima
            const yMaxCap = Math.ceil((maxEle + paddingTop) / roundTo) * roundTo;
            const yMax = Math.min(yMaxRaw, yMaxCap);

            const yScale = d3.scaleLinear()
                .domain([yMin, yMax])
                .range([H, 0]);

            const svg = d3.select(container).append('svg')
                .attr('viewBox', `0 0 ${totalW} ${totalH}`)
                .attr('preserveAspectRatio', 'xMidYMid meet')
                .style('width', '100%')
                .style('height', 'auto')
                .style('display', 'block')
                .style('vertical-align', 'bottom');

            // Clip-path per non sforare
            svg.append('defs').append('clipPath').attr('id', 'elev-clip')
                .append('rect').attr('width', W).attr('height', H);

            const g = svg.append('g')
                .attr('transform', `translate(${margin.left},${margin.top})`);

            // Assi
            const xAxisG = g.append('g').attr('transform', `translate(0,${H})`);
            xAxisG.call(d3.axisBottom(xScale).ticks(10).tickFormat(d => d.toFixed(1) + ' km'))
                .selectAll('text').style('font-size', '11px');

            const yAxisG = g.append('g');
            yAxisG.call(d3.axisLeft(yScale).ticks(6).tickFormat(d => d + ' m'))
                .selectAll('text').style('font-size', '11px');

            g.append('text').attr('transform', 'rotate(-90)')
                .attr('x', -H/2).attr('y', -48)
                .attr('text-anchor', 'middle')
                .style('font-size', '11px').style('fill', '#6b7280').text('m');

            // Griglia
            const gridG = g.append('g').attr('class', 'grid');
            gridG.call(d3.axisLeft(yScale).ticks(6).tickSize(-W).tickFormat(''))
                .selectAll('line').style('stroke', '#e5e7eb').style('stroke-dasharray', '3,3');
            gridG.select('.domain').remove();

            // Area + linea colorate — solo punti nel range visibile
            const chartG = g.append('g').attr('clip-path', 'url(#elev-clip)');

            // ── DOWNSAMPLING INTELLIGENTE ──
            // Se il dataset è grande e non zoomato, riduci i punti preservando la forma
            const displayData = getDisplayData(fullData, isZoomed);

            // Indici nel dataset di display corrispondenti al range
            const startDisplayIdx = displayData.findIndex(d => d.dist >= d0);
            const endDisplayIdx   = displayData.findIndex(d => d.dist >  d1);
            const displayEnd = endDisplayIdx === -1 ? displayData.length : endDisplayIdx;

            // Crea una mappa per interpolazione rapida dei gradienti (usa fullData)
            function getGradientAtDist(targetDist) {
                let lo = 0, hi = fullData.length - 1;
                while (lo < hi - 1) {
                    const mid = (lo + hi) >> 1;
                    if (fullData[mid].dist < targetDist) lo = mid; else hi = mid;
                }
                const closest = Math.abs(fullData[lo].dist - targetDist) < Math.abs(fullData[hi].dist - targetDist) ? lo : hi;
                return smG[closest];
            }

            const displayEndExt = Math.min(displayEnd + 1, displayData.length - 1);
            for (let i = Math.max(1, startDisplayIdx); i <= displayEndExt; i++) {
                const p1 = displayData[i-1], p2 = displayData[i];
                const color = getGradientColor(getGradientAtDist(p2.dist));
                const path = `M${xScale(p1.dist)},${yScale(p1.eleSmooth)} L${xScale(p2.dist)},${yScale(p2.eleSmooth)} L${xScale(p2.dist)},${H} L${xScale(p1.dist)},${H} Z`;
                chartG.append('path').attr('d', path).attr('fill', color).attr('opacity', 0.7).style('pointer-events','none');
                chartG.append('line')
                    .attr('x1', xScale(p1.dist)).attr('y1', yScale(p1.eleSmooth))
                    .attr('x2', xScale(p2.dist)).attr('y2', yScale(p2.eleSmooth))
                    .attr('stroke', color).attr('stroke-width', 1.5).style('pointer-events','none');
            }

            // ── Reset button rimosso — doppio clic per reset ──
            container.style.position = 'relative';
            if (isZoomed) {
                // Hint testuale piccolo
                const hint = document.createElement('div');
                hint.textContent = 'Doppio clic per reset zoom';
                hint.style.cssText = 'position:absolute;top:calc(var(--elev-hidden-h, 0px) + 6px);right:8px;font-size:10px;color:#9ca3af;font-family:Inter,sans-serif;pointer-events:none;';
                container.appendChild(hint);
            }

            // ── Tooltip e hover ──
            // Riusa tooltip esistente se già nel DOM (evita duplicati su rebuild)
            let tooltip = document.getElementById('elev-hover-tooltip');
            if (!tooltip) {
                tooltip = document.createElement('div');
                tooltip.id = 'elev-hover-tooltip';
                tooltip.style.cssText = 'position:fixed;pointer-events:none;display:none;background:rgba(15,15,15,0.92);color:#fff;padding:6px 12px;border-radius:6px;font-size:13px;font-weight:500;font-family:Inter,sans-serif;z-index:99999;white-space:nowrap;box-shadow:0 2px 10px rgba(0,0,0,0.35);border-left:3px solid #fc5200;';
                document.body.appendChild(tooltip);
            }
            tooltip.style.display = 'none'; // nascondi sempre al rebuild

            const hoverLine = g.append('line')
                .attr('y1', 0).attr('y2', H)
                .attr('stroke', '#555').attr('stroke-width', 1)
                .attr('stroke-dasharray', '4,3').attr('opacity', 0)
                .style('pointer-events', 'none');

            const hoverDot = g.append('circle')
                .attr('r', 5).attr('fill', '#fc5200')
                .attr('stroke', '#fff').attr('stroke-width', 2)
                .attr('opacity', 0).style('pointer-events', 'none');

            // Marker mappa hover (globale)
            _hoverMapMarker = L.circleMarker([0,0], {
                radius: 8, color: '#fc5200', fillColor: '#fc5200',
                fillOpacity: 0.9, weight: 2, opacity: 0
            }).addTo(map);

            // Marker inizio/fine zoom sulla mappa
            if (isZoomed) {
                // Trova i punti GPS corrispondenti a d0 e d1
                const startZoomIdx = fullData.findIndex(d => d.dist >= d0);
                let endZoomIdx = fullData.findIndex(d => d.dist >= d1);
                if (endZoomIdx === -1) endZoomIdx = fullData.length - 1;

                const spGPS = routeData.points[startZoomIdx];
                const epGPS = routeData.points[endZoomIdx];

                const zoomIconStart = L.divIcon({
                    className: '',
                    html: `<div style="width:12px;height:12px;background:#3b82f6;border:2px solid #fff;border-radius:50%;box-shadow:0 1px 4px rgba(0,0,0,0.5)"></div>`,
                    iconSize: [12, 12], iconAnchor: [6, 6]
                });
                const zoomIconEnd = L.divIcon({
                    className: '',
                    html: `<div style="width:12px;height:12px;background:#8b5cf6;border:2px solid #fff;border-radius:50%;box-shadow:0 1px 4px rgba(0,0,0,0.5)"></div>`,
                    iconSize: [12, 12], iconAnchor: [6, 6]
                });

                _zoomStartMarker = L.marker([spGPS.lat, spGPS.lon], { icon: zoomIconStart })
                    .addTo(map)
                    .bindTooltip(`Inizio selezione: ${d0.toFixed(2)} km`, { permanent: false });
                _zoomEndMarker = L.marker([epGPS.lat, epGPS.lon], { icon: zoomIconEnd })
                    .addTo(map)
                    .bindTooltip(`Fine selezione: ${d1.toFixed(2)} km`, { permanent: false });

                // Centra mappa sul tratto selezionato
                const zoomBounds = routeData.points
                    .slice(startZoomIdx, endZoomIdx + 1)
                    .map(p => [p.lat, p.lon]);
                map.fitBounds(zoomBounds, { padding: [40, 40] });
            }

            // Funzione condivisa per aggiornare hover
            function updateHover(clientX, clientY, svgX) {
                const dist = xScale.invert(svgX);
                // Binary search su fullData
                let lo = 0, hi = fullData.length - 1;
                while (lo < hi - 1) {
                    const mid = (lo + hi) >> 1;
                    if (fullData[mid].dist < dist) lo = mid; else hi = mid;
                }
                const ptIdx = Math.abs(fullData[lo].dist - dist) < Math.abs(fullData[hi].dist - dist) ? lo : hi;
                const pt = fullData[ptIdx];

                // Solo se il punto è nel range visibile
                if (pt.dist < d0 || pt.dist > d1) return;

                const cx = xScale(pt.dist), cy = yScale(pt.eleSmooth);
                hoverLine.attr('x1', cx).attr('x2', cx).attr('opacity', 0.7);
                hoverDot.attr('cx', cx).attr('cy', cy).attr('opacity', 1);

                // Gradiente smoothed al punto corrente
                const grade = smG[ptIdx];
                const gradeColor = getGradientColor(grade);
                const gradeSign = grade > 0.05 ? '+' : '';
                const gradeBadge = `<span style="display:inline-block;padding:1px 6px;border-radius:3px;background:${gradeColor};color:#fff;font-size:11px;font-weight:700;margin-left:6px;">${gradeSign}${grade.toFixed(1)}%</span>`;

                tooltip.innerHTML = '↑ <b>' + pt.ele.toFixed(0) + ' m</b> &nbsp;·&nbsp; ' + pt.dist.toFixed(2) + ' km' + gradeBadge;
                tooltip.style.display = 'block';
                let tx = clientX + 16, ty = clientY - 38;
                if (tx + 200 > window.innerWidth) tx = clientX - 210;
                if (ty < 0) ty = clientY + 12;
                tooltip.style.left = tx + 'px';
                tooltip.style.top  = ty + 'px';

                const gp = routeData.points[ptIdx];
                _hoverMapMarker.setLatLng([gp.lat, gp.lon]);
                _hoverMapMarker.setStyle({ opacity: 1, fillOpacity: 0.9 });
            }

            function clearHover() {
                hoverLine.attr('opacity', 0);
                hoverDot.attr('opacity', 0);
                tooltip.style.display = 'none';
                if (_hoverMapMarker) _hoverMapMarker.setStyle({ opacity: 0, fillOpacity: 0 });
            }

            // Esponi hover per touch mobile
            window._updateElevHover = updateHover;
            window._clearElevHover = clearHover;

            // ── Pannello statistiche selezione ──
            const selPanel = document.createElement('div');
            selPanel.style.cssText = 'position:absolute;top:calc(var(--elev-hidden-h, 0px) + 8px);left:50%;transform:translateX(-50%);display:none;background:rgba(15,15,15,0.92);color:#fff;padding:7px 16px;border-radius:8px;font-size:13px;font-family:Inter,sans-serif;z-index:9999;white-space:nowrap;box-shadow:0 2px 10px rgba(0,0,0,0.35);gap:18px;align-items:center;pointer-events:none;';
            container.appendChild(selPanel);

            function showSelectionStats(x0, x1) {
                const selD0 = xScale.invert(Math.min(x0, x1));
                const selD1 = xScale.invert(Math.max(x0, x1));

                let i0 = fullData.findIndex(d => d.dist >= selD0);
                let i1 = fullData.findIndex(d => d.dist >= selD1);
                if (i0 < 0) i0 = 0;
                if (i1 < 0) i1 = fullData.length - 1;
                if (i1 <= i0) return;

                const distKm = selD1 - selD0;
                let gain = 0, loss = 0;
                for (let i = i0 + 1; i <= i1; i++) {
                    const dEle = fullData[i].ele - fullData[i-1].ele;
                    if (dEle > 0) gain += dEle; else loss += Math.abs(dEle);
                }
                const distM = distKm * 1000;
                const netEle = fullData[i1].ele - fullData[i0].ele;
                const avgGrade = distM > 0 ? (netEle / distM) * 100 : 0;
                const gradeSign = avgGrade > 0 ? '+' : '';
                const gradeColor = getGradientColor(avgGrade);

                // Aggiorna pannello flottante sopra il chart
                selPanel.style.display = 'flex';
                selPanel.innerHTML = `
                    <span>📏 <b>${distKm.toFixed(2)} km</b></span>
                    <span style="color:#aaa">|</span>
                    <span>↑ <b style="color:#4ade80">+${gain.toFixed(0)} m</b></span>
                    <span style="color:#aaa">|</span>
                    <span>↓ <b style="color:#60a5fa">-${loss.toFixed(0)} m</b></span>
                    <span style="color:#aaa">|</span>
                    <span>⛰ <b style="color:${gradeColor}">${gradeSign}${avgGrade.toFixed(1)}%</b> media</span>
                `;

                // Aggiorna anche la barra sotto il grafico
                const label = document.getElementById('sel-label');
                if (label) label.style.display = 'none';
                const sd = document.getElementById('sel-dist');
                const sg = document.getElementById('sel-gain');
                const sl = document.getElementById('sel-loss');
                const sgr = document.getElementById('sel-grade');
                if (sd) { sd.style.display = 'inline'; document.getElementById('sel-dist-val').textContent = distKm.toFixed(2) + ' km'; }
                if (sg) { sg.style.display = 'inline'; document.getElementById('sel-gain-val').textContent = '+' + gain.toFixed(0) + ' m'; }
                if (sl) { sl.style.display = 'inline'; document.getElementById('sel-loss-val').textContent = '-' + loss.toFixed(0) + ' m'; }
                if (sgr) { sgr.style.display = 'inline'; document.getElementById('sel-grade-val').style.color = gradeColor; document.getElementById('sel-grade-val').textContent = gradeSign + avgGrade.toFixed(1) + '%'; }
            }

            // ── Brush per drag-to-zoom ──
            const brushG = g.append('g').attr('class', 'brush');
            let isBrushing = false;

            const brush = d3.brushX()
                .extent([[0, 0], [W, H]])
                .on('start', () => { isBrushing = true; tooltip.style.display = 'none'; })
                .on('brush', function(event) {
                    if (!event.selection) return;
                    showSelectionStats(event.selection[0], event.selection[1]);
                })
                .on('end', function(event) {
                    isBrushing = false;
                    selPanel.style.display = 'none'; // nasconde pannello flottante
                    if (!event.selection) return;
                    const [x0, x1] = event.selection;
                    const newD0 = xScale.invert(x0);
                    const newD1 = xScale.invert(x1);
                    brushG.call(brush.move, null);
                    if (newD1 - newD0 > 0.1) buildElevationChart([newD0, newD1]);
                });

            brushG.call(brush);

            // Stile brush
            brushG.select('.selection')
                .style('fill', 'rgba(252,82,0,0.15)')
                .style('stroke', '#fc5200')
                .style('stroke-width', '1px');

            // Doppio clic = reset zoom
            brushG.on('dblclick', function() {
                buildElevationChart(null);
            });

            // ── Esponi scale per il marker SV ──
            window._elevXScale = xScale;
            window._elevYScale = yScale;
            window._elevG = g;
            window._elevMargin = margin;
            window._elevMaxEle = maxEle;
            updateElevStickyOffset();

            // ── Click destro sull'altimetria → apre pannello SV (solo desktop) ──
            const svgNode = svg.node();
            svgNode.removeEventListener('contextmenu', svgNode._svContextMenu || null);
            svgNode._svContextMenu = function(event) {
                // Ignora completamente su touch/mobile
                if (event.pointerType === 'touch') { event.preventDefault(); return; }
                event.preventDefault();
                event.stopPropagation();
                const rect = svgNode.getBoundingClientRect();
                const scaleX = window._elevW / (rect.width || window._elevW);
                const mx = (event.clientX - rect.left) * scaleX - margin.left;
                if (mx < 0 || mx > W) return;
                const distKm = xScale.invert(mx);
                const point = window._findNearestPointByDist && window._findNearestPointByDist(distKm);
                if (point && window._openSVPanel) window._openSVPanel(point);
            };
            svgNode.addEventListener('contextmenu', svgNode._svContextMenu);



            // Hover — solo mouse, mai touch
            brushG.on('mousemove', function(event) {
                if (isBrushing) return;
                // Blocca qualsiasi evento touch simulato come mouse
                if (event.pointerType === 'touch' || event.pointerType === 'pen') return;
                if (event.sourceCapabilities && event.sourceCapabilities.firesTouchEvents) return;
                const [mx] = d3.pointer(event, g.node());
                updateHover(event.clientX, event.clientY, mx);
            })
            .on('mouseleave', function(event) {
                if (event.pointerType === 'touch' || event.pointerType === 'pen') return;
                clearHover();
            });

            // Blocca contextmenu da long-press mobile sull'SVG
            svgNode.addEventListener('contextmenu', function(e) { e.preventDefault(); }, { once: false });

            // Re-disegna i marker della salita selezionata dopo ogni zoom/reset
            redrawClimbElevationMarkers();
        }
