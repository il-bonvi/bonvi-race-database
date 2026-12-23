        // ── Previsione tempo / velocità / VAM sulla salita selezionata ─────────────
        // Potenza costante; il calcolo è fatto a tratti di ~100 m, con la densità
        // dell'aria ricavata dalla quota di ogni tratto. Il blocco si crea da solo
        // dentro #climb-detail-chart; updateClimbPrediction(climb) lo aggiorna.
        const PREDICT_DEFAULTS = {
            weight: 60, bike: 8, cda: 0.28, crr: 0.0035, loss: 2, wind: 0, temp: 20,
            wkg1: 4, wkg2: 5, wkg3: 6, wkg4: 7
        };
        const PREDICT_STORAGE_KEY = 'brd-predict';
        const PREDICT_SEGMENT_M = 100;
        const PREDICT_SMOOTH_M = 30;
        const PREDICT_FIELDS = [
            // chiave, etichetta, unità, min, max, step
            ['bike', 'Bici', 'kg', 4, 20, 0.5],
            ['cda', 'CdA', 'm²', 0.15, 0.7, 0.01],
            ['crr', 'Crr', 'rotolamento', 0.001, 0.02, 0.0005],
            ['loss', 'Trasmissione', '% persa', 0, 10, 0.5],
            ['wind', 'Vento', 'km/h, + contrario', -40, 40, 1],
            ['temp', 'Temperatura', '°C', -10, 45, 1]
        ];

        let _predictSaved = {};     // solo i valori cambiati dall'utente
        let _predictClimb = null;

        try { _predictSaved = JSON.parse(localStorage.getItem(PREDICT_STORAGE_KEY)) || {}; } catch (e) {}

        function predictParams() {
            return Object.assign({}, PREDICT_DEFAULTS, _predictSaved);
        }

        function predictSave() {
            try { localStorage.setItem(PREDICT_STORAGE_KEY, JSON.stringify(_predictSaved)); } catch (e) {}
        }

        function predictAirDensity(ele, tempC) {
            const pressure = 101325 * Math.pow(1 - 2.25577e-5 * ele, 5.25588);
            return pressure / (287.05 * (tempC + 273.15));
        }

        // Velocità (m/s) di equilibrio per la potenza data ai pedali (bisezione)
        function predictSpeed(watts, grade, ele, p) {
            const mass = p.weight + p.bike;
            const theta = Math.atan(grade);
            const rho = predictAirDensity(ele, p.temp);
            const wind = p.wind / 3.6;
            const climbForce = mass * 9.80665 * (p.crr * Math.cos(theta) + Math.sin(theta));
            const wheel = watts * (1 - p.loss / 100);
            let lo = 0, hi = 30;
            for (let i = 0; i < 50; i++) {
                const v = (lo + hi) / 2;
                const rel = v + wind;
                const force = 0.5 * rho * p.cda * rel * Math.abs(rel) + climbForce;
                if (force * v > wheel) hi = v; else lo = v;
            }
            return (lo + hi) / 2;
        }

        // Divide la salita in tratti di circa PREDICT_SEGMENT_M su quota smussata
        function predictSegments(climb) {
            const pts = routeData.points;
            const ele = smoothByDistance(pts.map(x => x.ele), pts.map(x => x.dist), PREDICT_SMOOTH_M);
            const cuts = [climb.startIndex];
            for (let i = climb.startIndex + 1; i <= climb.endIndex; i++) {
                if (i === climb.endIndex || pts[i].dist - pts[cuts[cuts.length - 1]].dist >= PREDICT_SEGMENT_M) cuts.push(i);
            }
            // un ultimo tratto troppo corto si unisce al precedente
            const n = cuts.length;
            if (n > 2 && pts[cuts[n - 1]].dist - pts[cuts[n - 2]].dist < PREDICT_SEGMENT_M / 2) cuts.splice(n - 2, 1);

            const segments = [];
            for (let k = 0; k + 1 < cuts.length; k++) {
                const a = cuts[k], b = cuts[k + 1];
                const length = pts[b].dist - pts[a].dist;
                if (length <= 0) continue;
                segments.push({ length, grade: (ele[b] - ele[a]) / length, ele: (ele[a] + ele[b]) / 2 });
            }
            return segments;
        }

        function predictFormatTime(seconds) {
            const t = Math.round(seconds);
            const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = String(t % 60).padStart(2, '0');
            return h ? `${h}:${String(m).padStart(2, '0')}'${s}"` : `${m}'${s}"`;
        }

        function renderClimbPrediction() {
            const box = document.getElementById('climb-predict');
            if (!box || !_predictClimb || !routeData) return;
            const p = predictParams();
            const segments = predictSegments(_predictClimb);
            const length = segments.reduce((sum, s) => sum + s.length, 0);

            box.querySelectorAll('.predict-col').forEach(col => {
                const watts = p[col.dataset.key] * p.weight;
                const time = segments.reduce((sum, s) => sum + s.length / predictSpeed(watts, s.grade, s.ele, p), 0);
                col.querySelector('.predict-watts').textContent = `${Math.round(watts)} W`;
                col.querySelector('.predict-time').textContent = predictFormatTime(time);
                col.querySelector('.predict-speed').textContent = (length / time * 3.6).toFixed(1);
                col.querySelector('.predict-vam').textContent = Math.round(_predictClimb.elevation / time * 3600);
            });

            box.querySelector('.predict-assumptions').textContent =
                `Potenza costante. Bici ${p.bike} kg, CdA ${p.cda}, Crr ${p.crr}, ${p.temp} °C` +
                (p.wind ? `, vento ${p.wind > 0 ? 'contrario' : 'a favore'} ${Math.abs(p.wind)} km/h.` : ', senza vento.');
        }

        function predictFillInputs() {
            const p = predictParams();
            document.querySelectorAll('#climb-predict input[data-key]').forEach(input => {
                input.value = p[input.dataset.key];
            });
        }

        function buildClimbPrediction() {
            const host = document.getElementById('climb-detail-chart');
            if (!host || document.getElementById('climb-predict')) return;

            const input = (key, min, max, step, label) =>
                `<input type="number" class="param-input" data-key="${key}" min="${min}" max="${max}" step="${step}" inputmode="decimal" aria-label="${label}">`;

            const box = document.createElement('div');
            box.id = 'climb-predict';
            box.className = 'climb-predict';
            box.innerHTML = `
                <div class="predict-head">
                    <span class="predict-title">Tempo previsto</span>
                    <label class="predict-weight"><span>Peso<span class="predict-long"> atleta</span></span> ${input('weight', 30, 150, 0.5, 'Peso atleta in kg')} kg</label>
                    <button type="button" class="climbs-params-btn predict-toggle" aria-expanded="false" aria-label="Parametri" title="Parametri">
                        <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1.04 1.56V21a2 2 0 1 1-4 0v-.09a1.7 1.7 0 0 0-1.11-1.56 1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.7 1.7 0 0 0 .34-1.87 1.7 1.7 0 0 0-1.56-1.04H3a2 2 0 1 1 0-4h.09a1.7 1.7 0 0 0 1.56-1.11 1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.7 1.7 0 0 0 1.87.34H9a1.7 1.7 0 0 0 1.04-1.56V3a2 2 0 1 1 4 0v.09a1.7 1.7 0 0 0 1.04 1.56 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87V9a1.7 1.7 0 0 0 1.56 1.04H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.51.96z"/></svg>
                    </button>
                </div>
                <div class="climbs-params-panel predict-params">
                    ${PREDICT_FIELDS.map(([key, label, unit, min, max, step]) => `
                        <label class="param-group">
                            <span class="param-label">${label}</span>
                            ${input(key, min, max, step, label)}
                            <span class="param-hint">${unit}</span>
                        </label>`).join('')}
                    <div class="param-group">
                        <span class="param-label" aria-hidden="true">&nbsp;</span>
                        <button type="button" class="params-reset-btn predict-reset">Reset</button>
                    </div>
                </div>
                <div class="predict-grid">
                    ${[1, 2, 3, 4].map(i => `
                        <div class="predict-col" data-key="wkg${i}">
                            <div class="predict-power">
                                ${input('wkg' + i, 1, 9, 0.1, 'Potenza in W/kg, colonna ' + i)}<span>W/kg</span>
                                <span class="predict-watts"></span>
                            </div>
                            <div class="predict-time"></div>
                            <div class="predict-sub"><span><b class="predict-speed"></b> km/h</span><span>VAM <b class="predict-vam"></b></span></div>
                        </div>`).join('')}
                </div>
                <div class="predict-assumptions"></div>`;
            host.appendChild(box);
            predictFillInputs();

            // Si aggiorna mentre si scrive; un valore fuori intervallo viene ignorato
            box.addEventListener('input', e => {
                const el = e.target, key = el.dataset.key;
                if (!key) return;
                const v = parseFloat(el.value);
                if (!Number.isFinite(v) || v < +el.min || v > +el.max) return;
                if (v === PREDICT_DEFAULTS[key]) delete _predictSaved[key]; else _predictSaved[key] = v;
                predictSave();
                renderClimbPrediction();
            });
            // All'uscita dal campo si mostra il valore davvero usato
            box.addEventListener('change', predictFillInputs);

            const toggle = box.querySelector('.predict-toggle');
            toggle.addEventListener('click', () => {
                const open = box.querySelector('.predict-params').classList.toggle('open');
                toggle.setAttribute('aria-expanded', open);
            });
            box.querySelector('.predict-reset').addEventListener('click', () => {
                _predictSaved = {};
                predictSave();
                predictFillInputs();
                renderClimbPrediction();
            });
        }

        function updateClimbPrediction(climb) {
            buildClimbPrediction();
            _predictClimb = climb;
            renderClimbPrediction();
        }
