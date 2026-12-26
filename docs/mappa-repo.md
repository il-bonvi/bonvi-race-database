# Mappa repo — bonvi-race-database
Sito Astro su GitHub Pages + generatori Python con GUI (tkinter) per il database gare. Non esplorare con find/ls ricorsivi.

## Cartelle
- `gare-sorgenti/{dettagli,gpx}` JSON gare/tracce (~258 file)
- `generator/` gestisci_gare.py (GUI), race_utils.py, genera_report.py
- `src/pages` (index, archivio, bmap, campionati, come-rilevate-salite, come-usare-routesplitter (guida RouteSplitter, stili di layout copiati da come-rilevate-salite; figure = HTML statico estratto da RouteSplitter in `src/guida-routesplitter/*.html`, mostrato in shadow DOM con core.css e routesplitter.css: da riestrarre se cambia il markup), faq, progetto, contattami), `src/pages/gare/[slug].astro`, `src/components` (GaraCard, LangSwitcher, **Sidebar**: barra laterale unica con marchio + menu a gruppi, usata da tutte le pagine; contenuto di pagina nello slot, es. filtri; definisce `window.brdCount` per i contatori `.db-n` animati; animazioni comuni in Base.astro; testi che girano in `public/brd-testo.js`; apertura anni/mesi in `src/lib/accordion.js`; animazioni del viewer in `public/viewer/gara.js`, che avvolge funzioni dei core), `src/layouts/Base.astro`, `src/lib/gare.js`
- `public/` gara.html (guscio ~270 righe: **importante, non rimuovere**; logica e stile in `public/viewer/`), `public/viewer/` (core-*.js + core.css condivisi con la repo standalone dell'index.html; gara.js + gara.css solo BRD), gare-index.json
- `.github/workflows/deploy.yml`, `info/`, `changelogs/` + `.git` (gestiti dall'utente)

## Mini profili
`src/lib/profilo.js` genera in build `/profilo/<slug>.svg` (route `pages/profilo/[slug].svg.js`, componente `MiniProfilo.astro`): card gare singole, tappe, prove di campionato, righe nazionali. Colori e smoothing da `viewer/core-data.js`.

## Licenze
Codice AGPL, nome e logo riservati, nessuna licenza sui dati gara (scelta): `README.md`, sezione "Licenze e crediti" di `progetto.astro` (importa `docs/THIRD-PARTY.md`) e risposta in `faq.astro` vanno tenuti allineati. Nuove librerie/font/servizi → aggiungerli a docs/THIRD-PARTY.md.

## Comandi
`npm run dev|build|preview` · `python generator/gestisci_gare.py` · `python generator/genera_report.py [file.gpx]`

## Pipeline
GPX → race_utils.py → JSON in gare-sorgenti → deploy copia in public/gare-sorgenti → Astro + public/gara.html (iframe in `[slug].astro` ~r.1145).

## File grandi (righe indicative, leggere con sed)
- gestisci_gare.py (3841): funzioni 77-541 (save_stage_race 263, git_push 472); RaceManagerApp 541: lista/filtri 709-843, add_race 987, form gara 1320-2016, form tappe 2024-3516, edit 3516, preview 3691, push 3823
- race_utils.py (451): costanti/NAT 31-66, PAESI_BANDIERA 136, prova_nome/sigla 122-128, parse_gpx 204, update_gares_index 364
- genera_report.py (722): ask_metadata 181, main 589
- [slug].astro (1407): frontmatter 1-260, style 309-870, script 871, 1149
- bmap.astro (1349): frontmatter 1-195, script 318-1246, style 1246
- come-rilevate-salite.astro (868): script 191-719, style 719
- public/viewer/ (ex monolite gara.html): core-state (stato, smoothing), core-data (LTTB, getDisplayData, processRoute → hook showRoute), core-stats (updateStats), core-map (initMap), core-streetview, core-elevation (buildElevationChart), core-climbs (rilevamento salite, UI, dettaglio, drawClimbsOnMap), core-predict (tempo/velocità/VAM nel dettaglio salita; default in PREDICT_DEFAULTS; si costruisce da solo); gara.js (giri, Scarica GPX, caricamento ?gara=slug, showRoute); gara.css (giri, Scarica GPX, #load-error). Caricati in ordine da gara.html con ?v= di cache busting. I core-*.js e core.css vanno tenuti identici alla repo standalone (index.html + standalone.js/css)
- Da fare: portare core-predict (file, riga in core-climbs, stile in core.css, script) nella repo standalone, con core-elevation/streetview/climbs (larghezza altimetria in window._elevW, percentuali raggruppate); calcolo inverso tempo → W/kg; eventuali tempi per sezioni
- gare.js (410): countryFlagCode 196, prove 295-364, paeseNome 316

## Pagina "RouteSplitter" (solo BRD, scheletro fatto)
`public/routesplitter.html` + `public/viewer/routesplitter.js/css`, pulsante "RouteSplitter" in gara.html. Riusa core-state/data/map/streetview/climbs/predict + gara.js (caricamento, giri, stessa mappa); funzioni non usate sostituite da stub in routesplitter.html. Scelte salvate in `brd-routesplitter-<slug>`. Spiegazione dei parametri di calcolo (pulsanti i) in `RS_INFO` di routesplitter.js, con gli stessi testi nella guida `come-usare-routesplitter` (sezione 4) e le traduzioni in brd-en.js: si aggiornano insieme. Link su CdA, Crr e Drivetrain loss come in Bonvi Cycling Tools (`RS_LINK`).
- W/kg senza default (campo vuoto + suggerimenti in `SUGGERIMENTI_WKG`)
- W/kg: salite rilevate intatte sempre; settori custom solo con pendenza media ≥ `RS_MIN_GRADE` (4%), a scelta nella colonna Calcolo
- Si imposta la media totale: la velocità fuori salita è ricavata. Si apre come pagina a sé (cronologia del browser). Layout: totali, profilo in stile RS, mappa (a richiesta sulla stessa riga del profilo, pulsante `#rs-move`), tabella (zoom, tooltip, numeri dei punti anche in mappa). Nessuna esportazione (PDF, PNG, sezioni) per ora, per scelta. Ingranaggio: parametri di calcolo e di rilevamento salite (`RS.det`, per gara; `RS_DET`). Istruzioni brevi in testa con link alla guida. Punti: profilo (clic vuoto aggiunge, clic punto seleziona, trascina sposta) o campi km da/a in ogni riga. Hover e zoom del profilo si riflettono sulla mappa
- Da fare: analisi avanzata di ogni gara per W/kg realistici per categoria; standalone (con core-predict)
- Roadmap (futuro): timeline a tempo (altimetria con le ore in ascissa) con punti di rifornimento e grammi di carboidrati per intervallo

## Prossimo passo: editor salite, solo admin (piano da fare, non iniziato)
Tool per modificare le salite di una gara, salvarle e dare loro un nome (anche partendo dal rilevamento automatico). Lo usa solo Andrea. Da decidere nel piano: dove salvarle (nella repo, per gara) e come limitare l'accesso su un sito statico.

## Da fare (in coda)
- Inglese: pagina gara e RouteSplitter fatti (`public/brd-en.js`: dizionario applicato al testo a schermo, i core restano invariati; ogni nuovo testo italiano va aggiunto lì). Guide `come-rilevate-salite` e `come-usare-routesplitter`: testi doppi `lang="it"`/`lang="en"` (stringhe JS con `TX()`), vanno modificati insieme
- Copiare nella repo standalone core.css (nuovo stile Street View), core-streetview.js (credito Esri) e core-map.js
- Chiave API Esri per le foto aeree (in core-streetview.js)

## Sync
`src/lib/gare.js` ↔ `generator/race_utils.py`: paesi/bandiere e prove (prova_nome/prova_sigla). Se ne modifichi uno, controlla l'altro.

## Non aprire (salvo richiesta)
gare-sorgenti/gpx/*, gare-sorgenti/dettagli/*, package-lock.json, LICENSE, public/png-logo/*, public/gare-index.json, info/token.md, changelogs/*

## Regole di lavoro
- **Consegna**: zip `bonvi-race-database-consegna.zip`, SOLO file modificati/creati, completi, stessi percorsi, radice = radice repo; mai invariati né repo intera. Controllo con `unzip -l`.
- **Cumulativa**: base = ultimo zip/repo inviato; ogni consegna ha TUTTI i file toccati dalla base (versione finale); "File da eliminare" cumulativo; ricarica = da zero; base incerta → chiedere.
- **Risposta**: elenca file dello zip (nuovi/precedenti); chiudi con "File da eliminare" (o "nessuno"); spostato = vecchio in eliminare. Mai proporre di eliminare cartelle dell'utente.
- **File pesanti**: no lockfile, spec, fixture, GPX salvo necessità.
- **Documentazione**: niente registro modifiche; aggiorna la mappa solo se cambiano struttura/stato/prossimi passi.
- **Git**: niente commit né .git nello zip.
