        function initMap(gpxText) {
            if (map) {
                map.remove();
                map = null;
            }

            map = L.map('map');
            L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);

            // ── Stili mappa: light (OSM) e dark (OSM invertito) ──
            const OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
            const tileLayers = {
                light:  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
                            { attribution: OSM_ATTR, maxZoom: 19 }),
                dark:   L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
                            { attribution: OSM_ATTR, maxZoom: 19, className: 'tiles-invert' }),
            };

            const applyMapStyle = (id) => {
                Object.values(tileLayers).forEach(l => { if (map.hasLayer(l)) map.removeLayer(l); });
                tileLayers[id].addTo(map);
                localStorage.setItem('gara-map-style', id);
                document.querySelectorAll('.map-style-picker button[data-style]').forEach(b => {
                    b.classList.toggle('active', b.dataset.style === id);
                });
            };

            // Picker minimale (due icone)
            const picker = L.control({ position: 'topright' });
            picker.onAdd = () => {
                const div = L.DomUtil.create('div', 'map-style-picker');
                div.innerHTML = `
                    <button data-style="light" title="Mappa chiara">☀️</button>
                    <button data-style="dark"  title="Mappa scura">🌙</button>
                `;
                L.DomEvent.disableClickPropagation(div);
                div.querySelectorAll('button[data-style]').forEach(b => {
                    b.addEventListener('click', () => applyMapStyle(b.dataset.style));
                });
                return div;
            };
            picker.addTo(map);

            const savedStyle = localStorage.getItem('gara-map-style');
            applyMapStyle(savedStyle === 'dark' ? 'dark' : 'light');
            
            // Draw gradient-colored polyline
            drawGradientPolyline();

            
            
            const latlngs = routeData.points.map(p => [p.lat, p.lon]);
            const routeBounds = L.latLngBounds(latlngs);
            
            // Aspetta che la mappa abbia le dimensioni corrette prima di centrare
            setTimeout(() => {
                map.invalidateSize();
                map.fitBounds(routeBounds, { padding: [40, 40] });
            }, 100);

            // ── Bottone "Recentra" — aggiunto al bar zoom esistente ──
            map.whenReady(() => {
                setTimeout(() => {
                    const zoomBar = document.querySelector('#map .leaflet-control-zoom');
                    if (zoomBar) {
                        const btn = document.createElement('a');
                        btn.href = '#';
                        btn.title = 'Recentra sul percorso';
                        btn.innerHTML = '⌖';
                        btn.style.fontSize = '18px';
                        btn.onclick = (e) => {
                            e.preventDefault();
                            map.fitBounds(routeBounds, { padding: [30, 30], animate: true });
                        };
                        zoomBar.appendChild(btn);
                    }
                }, 200);
            });

            // Marker inizio (verde) e fine (rosso)
            const startPt = routeData.points[0];
            const endPt   = routeData.points[routeData.points.length - 1];

            const startIcon = L.divIcon({
                className: '',
                html: `<div style="width:14px;height:14px;background:#22c55e;border:2px solid #fff;border-radius:50%;box-shadow:0 1px 4px rgba(0,0,0,0.4)"></div>`,
                iconSize: [14, 14],
                iconAnchor: [7, 7]
            });
            const endIcon = L.divIcon({
                className: '',
                html: `<div style="font-size:20px;line-height:1;filter:drop-shadow(0 1px 2px rgba(0,0,0,0.5))">🏁</div>`,
                iconSize: [20, 20],
                iconAnchor: [4, 20]
            });

            L.marker([startPt.lat, startPt.lon], { icon: startIcon })
                .addTo(map)
                .bindPopup(`<b>🚦 Partenza</b><br>Quota: ${Math.round(startPt.ele)} m`);

            L.marker([endPt.lat, endPt.lon], { icon: endIcon })
                .addTo(map)
                .bindPopup(`<b>🏁 Arrivo</b><br>Quota: ${Math.round(endPt.ele)} m<br>Distanza totale: ${routeData.distance.toFixed(2)} km`);
            
                        initSVPanel(); // wire up contextmenu + mobile touch

            // ── Chart altimetrico D3 puro (no leaflet-elevation) ──
            buildElevationChart();
            
            // Detect climbs
            setTimeout(() => detectAndDisplayClimbs(), 100);
        }

// ═══════════════════════════════════════════════════
        // GLOBAL SV PANEL STATE & FUNCTIONS
        // ═══════════════════════════════════════════════════
