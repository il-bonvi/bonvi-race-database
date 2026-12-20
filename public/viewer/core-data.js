        function getGradientColor(gradient) {
            const g = Math.max(-20, Math.min(20, gradient));
            
            if (g < -15) {
                // -20% to -15%: quasi nero-blu a blu scurissimo
                const t = (g + 20) / 5;
                return interpolateColor('#0f172a', '#1e3a8a', t);
            } else if (g < -10) {
                // -15% to -10%: blu scurissimo a blu
                const t = (g + 15) / 5;
                return interpolateColor('#1e3a8a', '#3b82f6', t);
            } else if (g < -5) {
                // -10% to -5%: blu a azzurro
                const t = (g + 10) / 5;
                return interpolateColor('#3b82f6', '#60a5fa', t);
            } else if (g < 0) {
                // -5% to 0%: azzurro a VERDE
                const t = (g + 5) / 5;
                return interpolateColor('#60a5fa', '#22c55e', t);
            } else if (g < 5) {
                // 0% to 5%: VERDE a GIALLO
                const t = g / 5;
                return interpolateColor('#22c55e', '#fbbf24', t);
            } else if (g < 8) {
                // 5% to 8%: GIALLO a ARANCIONE
                const t = (g - 5) / 3;
                return interpolateColor('#fbbf24', '#f97316', t);
            } else if (g < 11) {
                // 8% to 11%: ARANCIONE a ROSSO
                const t = (g - 8) / 3;
                return interpolateColor('#f97316', '#dc2626', t);
            } else if (g < 15) {
                // 11% to 15%: ROSSO a ROSSO SCURO
                const t = (g - 11) / 4;
                return interpolateColor('#dc2626', '#991b1b', t);
            } else {
                // 15% to 20%: ROSSO SCURO a ROSSO QUASI NERO
                const t = (g - 15) / 5;
                return interpolateColor('#991b1b', '#450a0a', t);
            }
        }
        
        function interpolateColor(color1, color2, t) {
            const c1 = hexToRgb(color1);
            const c2 = hexToRgb(color2);
            
            const r = Math.round(c1.r + (c2.r - c1.r) * t);
            const g = Math.round(c1.g + (c2.g - c1.g) * t);
            const b = Math.round(c1.b + (c2.b - c1.b) * t);
            
            return rgbToHex(r, g, b);
        }
        
        function hexToRgb(hex) {
            const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
            return result ? {
                r: parseInt(result[1], 16),
                g: parseInt(result[2], 16),
                b: parseInt(result[3], 16)
            } : null;
        }
        
        function rgbToHex(r, g, b) {
            return "#" + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1);
        }
        
        function smoothGradient(gradients, windowSize = 6) {
            const smoothed = [];
            for (let i = 0; i < gradients.length; i++) {
                let sum = 0;
                let count = 0;
                const start = Math.max(0, i - windowSize);
                const end = Math.min(gradients.length - 1, i + windowSize);
                
                for (let j = start; j <= end; j++) {
                    sum += gradients[j];
                    count++;
                }
                smoothed.push(sum / count);
            }
            return smoothed;
        }

        // Smoothing "a distanza costante" (media mobile su una finestra fisica in metri, non su un numero fisso di punti)
        function smoothByDistance(values, distances, radiusMeters) {
            const n = values.length;
            if (!(radiusMeters > 0)) return values.slice();
            const smoothed = new Array(n);
            let lo = 0, hi = 0, sum = 0, count = 0;
            for (let i = 0; i < n; i++) {
                const center = distances[i];
                while (hi < n && distances[hi] <= center + radiusMeters) { sum += values[hi]; count++; hi++; }
                while (lo < n && distances[lo] < center - radiusMeters) { sum -= values[lo]; count--; lo++; }
                smoothed[i] = count > 0 ? sum / count : values[i];
            }
            return smoothed;
        }

        function smoothingRadiusMeters() {
            return _smoothingWindow * 10;
        }

        // ── Algoritmo LTTB per downsampling intelligente ──
        // Preserva i picchi/valli mantenendo la forma del profilo
        function lttb(data, threshold = 1800) {
            const bucketSize = (data.length - 2) / (threshold - 2);
            const sampled = [data[0]];
            let a = 0;
            
            for (let i = 0; i < threshold - 2; i++) {
                const avgRangeStart = Math.floor((i + 1) * bucketSize) + 1;
                const avgRangeEnd = Math.floor((i + 2) * bucketSize) + 1;
                const avgRangeLength = avgRangeEnd - avgRangeStart;
                
                let avgX = 0, avgY = 0;
                for (let j = avgRangeStart; j < avgRangeEnd && j < data.length; j++) {
                    avgX += data[j].dist;
                    avgY += data[j].ele;
                }
                avgX /= avgRangeLength;
                avgY /= avgRangeLength;
                
                const rangeStart = Math.floor(i * bucketSize) + 1;
                const rangeEnd = Math.floor((i + 1) * bucketSize) + 1;
                
                let maxArea = -1;
                let maxAreaPoint = -1;
                const p1 = sampled[sampled.length - 1];
                
                for (let j = rangeStart; j < rangeEnd && j < data.length; j++) {
                    const area = Math.abs((p1.dist - data[j].dist) * (avgY - p1.ele) - 
                                         (p1.dist - avgX) * (data[j].ele - p1.ele)) / 2;
                    if (area > maxArea) {
                        maxArea = area;
                        maxAreaPoint = j;
                    }
                }
                
                if (maxAreaPoint !== -1) {
                    sampled.push(data[maxAreaPoint]);
                    a = maxAreaPoint;
                }
            }
            sampled.push(data[data.length - 1]);
            return sampled;
        }

        // ── Downsampling: applica LTTB se dataset è grande e non zoomato ──
        function getDisplayData(fullData, isZoomed) {
            // Se zoomato, usa tutti i dati per precisione massima
            if (isZoomed) return fullData;
            // Se dataset è grande (>2000 punti), applica downsampling
            if (fullData.length > 2000) {
                return lttb(fullData, 1800);
            }
            return fullData;
        }
        
        function processRoute(points, gpxText) {
            let distance = 0;
            let elevationGain = 0;
            let maxElevation = points[0].ele;
            let minElevation = points[0].ele;
            let sumElevation = points[0].ele;
            
            const processedPoints = [{ ...points[0], dist: 0, gradient: 0 }];
            
            for (let i = 1; i < points.length; i++) {
                const prev = processedPoints[i - 1];
                const curr = points[i];
                
                const R = 6371000;
                const dLat = (curr.lat - prev.lat) * Math.PI / 180;
                const dLon = (curr.lon - prev.lon) * Math.PI / 180;
                const a = Math.sin(dLat/2) * Math.sin(dLat/2) +
                         Math.cos(prev.lat * Math.PI / 180) * Math.cos(curr.lat * Math.PI / 180) *
                         Math.sin(dLon/2) * Math.sin(dLon/2);
                const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
                const segDist = R * c;
                
                distance += segDist;
                
                const elevDiff = curr.ele - prev.ele;
                if (elevDiff > 0) elevationGain += elevDiff;
                
                if (curr.ele > maxElevation) maxElevation = curr.ele;
                if (curr.ele < minElevation) minElevation = curr.ele;
                sumElevation += curr.ele;
                
                const gradient = segDist > 0 ? (elevDiff / segDist) * 100 : 0;
                
                processedPoints.push({
                    ...curr,
                    dist: distance,
                    gradient: gradient
                });
            }
            
            const singleLapRouteData = {
                points: processedPoints,
                distance: distance / 1000,
                elevationGain,
                maxElevation,
                minElevation,
                avgElevation: sumElevation / points.length
            };

            showRoute(singleLapRouteData, gpxText);
        }
