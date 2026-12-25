// Inglese per pagina gara ([slug].astro + gara.html), RouteSplitter e figure della sua guida: attivo solo con brd-lang = 'en'.
// Traduce il testo già a schermo e quello aggiunto dopo, senza toccare i core del viewer (condivisi con la repo standalone).
// Testo nuovo in italiano in quelle pagine = riga nuova qui sotto.
(function () {
    try { if (localStorage.getItem('brd-lang') !== 'en') return; } catch (e) { return; }
    document.documentElement.lang = 'en';

    // Frase intera (senza spazi ai bordi) → inglese
    var T = {
        // Pagina gara Astro
        '← Archivio': '← Archive', 'tappe': 'stages', 'prove': 'events', 'Tappe': 'Stages', 'Prove': 'Events',
        'data': 'date', 'tot dist': 'total dist', 'distanza totale': 'total distance', 'dislivello totale': 'total elevation',
        'Apri →': 'Open →', 'Planimetria delle prove': 'Event routes', 'Panoramica delle tappe': 'Stage overview',
        'Edizione': 'Edition', 'stesso percorso': 'same route', 'Navigazione gara': 'Race navigation',
        'Nessun GPX disponibile': 'No GPX available', 'Nessun profilo disponibile': 'No profile available',
        'Maschile': 'Men', 'Femminile': 'Women', 'Strada': 'Road Race', 'Tipo pista': 'Track-format',
        'Mondiale': 'World Championships', 'Europeo': 'European Championships',
        // Viewer
        "👆 Premi il tasto destro sulla mappa o sull'altimetria per Street View. Attenzione, l'orientamento potrebbe essere errato.":
            '👆 Right-click the map or the elevation profile for Street View. Note: the orientation may be wrong.',
        "👆 Tieni premuto sulla mappa per Street View. Attenzione, l'orientamento potrebbe essere errato.":
            '👆 Long-press the map for Street View. Note: the orientation may be wrong.',
        'Visualizza:': 'View:', '1 giro': '1 lap', 'Scarica': 'Download', 'Scarica GPX': 'Download GPX',
        'Mappa': 'Map', 'Profilo altimetrico': 'Elevation profile',
        'Trascina sul grafico per selezionare una sezione': 'Drag on the chart to select a section',
        'media': 'avg', 'Doppio clic per reset zoom': 'Double-click to reset zoom',
        'Mappa chiara': 'Light map', 'Mappa scura': 'Dark map', 'Recentra sul percorso': 'Recentre on route',
        'Partenza': 'Start', 'Arrivo': 'Finish', 'Nessuna gara specificata.': 'No race specified.',
        'Nessun punto GPX nel JSON': 'No GPX points in the JSON',
        // Salite
        'Profilo Salita': 'Climb profile', 'Dettaglio:': 'Detail:', 'Salite Rilevate': 'Detected climbs', 'Parametri': 'Settings',
        'Come funziona il rilevamento delle salite →': 'How climb detection works →',
        'Smoothing quota': 'Elevation smoothing', "m — raggio di media sull'altimetria": 'm — elevation averaging radius',
        'Pendenza di riferimento': 'Reference gradient',
        '% — sotto questa un tratto non è salita (taglia attacchi/finali piatti)': '% — below this it is not a climb (trims flat starts/ends)',
        'Tolleranza': 'Tolerance', 'm — dislivello "perso" (calo o piano) che chiude la salita': 'm — "lost" height (drop or flat) that ends a climb',
        'Pendenza media min.': 'Min. avg gradient', '% — scarta lunghi tratti troppo dolci': '% — discards long, shallow sections',
        'Unisci salite: pausa max': 'Merge climbs: max break', '% della più corta delle due salite (0 = non unire)': '% of the shorter climb (0 = no merging)',
        'Unisci salite: calo max': 'Merge climbs: max drop', '% del dislivello della più piccola, perso nella pausa': "% of the smaller climb's gain, lost in the break",
        'Segmenti minimi': 'Min. segments', '× 50 m = lunghezza minima': '× 50 m = minimum length',
        'Difficoltà minima': 'Min. difficulty', 'pendenza² × km (filtra salitelle)': 'gradient² × km (filters small climbs)',
        'Ricalcola': 'Recalculate', 'Distanza': 'Distance', 'Media': 'Avg', 'Scala Diff:': 'Diff scale:',
        'Formula: Diff = (Pendenza Media %)² × (Distanza in km)': 'Formula: Diff = (Avg gradient %)² × (Distance in km)',
        'Pendenza': 'Gradient',
        // Previsione
        'Tempo previsto': 'Estimated time', 'Peso': 'Weight', 'atleta': '(rider)', 'Peso atleta in kg': 'Rider weight in kg',
        'Bici': 'Bike', 'rotolamento': 'rolling', 'Trasmissione': 'Drivetrain', '% persa': '% lost', 'Vento': 'Wind',
        'km/h, + contrario': 'km/h, + headwind', 'Temperatura': 'Temperature',
        // Street View
        'Esplora Punto': 'Explore point', 'Km percorso': 'Km on route', 'Quota': 'Altitude',
        'Apri in Google Street View': 'Open in Google Street View', 'Trascina il marker': 'Drag the marker',
        'sulla mini-mappa per esplorare altri punti del percorso': 'on the mini-map to explore other points of the route',
        'Su mobile: tocca e trascina il marker': 'On mobile: touch and drag the marker', 'Profilo altimetrico zona': 'Local elevation profile',
        // RouteSplitter
        'Torna al percorso': 'Back to route', 'Imposta la media totale': 'Set the overall average',
        'Inserisci i W/kg per le salite': 'Enter W/kg for the climbs', 'Aggiusta i tratti sul profilo': 'Adjust the sections on the profile',
        'Guida completa →': 'Full guide →', 'Media totale': 'Overall avg', 'W/kg, tutte le salite': 'W/kg, all climbs',
        'vuoto': 'empty', 'Calcolo dei tempi': 'Time calculation', 'Rilevamento salite': 'Climb detection',
        'come vengono rilevate le salite →': 'how climbs are detected →',
        'Valgono solo per questa gara in RouteSplitter. Cambiandoli le salite vengono ricalcolate e gli estremi spostati a mano si perdono.':
            'They apply only to this race in RouteSplitter. Changing them recalculates the climbs; manually moved endpoints are lost.',
        'Sposta sulla stessa riga': 'Move to the same row', 'Rimetti su due righe': 'Back to two rows',
        'Clic nel vuoto: aggiungi un punto · clic su un punto: selezionalo · trascina un punto: spostalo · trascina altrove: zoom':
            'Click empty space: add a point · click a point: select it · drag a point: move it · drag elsewhere: zoom',
        'Tutto il percorso': 'Whole route', 'Ripristina': 'Restore', 'Tratto': 'Section', 'cumulata': 'cumulative', 'cumulato': 'cumulative',
        'Dislivello': 'Elevation', 'Calcolo': 'Mode', 'Potenza': 'Power', 'Velocità': 'Speed', 'media cum.': 'cum. avg',
        'Tempo': 'Time', 'Passaggio': 'Time of day', 'Dislivello +': 'Elevation +', 'Dislivello −': 'Elevation −',
        'Tempo totale': 'Total time', 'Fuori salita': 'Off climbs', 'Totale': 'Total',
        'Inserisci i W/kg di tutti i tratti calcolati a W/kg per avere la velocità degli altri.': 'Enter W/kg for every W/kg section to get the speed of the others.',
        'Media non raggiungibile: salite e tratti fissati superano già il tempo totale.': 'Average not reachable: climbs and fixed sections already exceed the total time.',
        'La velocità fuori salita è poco realistica: controlla media e W/kg.': 'The off-climb speed is unrealistic: check the average and W/kg.',
        'Un punto non può superare quelli vicini: elimina prima il punto di mezzo.': 'A point cannot pass its neighbours: delete the point in between first.',
        'Valori iniziali': 'Default values', 'Unisci: pausa max': 'Merge: max break', 'Unisci: calo max': 'Merge: max drop',
        'Lunghezza min.': 'Min. length', 'Difficoltà min.': 'Min. difficulty',
        // Figure della guida
        'Totali, ora di partenza, media totale e W/kg': 'Totals, start time, overall average and W/kg',
        'Tabella dei tratti con W/kg, velocità, tempo e passaggio': 'Section table with W/kg, speed, time and time of day',
        'Profilo con un punto aggiunto e selezionato': 'Profile with an added, selected point',
        'Parametri di calcolo e di rilevamento salite': 'Calculation and climb detection settings', 'Apri menu': 'Open menu',
        // Spiegazioni dei parametri (RS_INFO in routesplitter.js)
        'Cos’è?': 'What is it?',
        'Peso del solo atleta, senza bici né equipaggiamento. In salita è il dato che conta di più: con i W/kg determina anche i watt.': 'Rider only, without bike or kit. It matters most on climbs: together with W/kg it also sets the watts.',
        'Bici, casco, scarpe, borracce e ricambi al via. Massa totale = atleta + bici.': 'Bike, helmet, shoes, bottles and spares at the start. Total mass = rider + bike.',
        'Area frontale × coefficiente aerodinamico. Valori tipici: crono 0,20–0,25 · strada in presa bassa 0,30–0,35 · sulle leve 0,35–0,40 · posizione eretta 0,45 m² e oltre.': 'Frontal area × drag coefficient. Typical values: time trial 0.20–0.25 · road, in the drops 0.30–0.35 · on the hoods 0.35–0.40 · upright 0.45 m² and above.',
        'Coefficiente di resistenza al rotolamento. Su asfalto liscio: copertoni veloci 0,002–0,003 · standard 0,004–0,005 · asfalto rovinato o gravel 0,006–0,010.': 'Rolling resistance coefficient. On smooth tarmac: fast tyres 0.002–0.003 · standard 0.004–0.005 · rough tarmac or gravel 0.006–0.010.',
        'Quota di potenza persa fra pedali e ruota posteriore.': 'Share of power lost between pedals and rear wheel.',
        'Catena pulita e lubrificata: 2–3% · bagnata: circa 5% · fangosa e asciutta: circa 7% · senza lubrificante: 8–10%.': 'Clean, lubricated chain: 2–3% · wet: about 5% · muddy and dry: about 7% · unlubricated: 8–10%.',
        'Vento costante su tutto il percorso: positivo se contrario, negativo se a favore. Non tiene conto della direzione della strada.': 'Constant wind over the whole route: positive for headwind, negative for tailwind. Road direction is not taken into account.',
        'Con la quota del percorso serve a calcolare la densità dell’aria: con caldo e altitudine l’aria è meno densa e, a pari watt, si va un po’ più veloci.': 'With the route altitude it gives the air density: heat and altitude make the air thinner, so the same watts go slightly faster.'
    };

    // Parti variabili, nell'ordine
    var R = [
        [/^Inizio selezione/, 'Selection start'], [/^Fine selezione/, 'Selection end'],
        [/^Inizio Salita (\d+)$/, 'Climb $1 start'], [/^Fine Salita (\d+)$/, 'Climb $1 end'],
        [/^Salita (\d+)/, 'Climb $1'], [/^Tratto (\d+)$/, 'Section $1'],
        [/^\((\d+) salita\)$/, '($1 climb)'], [/^\((\d+) salite\)$/, '($1 climbs)'],
        [/^Quota: /, 'Altitude: '], [/^Distanza totale: /, 'Total distance: '],
        [/^Giro (\d+)$/, 'Lap $1'], [/^(\d+) giri \(completo\)$/, '$1 laps (full)'],
        [/^Sposta il punto (\d+)$/, 'Move point $1'], [/^Elimina il punto (\d+)$/, 'Delete point $1'],
        [/^Selezione (?=\d)/, 'Selection '], [/^Pendenza (?=-?\d)/, 'Gradient '], [/ · ore (?=\d)/, ' · at '],
        [/^Inizio, km$/, 'Start, km'], [/^Fine, km$/, 'End, km'], [/^Potenza in W\/kg, colonna /, 'Power in W/kg, column '],
        [/^Potenza costante\. Bici /, 'Constant power. Bike '], [/, vento contrario (.+?) km\/h\.$/, ', headwind $1 km/h.'],
        [/, vento a favore (.+?) km\/h\.$/, ', tailwind $1 km/h.'], [/, senza vento\.$/, ', no wind.'],
        [/Impossibile caricare/, 'Could not load'], [/Licenza AGPL v3$/, 'AGPL v3 License'],
        [/^Alliev[ei](?=$| [♀♂\/—])/, 'U16'], [/^(\d+) tappe$/, '$1 stages'], [/^(\d+) prove$/, '$1 events'],
        [/^Edizione (\d{4})$/, '$1 edition'], [/^Categoria /, 'Category '], [/Stesso percorso di:/, 'Same route as:'],
        [/^Stesso percorso — /, 'Same route — '], [/PARTENZA$/, 'START'], [/ARRIVO$/, 'FINISH']
    ];
    var MESI = { gen: 'Jan', feb: 'Feb', mar: 'Mar', apr: 'Apr', mag: 'May', giu: 'Jun', lug: 'Jul', ago: 'Aug', set: 'Sep', ott: 'Oct', nov: 'Nov', dic: 'Dec' };
    var DATA = /^\d{2} (gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)( – \d{2} [a-z]{3})?$/;

    function riga(s) {
        if (T.hasOwnProperty(s)) return T[s];
        if (DATA.test(s)) return s.replace(/[a-z]{3}/g, function (m) { return MESI[m] || m; });
        var out = R.reduce(function (t, r) { return t.replace(r[0], r[1]); }, s);
        if (out !== s) return out;
        // icone, punti e frecce davanti al testo ("⛰️ Salite Rilevate", "· Strada")
        var m = s.match(/^([^A-Za-z0-9(%×]+\s)(.+)$/);
        return m ? m[1] + riga(m[2]) : s;
    }

    function traduci(s) {
        return s.split('\n').map(function (l) {
            var t = l.trim();
            return t ? l.replace(t, function () { return riga(t); }) : l;
        }).join('\n');
    }

    // Titoli di gara e codice restano come sono
    var ESCLUSI = 'script,style,.bar-title,.recap-hero-title';
    var ATTRIBUTI = ['title', 'aria-label', 'placeholder'];

    function testo(nodo) {
        var el = nodo.parentElement;
        if (!el || el.closest(ESCLUSI)) return;
        var t = nodo.nodeValue.trim(), nuovo;
        // "Velocità media" del comando velocità è spezzata in più elementi
        if (el.closest('.speed-label') && /^(Velocità|Vel\.|media)$/.test(t))
            nuovo = nodo.nodeValue.replace(t, { 'Velocità': 'Average', 'Vel.': 'Avg', media: 'speed' }[t]);
        else nuovo = traduci(nodo.nodeValue);
        if (nuovo !== nodo.nodeValue) nodo.nodeValue = nuovo;
    }

    function attributi(el) {
        ATTRIBUTI.forEach(function (a) {
            var v = el.getAttribute(a);
            if (v === null) return;
            var n = traduci(v);
            if (n !== v) el.setAttribute(a, n);
        });
        // Nomi automatici dei tratti di RouteSplitter
        if (el.matches('input[data-f="nome"]')) el.value = riga(el.value);
    }

    function tutto(n) {
        if (n.nodeType === 3) return testo(n);
        if (n.nodeType !== 1) return;
        attributi(n);
        n.childNodes.forEach(tutto);
    }

    new MutationObserver(function (lista) {
        lista.forEach(function (m) {
            if (m.type === 'childList') m.addedNodes.forEach(tutto);
            else if (m.type === 'characterData') testo(m.target);
            else attributi(m.target);
        });
    }).observe(document.documentElement, { childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTI, subtree: true });

    tutto(document.documentElement);
    document.addEventListener('DOMContentLoaded', function () {
        tutto(document.body);
        // le figure della guida RouteSplitter stanno in shadow DOM
        document.querySelectorAll('.shot').forEach(function (el) { if (el.shadowRoot) el.shadowRoot.childNodes.forEach(tutto); });
    });
})();
