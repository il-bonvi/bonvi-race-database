        // ── Animazioni BRD: tracciato e altimetria si disegnano insieme ──
        // Agganci alle funzioni core (i core restano invariati).
        let _disegnoFatto = window.matchMedia('(prefers-reduced-motion: reduce)').matches || !window.IntersectionObserver;
        let _disegnoAttesa = false;
        let _disegnoP = 0;

        // Nasconde tracciato e profilo fin da subito: Leaflet li disegna dopo, al centraggio
        if (!_disegnoFatto) document.body.classList.add('brd-disegno-attesa');

        function applicaDisegno(p) {
            const chart = document.querySelector('#elevation-chart g[clip-path]');
            if (chart) chart.style.clipPath = p < 1 ? `inset(0 ${(1 - p) * 100}% 0 0)` : '';
            const punti = routeData && routeData.points;
            if (!punti || !_gradientLayers.length) return;
            const limite = punti[punti.length - 1].dist * p;
            _gradientLayers.forEach((l, i) => {
                if (l._path) l._path.style.display = (p >= 1 || punti[i + 1].dist <= limite) ? '' : 'none';
            });
        }

        function preparaDisegno() {
            if (_disegnoFatto) return;
            applicaDisegno(_disegnoP);
            const el = document.getElementById('map');
            if (_disegnoAttesa || !el) return;
            _disegnoAttesa = true;
            new IntersectionObserver((voci, obs) => {
                if (!voci.some(v => v.isIntersecting)) return;
                obs.disconnect();
                let inizio = 0;
                // Attesa: comparsa del pannello e centratura della mappa
                setTimeout(() => requestAnimationFrame(function passo(t) {
                    if (!inizio) inizio = t;
                    const x = Math.min((t - inizio) / 1320, 1);
                    _disegnoP = x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2;
                    applicaDisegno(_disegnoP);
                    document.body.classList.remove('brd-disegno-attesa');
                    if (x < 1) requestAnimationFrame(passo); else _disegnoFatto = true;
                }), 300);
            }, { threshold: 0.3 }).observe(el);
        }

        const _buildElevationBase = buildElevationChart;
        buildElevationChart = function (...args) {
            const out = _buildElevationBase.apply(this, args);
            preparaDisegno();
            return out;
        };
        const _drawRouteBase = drawGradientPolyline;
        drawGradientPolyline = function (...args) {
            const out = _drawRouteBase.apply(this, args);
            preparaDisegno();
            return out;
        };

        function escapeXml(value) {
            return String(value)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&apos;');
        }

        function buildGpxContent(points, title) {
            const trackName = escapeXml(title || 'Percorso');
            const trkpts = (points || [])
                .map((point) => {
                    const lat = Number(point.lat);
                    const lon = Number(point.lon);
                    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return '';

                    const ele = Number(point.ele);
                    const eleNode = Number.isFinite(ele) ? `\n        <ele>${ele.toFixed(1)}</ele>` : '';

                    return `      <trkpt lat="${lat.toFixed(6)}" lon="${lon.toFixed(6)}">${eleNode}\n      </trkpt>`;
                })
                .filter(Boolean)
                .join('\n');

            return `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Race DB" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata>
    <name>${trackName}</name>
  </metadata>
  <trk>
    <name>${trackName}</name>
    <trkseg>
${trkpts}
    </trkseg>
  </trk>
</gpx>`;
        }

        function downloadCurrentRouteAsGpx() {
            const sourceRoute = routeData || baseRouteData;
            if (!sourceRoute || !Array.isArray(sourceRoute.points) || sourceRoute.points.length === 0) {
                return;
            }

            const sourceName = (window._gpxFileName || document.title || 'percorso').replace(/\.[^.]+$/, '');
            const title = document.querySelector('h1')?.textContent?.trim() || sourceName;
            const gpxText = buildGpxContent(sourceRoute.points, title);
            const blob = new Blob([gpxText], { type: 'application/gpx+xml;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `${sourceName}.gpx`;
            document.body.appendChild(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(url), 0);
        }

        function normalizeLapsValue(raw, fallback = 1) {
            const parsed = parseInt(raw, 10);
            if (!Number.isFinite(parsed) || parsed < 1) return fallback;
            return parsed;
        }

        function inferLapsFromRaceTotals(singleLapData) {
            const declaredLaps = normalizeLapsValue(window._laps, 1);
            if (declaredLaps > 1) return declaredLaps;

            const lapKm = singleLapData?.distance;
            const lapElev = singleLapData?.elevationGain;
            const totalKm = parseFloat(window._raceDistanceKm);
            const totalElev = parseFloat(window._raceElevationGain);

            const inferFromRatio = (total, lap, tolerance = 0.2) => {
                if (!Number.isFinite(total) || !Number.isFinite(lap) || total <= 0 || lap <= 0) return 1;
                const ratio = total / lap;
                const rounded = Math.round(ratio);
                if (rounded < 2) return 1;
                if (Math.abs(ratio - rounded) <= tolerance) return rounded;
                return 1;
            };

            const inferredByKm = inferFromRatio(totalKm, lapKm, 0.25);
            if (inferredByKm > 1) return inferredByKm;

            const inferredByElev = inferFromRatio(totalElev, lapElev, 0.35);
            if (inferredByElev > 1) return inferredByElev;

            return 1;
        }

        function buildMultiLapRouteData(singleLapData, laps) {
            const safeLaps = Math.max(1, normalizeLapsValue(laps, 1));
            const lapDistanceMeters = singleLapData.distance * 1000;
            const lapPoints = singleLapData.points || [];

            if (safeLaps === 1 || lapPoints.length === 0) {
                return {
                    ...singleLapData,
                    points: lapPoints.map((p) => ({ ...p }))
                };
            }

            const repeatedPoints = [];
            for (let lap = 0; lap < safeLaps; lap++) {
                for (let i = 0; i < lapPoints.length; i++) {
                    if (lap > 0 && i === 0) continue;
                    const p = lapPoints[i];
                    repeatedPoints.push({
                        ...p,
                        dist: p.dist + (lap * lapDistanceMeters)
                    });
                }
            }

            return {
                ...singleLapData,
                points: repeatedPoints,
                distance: singleLapData.distance * safeLaps,
                elevationGain: singleLapData.elevationGain * safeLaps
            };
        }

        function setupLapsVisualizer() {
            const wrap = document.getElementById('laps-visualizer');
            const select = document.getElementById('laps-view-select');
            const note = document.getElementById('laps-view-note');
            if (!wrap || !select || !note) return;

            const maxLaps = Math.max(1, normalizeLapsValue(window._laps, 1));
            if (maxLaps <= 1) {
                wrap.style.display = 'none';
                return;
            }

            wrap.style.display = 'flex';
            select.innerHTML = '';

            const optOne = document.createElement('option');
            optOne.value = '1';
            optOne.textContent = '1 giro';
            select.appendChild(optOne);

            const optMax = document.createElement('option');
            optMax.value = String(maxLaps);
            optMax.textContent = `${maxLaps} giri (completo)`;
            select.appendChild(optMax);

            if (!select.dataset.bound) {
                select.addEventListener('change', (event) => {
                    const selected = normalizeLapsValue(event.target.value, 1);
                    applyDisplayLaps(selected);
                });
                select.dataset.bound = '1';
            }

            // Default: mostra tutti i giri (gara completa) invece del singolo giro
            select.value = String(maxLaps);
        }

        function applyDisplayLaps(rawLaps) {
            if (!baseRouteData) return;

            const maxLaps = Math.max(1, normalizeLapsValue(window._laps, 1));
            const requested = normalizeLapsValue(rawLaps, 1);
            const displayLaps = requested >= maxLaps ? maxLaps : 1;
            window._displayLaps = displayLaps;

            routeData = buildMultiLapRouteData(baseRouteData, displayLaps);
            updateStats();

            const select = document.getElementById('laps-view-select');
            if (select) select.value = String(displayLaps);

            if (map) {
                map.remove();
                map = null;
            }
            _gradientLayers = [];
            climbPolylines = [];
            _selectedClimbMarkers = null;

            setTimeout(() => {
                initMap(null);
            }, 80);
        }
        

        // Hook chiamato dal core (processRoute) quando i punti sono pronti
        function showRoute(singleLapRouteData, gpxText) {
            baseRouteData = singleLapRouteData;
            // Se il JSON non contiene "giri", prova a dedurli dai totali gara.
            window._laps = inferLapsFromRaceTotals(singleLapRouteData);

            dataContent.style.display = 'block';

            setupLapsVisualizer();
            applyDisplayLaps(window._laps || 1);
        }

        // ── AUTO-LOAD DA PARAMETRO URL (?gara=slug&base=/path) ───────────────────────
        (async function () {
            const searchParams = new URLSearchParams(location.search);
            const slug = searchParams.get('gara');
            const baseParam = searchParams.get('base') || '';
            const cacheBust = searchParams.get('v') || String(Date.now());
            function showLoadError(html) {
                const box = document.getElementById('load-error');
                if (!box) return;
                box.innerHTML = html;
                box.style.display = 'block';
            }

            if (!slug) {
                showLoadError('<div style="color:#6b7280;font-size:1rem;padding:1rem">Nessuna gara specificata.</div>');
                return;
            }

            try {
                const detailsPath = (baseParam ? baseParam + '/' : '') + 'gare-sorgenti/dettagli/' + slug + '.json?v=' + encodeURIComponent(cacheBust);
                const res = await fetch(detailsPath);
                if (!res.ok) throw new Error('HTTP ' + res.status);
                const gara = await res.json();

                // Imposta titolo pagina
                if (gara.titolo) {
                    document.title = gara.titolo + ' — gpx-report';
                    const h1 = document.querySelector('h1');
                    if (h1) h1.textContent = gara.titolo;
                }

                // Salva la velocità media della gara
                window._velocitaMedia = gara.velocita_media_kmh || null;
                
                // Salva il numero di giri. Il JSON di una tappa può non contenere "giri"
                // (vive nell'array "tappe" della corsa madre): in quel caso lo si legge da lì,
                // altrimenti una tappa a più giri verrebbe mostrata come "1 giro".
                let declaredLaps = parseInt(gara.giri, 10) || 0;
                if (!declaredLaps && gara.corsa_a_tappe_slug) {
                    try {
                        const pRes = await fetch((baseParam ? baseParam + '/' : '') + 'gare-sorgenti/dettagli/' + gara.corsa_a_tappe_slug + '.json?v=' + encodeURIComponent(cacheBust));
                        if (pRes.ok) {
                            const parent = await pRes.json();
                            const meta = (parent.tappe || []).find(t => t.slug === slug);
                            declaredLaps = parseInt(meta && meta.giri, 10) || 0;
                        }
                    } catch (e) { /* fallback: inferenza dai totali */ }
                }
                window._laps = Math.max(1, declaredLaps || 1);

                // Salva i totali dichiarati nel JSON (usati come fallback per inferire i giri)
                window._raceDistanceKm = gara.distanza_km || null;
                window._raceElevationGain = gara.dislivello_m || null;
                
                // Salva la disciplina della gara (per Tipo pista)
                window._disciplina = gara.disciplina || 'Strada';
                
                // Imposta il valore dell'input con la velocità della gara
                const velInput = document.getElementById('vel-input');
                if (velInput && gara.velocita_media_kmh) {
                    velInput.value = gara.velocita_media_kmh;
                }

                // Carica i punti GPX dal file separato ({slug}-gpx.json o gpx_reference-gpx.json)
                // Se lo slug puntato non ha un file GPX proprio ma è a sua volta un
                // riferimento (catena A → B → C), si segue la catena fino alla sorgente.
                let gpxPoints = null;
                let gpxSlug = gara.gpx_reference || slug;
                const visitedGpx = new Set();
                const prefix = (baseParam ? baseParam + '/' : '') + 'gare-sorgenti/';
                const bust = '?v=' + encodeURIComponent(cacheBust);
                for (let hop = 0; hop < 8 && gpxSlug && !visitedGpx.has(gpxSlug); hop++) {
                    visitedGpx.add(gpxSlug);
                    try {
                        const gpxRes = await fetch(prefix + 'gpx/' + gpxSlug + '-gpx.json' + bust);
                        if (gpxRes.ok) {
                            const gpxFile = await gpxRes.json();
                            if (gpxFile.gpx_points && gpxFile.gpx_points.length > 0) {
                                gpxPoints = gpxFile.gpx_points;
                                break;
                            }
                        }
                    } catch (e) {
                        // Errore caricamento GPX - prova col riferimento successivo
                    }
                    try {
                        const refRes = await fetch(prefix + 'dettagli/' + gpxSlug + '.json' + bust);
                        if (!refRes.ok) break;
                        gpxSlug = (await refRes.json()).gpx_reference || null;
                    } catch (e) {
                        break;
                    }
                }

                // Avvia elaborazione con i punti GPX dal JSON
                if (gpxPoints && gpxPoints.length > 0) {
                    window._gpxFileName = slug + '.json';
                    window._gpxRawText = null;
                    window._routeSlug = slug;
                    processRoute(gpxPoints, null);
                } else {
                    throw new Error('Nessun punto GPX nel JSON');
                }
            } catch (e) {
                showLoadError('<div style="color:#dc2626;font-size:1rem;font-weight:600;padding:1rem">⚠️ Impossibile caricare &ldquo;' + slug + '&rdquo;<br><small style="font-weight:400;color:#6b7280">' + e.message + '</small></div>');
            }
        })();
        // ─────────────────────────────────────────────────────────────────
