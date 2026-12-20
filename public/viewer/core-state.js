let map;
        let elevationControl;
        let _smoothingWindow = 5;
        let _gradientLayers = [];
    let baseRouteData = null;

        function drawGradientPolyline() {
            if (!routeData || !map) return;
            _gradientLayers.forEach(l => map.removeLayer(l));
            _gradientLayers = [];
            const gradients = routeData.points.map(p => p.gradient);
            const distances = routeData.points.map(p => p.dist);
            const smoothed = smoothByDistance(gradients, distances, smoothingRadiusMeters());
            for (let i = 1; i < routeData.points.length; i++) {
                const p1 = routeData.points[i-1], p2 = routeData.points[i];
                const color = getGradientColor(smoothed[i]);
                const pl = L.polyline([[p1.lat, p1.lon],[p2.lat, p2.lon]], {
                    color, weight: 4, opacity: 0.9
                }).addTo(map);
                _gradientLayers.push(pl);
            }
        }

        function updateSmoothing(val) {
            val = Math.max(0, Math.min(12, parseInt(val)));
            _smoothingWindow = val;
            const slider = document.getElementById('smoothing-slider');
            if (slider) slider.value = val;
            const label = document.getElementById('smoothing-label');
            if (label) label.textContent = (val * 10) + ' m';
            if (routeData) {
                buildElevationChart(window._currentZoomDomain || null);
                drawGradientPolyline();
            }
        }

        document.addEventListener('DOMContentLoaded', () => {
            const slider = document.getElementById('smoothing-slider');
            if (slider) {
                slider.value = _smoothingWindow;
                // Rotella attiva su tutto il controllo (etichetta, slider, valore), non solo sul pallino
                (slider.parentElement || slider).addEventListener('wheel', (e) => {
                    e.preventDefault();
                    const delta = e.deltaY < 0 ? 1 : -1;
                    updateSmoothing(_smoothingWindow + delta);
                }, { passive: false });
            }
        });
        let routeData = null;
        let _hoverMapMarker = null;   // marker arancione hover sul chart
        let _zoomStartMarker = null;  // marker inizio zoom
        let _zoomEndMarker = null;    // marker fine zoom
        let _selectedClimbMarkers = null; // { climb, startColor, endColor } — persiste tra zoom
        let detectedClimbs = [];
        let climbPolylines = [];
        
        const dataContent = document.getElementById('data-content');
