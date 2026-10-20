# Mappa repo — bonvi-race-database
Sito Astro su GitHub Pages + generatori Python con GUI (tkinter) per il database gare. Non esplorare con find/ls ricorsivi.

## Cartelle
- `gare-sorgenti/{dettagli,gpx}` JSON gare/tracce (~258 file)
- `generator/` gestisci_gare.py (GUI), race_utils.py, genera_report.py
- `src/pages` (index, archivio, bmap, campionati, come-rilevate-salite, faq, progetto, contattami), `src/pages/gare/[slug].astro`, `src/components`, `src/layouts/Base.astro`, `src/lib/gare.js`
- `public/` gara.html (**importante: non rimuovere né riscrivere**), gare-index.json
- `.github/workflows/deploy.yml`, `info/`, `changelogs/` + `.git` (gestiti dall'utente)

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
- gara.html (3637): style 33-1106, script 1107-fine (getDisplayData 1365, drawClimbsOnMap 3090)
- gare.js (410): countryFlagCode 196, prove 295-364, paeseNome 316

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
