        function updateStats() {
            const statsSource = baseRouteData || routeData;
            if (!statsSource) return;

            // Usa il valore dall'input field
            const velInput = document.getElementById('vel-input');
            const avgSpeed = velInput ? parseFloat(velInput.value) || 38 : 38;
            
            // Per Tipo pista, forza sempre 1 lap (il GPX è di un giro singolo)
            const isTrackFormat = window._disciplina === 'Tipo pista';
            const numLaps = isTrackFormat ? 1 : (window._laps || 1);
            
            // Total time sulla distanza totale (statsSource.distance è per singolo giro)
            const totalTimeHours = (statsSource.distance * numLaps) / avgSpeed;
            const hours = Math.floor(totalTimeHours);
            const minutes = Math.floor((totalTimeHours - hours) * 60);
            const seconds = Math.floor(((totalTimeHours - hours) * 60 - minutes) * 60);
            const timeString = `${hours}:${minutes.toString().padStart(2, '0')}'${seconds.toString().padStart(2, '0')}"`;
            
            // Aggiorna elementi comuni
            document.getElementById('stat-time').innerHTML = 
                `${timeString}`;
            document.getElementById('stat-max-alt').innerHTML = 
                `${Math.round(statsSource.maxElevation)}<span class="stat-unit">m</span>`;
            document.getElementById('stat-min-alt').innerHTML = 
                `${Math.round(statsSource.minElevation)}<span class="stat-unit">m</span>`;
            document.getElementById('stat-avg-alt').innerHTML = 
                `${Math.round(statsSource.avgElevation)}<span class="stat-unit">m</span>`;

            // Posizione della media sulla barra dell'intervallo min-max
            const avgMark = document.getElementById('stat-alt-avgpos');
            if (avgMark) {
                const altSpan = statsSource.maxElevation - statsSource.minElevation;
                const avgPct = altSpan > 0 ? (statsSource.avgElevation - statsSource.minElevation) / altSpan * 100 : 50;
                avgMark.style.left = Math.max(0, Math.min(100, Math.round(avgPct * 10) / 10)) + '%';
            }
            const capRange = document.getElementById('elev-cap-range');
            if (capRange) capRange.textContent = `${Math.round(statsSource.minElevation)} – ${Math.round(statsSource.maxElevation)} m`;
            
            // Se è Tipo pista oppure >= 2 laps, mostra le card e i valori dei lap
            if (numLaps >= 2 || isTrackFormat) {
                // Per multilap normale, mostra il card dei laps
                document.getElementById('stat-laps-card').style.display = numLaps >= 2 ? 'block' : 'none';
                
                // Per Tipo pista e multilap, mostra il card del lap time
                document.getElementById('stat-laptime-card').style.display = 'block';
                
                // Per Tipo pista, nascondi Total Time (le manche sono variabili)
                document.getElementById('stat-totaltime-card').style.display = isTrackFormat ? 'none' : 'block';
                
                // Label per lap length e lap elevation
                document.getElementById('stat-distance-label').textContent = 'Lap Length';
                document.getElementById('stat-gain-label').textContent = 'Lap Elevation';
                
                // Lap length e elevation (distance e elevationGain sono già per singolo giro)
                document.getElementById('stat-distance').innerHTML = 
                    `${statsSource.distance.toFixed(2)}<span class="stat-unit">km</span>`;
                document.getElementById('stat-gain').innerHTML = 
                    `${Math.round(statsSource.elevationGain)}<span class="stat-unit">m</span>`;
                
                // Lap time
                const lapTimeHours = statsSource.distance / avgSpeed;
                const lapHours = Math.floor(lapTimeHours);
                const lapMinutes = Math.floor((lapTimeHours - lapHours) * 60);
                const lapSeconds = Math.floor(((lapTimeHours - lapHours) * 60 - lapMinutes) * 60);
                const lapTimeString = `${lapHours}:${lapMinutes.toString().padStart(2, '0')}'${lapSeconds.toString().padStart(2, '0')}"`;
                document.getElementById('stat-laptime').innerHTML = lapTimeString;
                
                // Per multilap normale, mostra il numero dei laps
                if (numLaps >= 2) {
                    document.getElementById('stat-laps').innerHTML = numLaps;
                }
            } else {
                // Nascondi le card di laps
                document.getElementById('stat-laps-card').style.display = 'none';
                document.getElementById('stat-laptime-card').style.display = 'none';
                
                // Ripristina Total Time card
                document.getElementById('stat-totaltime-card').style.display = 'block';
                
                // Ripristina i label originali
                document.getElementById('stat-distance-label').textContent = 'Total Length';
                document.getElementById('stat-gain-label').textContent = 'Elevation Gain';
                
                // Mostra valori totali
                document.getElementById('stat-distance').innerHTML = 
                    `${statsSource.distance.toFixed(2)}<span class="stat-unit">km</span>`;
                document.getElementById('stat-gain').innerHTML = 
                    `${Math.round(statsSource.elevationGain)}<span class="stat-unit">m</span>`;
            }
        }
        
        // Event listener per aggiornare il tempo quando cambia la velocità media
        document.addEventListener('DOMContentLoaded', () => {
            const velInput = document.getElementById('vel-input');
            if (velInput) {
                velInput.addEventListener('input', () => {
                    if (routeData) {
                        updateStats();
                    }
                });
            }
        });
        
