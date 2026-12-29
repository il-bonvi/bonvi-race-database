#!/usr/bin/env python3
"""
archivio.py — Lettura e scrittura dei dati delle gare (senza interfaccia).

Usato da gestisci_gare.py e genera_report.py; i test sono in test_archivio.py.
Regola sui GPX: un gpx_reference punta sempre a uno slug che ha il proprio file.
Prima di cancellare o rinominare quel file, chi lo richiamava viene aggiornato.
"""
import json
import logging
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from race_utils import (
    prova_nome,
    slugify,
    update_gares_index as _update_gares_index_util,
)

logger = logging.getLogger(__name__)

# Campi usati solo dal modulo di inserimento: non vanno salvati
CAMPI_INTERNI = ('_center_lat', '_center_lon')


def imposta_cartella(radice: Path):
    """Punta tutte le cartelle dati sotto `radice` (i test ne usano una temporanea)."""
    global ARCHIVIO_DIR, GARE_DIR, GPX_DIR, PUBLIC_GARE_DIR, PUBLIC_GPX_DIR
    ARCHIVIO_DIR = Path(radice)
    GARE_DIR = ARCHIVIO_DIR / "gare-sorgenti" / "dettagli"
    GPX_DIR = ARCHIVIO_DIR / "gare-sorgenti" / "gpx"
    PUBLIC_GARE_DIR = ARCHIVIO_DIR / "public" / "gare-sorgenti" / "dettagli"
    PUBLIC_GPX_DIR = ARCHIVIO_DIR / "public" / "gare-sorgenti" / "gpx"


def crea_cartelle():
    for d in (GARE_DIR, GPX_DIR, PUBLIC_GARE_DIR, PUBLIC_GPX_DIR):
        d.mkdir(parents=True, exist_ok=True)


imposta_cartella(Path(__file__).parent.parent)


# ── NUMERI DEI MODULI ─────────────────────────────────────────────────────────

def parse_numero(testo) -> float | None:
    """'12,5' → 12.5; vuoto → None; testo non numerico → ValueError."""
    t = str(testo if testo is not None else '').strip().replace(',', '.')
    if not t:
        return None
    n = float(t)
    if not 0 <= n < 1e7:
        raise ValueError(testo)
    return n


class PerGiro:
    """Km e dislivello di un giro, per ricalcolare i totali quando cambiano i giri.

    Ricorda cosa ha scritto nei campi: se il testo è diverso, l'ha cambiato
    l'utente e il valore del giro si ricava da lì.
    """
    def __init__(self, giri=1, km=None, elev=None, testo_km='', testo_elev=''):
        self.giri = max(1, int(giri or 1))
        self.base = {'km': km or None, 'elev': elev or None}
        self.scritto = {'km': str(testo_km), 'elev': str(testo_elev)}

    def leggi(self, testo_km, testo_elev):
        """Assorbe nei valori per giro quello che l'utente ha scritto a mano."""
        for k, testo in (('km', testo_km), ('elev', testo_elev)):
            if testo == self.scritto[k]:
                continue
            try:
                n = parse_numero(testo)
            except ValueError:
                continue
            self.base[k] = n / self.giri if n is not None else None
            self.scritto[k] = testo

    def totali(self, giri=None) -> tuple:
        """(testo_km, testo_dislivello) per `giri`; campo invariato se manca il valore."""
        self.giri = max(1, int(giri or self.giri))
        if self.base['km'] is not None:
            self.scritto['km'] = str(round(self.base['km'] * self.giri, 2))
        if self.base['elev'] is not None:
            self.scritto['elev'] = str(round(self.base['elev'] * self.giri))
        return self.scritto['km'], self.scritto['elev']


# ── FILE ──────────────────────────────────────────────────────────────────────

def leggi_gara(slug: str) -> dict | None:
    try:
        return json.loads((GARE_DIR / f"{slug}.json").read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning("leggi_gara: impossibile leggere '%s': %s", slug, exc)
        return None


def _tutte():
    for f in sorted(GARE_DIR.glob("*.json")):
        d = leggi_gara(f.stem)
        if d is not None:
            yield f.stem, d


def _scrivi(cartelle, nome: str, dati: dict):
    testo = json.dumps(dati, ensure_ascii=False, indent=2)
    for c in cartelle:
        c.mkdir(parents=True, exist_ok=True)
        (c / nome).write_text(testo, encoding='utf-8')


def _scrivi_gara(slug, dati):
    _scrivi((GARE_DIR, PUBLIC_GARE_DIR), f"{slug}.json", dati)


def _scrivi_gpx(slug, punti):
    _scrivi((GPX_DIR, PUBLIC_GPX_DIR), f"{slug}-gpx.json", {"slug": slug, "gpx_points": punti})


def _punti(slug) -> list | None:
    try:
        return json.loads((GPX_DIR / f"{slug}-gpx.json").read_text(encoding='utf-8')).get('gpx_points')
    except (OSError, ValueError):
        return None


def _cancella(slug, dettagli=True, gpx=True):
    percorsi = []
    if dettagli:
        percorsi += [GARE_DIR / f"{slug}.json", PUBLIC_GARE_DIR / f"{slug}.json"]
    if gpx:
        percorsi += [GPX_DIR / f"{slug}-gpx.json", PUBLIC_GPX_DIR / f"{slug}-gpx.json"]
    for p in percorsi:
        p.unlink(missing_ok=True)


# ── RIFERIMENTI GPX ───────────────────────────────────────────────────────────

def punto_arrivo(punti: list | None = None, riferimento: str | None = None,
                 slug: str | None = None) -> tuple | None:
    """(lat, lon) dell'arrivo, per cercare il luogo. Vale il percorso che si vedrà
    sul sito: il GPX richiamato, altrimenti quello in memoria, altrimenti quello
    già salvato per `slug`."""
    if riferimento:
        punti = _punti(resolve_gpx_slug(riferimento) or riferimento)
    elif not punti and slug:
        punti = _punti(resolve_gpx_slug(slug) or slug)
    if not punti:
        return None
    return punti[-1]['lat'], punti[-1]['lon']


def sposta_riferimenti(mappa: dict, escludi=()):
    """Sostituisce i gpx_reference secondo `mappa` (vecchio → nuovo), anche
    negli elenchi 'tappe'. Un riferimento a se stessi viene tolto."""
    if not mappa:
        return
    for slug, d in list(_tutte()):
        if slug in escludi:
            continue
        cambiato = False
        for voce, proprio in [(d, slug)] + [(t, t.get('slug')) for t in d.get('tappe', [])]:
            rif = voce.get('gpx_reference')
            if rif in mappa:
                if mappa[rif] == proprio:
                    voce.pop('gpx_reference')
                else:
                    voce['gpx_reference'] = mappa[rif]
                cambiato = True
        if cambiato:
            _scrivi_gara(slug, d)


def cedi_gpx(slug: str, escludi=()):
    """Il GPX di `slug` sta per sparire: se altre gare lo richiamano, passa alla
    prima di loro e le altre puntano a lei."""
    punti = _punti(slug)
    if not punti:
        return
    fuori = set(escludi) | {slug}
    eredi = [s for s, d in _tutte() if s not in fuori and d.get('gpx_reference') == slug]
    if eredi:
        _scrivi_gpx(eredi[0], punti)
        sposta_riferimenti({slug: eredi[0]}, escludi)


def slug_occupato(slug: str, originale: str | None = None, propri=()) -> str | None:
    """Motivo per cui `slug` non si può usare, oppure None."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+', slug or ''):
        return f"Slug non valido: '{slug}' (solo lettere, numeri, - e _)"
    if slug == originale or slug in propri:
        return None
    if (GARE_DIR / f"{slug}.json").exists():
        return f"Esiste già una gara con slug '{slug}'"
    if (GPX_DIR / f"{slug}-gpx.json").exists() and gpx_is_referenced(slug):
        return f"Il GPX '{slug}' è usato da altre gare: scegli un altro slug"
    return None


def update_gares_index():
    """Wrapper locale — delega a race_utils con i path del progetto."""
    _update_gares_index_util(gare_dir=GARE_DIR, archivio_dir=ARCHIVIO_DIR)


# ── ESTRAZIONE SERIE ──────────────────────────────────────────────────────────

def get_all_race_series() -> list:
    """Estrae tutte le serie uniche dai dati delle gare (escludendo tappe individuali)."""
    series_set = set()
    for json_file in GARE_DIR.glob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding='utf-8'))
            if data.get('tipo') == 'tappa':
                continue
            race_series = data.get('race_series', '')
            if race_series:
                series_set.add(race_series)
        except Exception as exc:
            logger.warning("get_all_race_series: impossibile leggere '%s': %s", json_file, exc)
    return sorted(series_set)


# ── UTILITÀ ──────────────────────────────────────────────────────────────────

def load_all_races():
    """Carica tutte le gare da gare-sorgenti/"""
    races = []
    for json_file in sorted(GARE_DIR.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding='utf-8'))
            races.append((data.get("slug", "?"), data))
        except Exception as exc:
            logger.warning("load_all_races: impossibile leggere '%s': %s", json_file, exc)
    return races


def gpx_is_referenced(target_slug: str, exclude_slugs: set | None = None) -> bool:
    """Ritorna True se esiste una gara che usa gpx_reference=target_slug."""
    exclude = exclude_slugs or set()
    for json_file in GARE_DIR.glob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding='utf-8'))
        except Exception as exc:
            logger.warning("gpx_is_referenced: impossibile leggere '%s': %s", json_file, exc)
            continue
        if data.get('slug') in exclude:
            continue
        if data.get('gpx_reference') == target_slug:
            return True
        if data.get('tipo') == 'tappa' and data.get('gpx_reference') == target_slug:
            return True
    return False


def resolve_gpx_slug(slug: str, max_depth: int = 8) -> str | None:
    """Segue la catena di gpx_reference fino allo slug che ha DAVVERO un file GPX.

    Serve perché un riferimento deve puntare sempre alla sorgente reale del
    tracciato: se punta a una gara/tappa che a sua volta è solo un riferimento
    (nessun file -gpx.json proprio) il viewer non trova nessun punto e il
    percorso non si carica.
    Ritorna None se la catena non porta a nessun file GPX.
    """
    seen: set[str] = set()
    current = slug
    while current and current not in seen and len(seen) < max_depth:
        if (GPX_DIR / f"{current}-gpx.json").exists():
            return current
        seen.add(current)
        details = GARE_DIR / f"{current}.json"
        if not details.exists():
            return None
        try:
            current = json.loads(details.read_text(encoding='utf-8')).get('gpx_reference')
        except Exception as exc:
            logger.warning("resolve_gpx_slug: impossibile leggere '%s': %s", details, exc)
            return None
    return None


def get_reference_info(slug: str) -> dict:
    """Legge da una gara/tappa esistente i dati che vanno ereditati quando se ne
    riusa il GPX: numero di giri, km/dislivello totali e del singolo giro.

    Per le tappe il numero di giri può mancare nel JSON della tappa (vive nell'array
    'tappe' della corsa madre): in quel caso viene letto da lì.
    """
    info = {'giri': 1, 'distanza_km': None, 'dislivello_m': None, 'luogo': None,
            'disciplina': None, '_base_km': None, '_base_elev': None}
    details = GARE_DIR / f"{slug}.json"
    if not details.exists():
        return info
    try:
        d = json.loads(details.read_text(encoding='utf-8'))
    except Exception as exc:
        logger.warning("get_reference_info: impossibile leggere '%s': %s", details, exc)
        return info

    meta = {}
    parent_slug = d.get('corsa_a_tappe_slug')
    if parent_slug and (GARE_DIR / f"{parent_slug}.json").exists():
        try:
            parent = json.loads((GARE_DIR / f"{parent_slug}.json").read_text(encoding='utf-8'))
            meta = next((t for t in parent.get('tappe', []) if t.get('slug') == slug), {})
        except Exception as exc:
            logger.warning("get_reference_info: impossibile leggere '%s': %s", parent_slug, exc)

    def pick(key):
        return d.get(key) if d.get(key) is not None else meta.get(key)

    try:
        giri = max(1, int(pick('giri') or 1))
    except (ValueError, TypeError):
        giri = 1
    info.update({
        'giri': giri,
        'distanza_km': pick('distanza_km'),
        'dislivello_m': pick('dislivello_m'),
        'luogo': pick('luogo'),
        'disciplina': pick('disciplina'),
        '_base_km': pick('_base_km'),
        '_base_elev': pick('_base_elev'),
    })
    # Metriche del singolo giro: se non salvate, si ricavano dal totale
    if info['_base_km'] is None and info['distanza_km']:
        info['_base_km'] = round(float(info['distanza_km']) / giri, 4)
    if info['_base_elev'] is None and info['dislivello_m']:
        info['_base_elev'] = round(float(info['dislivello_m']) / giri)
    return info


def save_race(slug: str, data: dict):
    """Salva i dettagli gara in gare-sorgenti/dettagli/ e, se presenti, i punti
    GPX in gare-sorgenti/gpx/{slug}-gpx.json. Sincronizza in public/.
    """
    # Imposta race_series automaticamente dal titolo solo se mancante/vuota
    if not data.get('race_series'):
        titolo = data.get('titolo')
        if titolo:
            data['race_series'] = slugify(titolo)
    else:
        # Converti a minuscolo per evitare inconsistenze
        data['race_series'] = data.get('race_series', '').lower().strip()

    # ── Estrai gpx_points (vanno nel file separato) ──────────────────────────
    gpx_points = data.pop('gpx_points', None)

    # ── Salva dettagli ────────────────────────────────────────────────────────
    json_path = GARE_DIR / f"{slug}.json"
    data_clean = {k: v for k, v in data.items() if v is not None and k not in CAMPI_INTERNI}
    json_str = json.dumps(data_clean, ensure_ascii=False, indent=2)
    json_path.write_text(json_str, encoding='utf-8')
    PUBLIC_GARE_DIR.mkdir(parents=True, exist_ok=True)
    (PUBLIC_GARE_DIR / f"{slug}.json").write_text(json_str, encoding='utf-8')

    # ── Salva GPX separato (solo se fornito) ──────────────────────────────────
    if gpx_points:
        gpx_data = {"slug": slug, "gpx_points": gpx_points}
        gpx_str = json.dumps(gpx_data, ensure_ascii=False, indent=2)
        GPX_DIR.mkdir(parents=True, exist_ok=True)
        (GPX_DIR / f"{slug}-gpx.json").write_text(gpx_str, encoding='utf-8')
        PUBLIC_GPX_DIR.mkdir(parents=True, exist_ok=True)
        (PUBLIC_GPX_DIR / f"{slug}-gpx.json").write_text(gpx_str, encoding='utf-8')

    # Aggiorna l'indice per la navigazione tra serie
    update_gares_index()


def delete_race(slug: str):
    """Elimina una gara singola; il suo GPX passa a chi lo richiamava."""
    cedi_gpx(slug)
    _cancella(slug)
    update_gares_index()


def rinomina_gara(vecchio: str, nuovo: str):
    """Sposta il GPX sotto il nuovo slug e aggiorna chi lo richiamava.
    I dettagli nuovi li scrive poi save_race."""
    punti = _punti(vecchio)
    if punti:
        _scrivi_gpx(nuovo, punti)
        sposta_riferimenti({vecchio: nuovo}, escludi={vecchio})
    else:
        sorgente = resolve_gpx_slug(vecchio)
        if sorgente:
            sposta_riferimenti({vecchio: sorgente}, escludi={vecchio})
    _cancella(vecchio)


def _scrivi_corsa(race_slug: str, main_data: dict, stages: list, tipo: str = 'corsa_a_tappe', livello: str | None = None):
    """Salva una corsa a tappe (o un campionato) con le sue tappe/prove.
    
    - race_slug: slug della corsa/campionato principale
    - main_data: dati principali (titolo, data, genere, categoria, luogo, ...)
    - stages: lista di dict con i dati di ogni tappa/prova:
        {numero, nome, slug_tappa, data, distanza_km, dislivello_m, disciplina, gpx_points (opz.),
         genere (opz., solo campionati), categoria (opz., solo campionati)}
    - tipo: 'corsa_a_tappe' (default) oppure 'campionato'
    - livello: per i campionati, es. 'Mondiale' / 'Europeo' (vedi LIVELLI_CAMPIONATO)
    """
    is_campionato = tipo == 'campionato'

    # ── Normalizza i riferimenti GPX ─────────────────────────────────────────
    # Un gpx_reference deve puntare sempre alla sorgente REALE del tracciato (uno
    # slug con un proprio file -gpx.json), mai a una tappa/gara che a sua volta è
    # solo un riferimento: nel viewer, in BMAP e nella pagina della corsa il
    # percorso non si caricherebbe. Si risolve quindi la catena, tenendo conto
    # sia dello stato in memoria di questa corsa (non ancora scritto su disco)
    # sia di quello su disco.
    _mem_own_gpx = {x['slug_tappa'] for x in stages if x.get('gpx_points') and not x.get('gpx_reference')}
    _mem_refs    = {x['slug_tappa']: x.get('gpx_reference') for x in stages if x.get('gpx_reference')}

    def _resolve_ref(ref):
        seen = set()
        while ref and ref not in seen:
            if ref in _mem_own_gpx:
                return ref
            seen.add(ref)
            if ref in _mem_refs:
                ref = _mem_refs[ref]
                continue
            return resolve_gpx_slug(ref) or ref
        return ref

    for s in stages:
        ref = s.get('gpx_reference')
        if ref:
            ref = _resolve_ref(ref)
            # Riferimento a se stessa: la tappa ha già il proprio GPX
            s['gpx_reference'] = None if ref == s['slug_tappa'] else ref

    stage_slugs_all = {x['slug_tappa'] for x in stages}
    refs_in_use     = {x.get('gpx_reference') for x in stages if x.get('gpx_reference')}

    # Campionati: il nome della prova è FISSO, ricavato da genere/categoria/disciplina
    # (es. "WJ Road Race", "WJ ITT"): mai un nome libero né "Prova N".
    if is_campionato:
        for s in stages:
            s['nome'] = prova_nome(s.get('genere'), s.get('categoria'), s.get('disciplina'))

    # Totali km/dislivello: per le corse a tappe è il percorso complessivo,
    # per i campionati è una somma puramente statistica (le prove restano gare
    # indipendenti, ma sapere quanti km "in totale" si sono disegnati è utile).
    total_km  = sum(float(s.get('distanza_km') or 0) for s in stages)
    total_elev = sum(float(s.get('dislivello_m') or 0) for s in stages)

    # Array tappe/prove (solo metadata per il JSON principale)
    tappe_meta = []
    for s in stages:
        tappa_meta = {
            "numero":       s['numero'],
            "nome":         s['nome'],
            "slug":         s['slug_tappa'],
            "data":         s.get('data', ''),
            "distanza_km":  s.get('distanza_km'),
            "dislivello_m": s.get('dislivello_m'),
            "disciplina":   s.get('disciplina', 'Strada'),
            "giri":         s.get('giri', 1) if s.get('giri', 1) > 1 else None,
            "gpx_reference": s.get('gpx_reference') or None,
        }
        if is_campionato:
            tappa_meta['genere']    = s.get('genere') or None
            tappa_meta['categoria'] = s.get('categoria') or None
            tappa_meta['luogo']     = s.get('luogo') or None
        if s.get('disciplina') == 'Tipo pista':
            tappa_meta['_base_km'] = s.get('_base_km')
            tappa_meta['_base_elev'] = s.get('_base_elev')
        tappe_meta.append({k: v for k, v in tappa_meta.items() if v is not None})

    # Aggiorna i campi del main_data
    main_data['tipo']         = tipo
    if is_campionato:
        main_data['livello']  = livello
    main_data['n_tappe']      = len(stages)
    main_data['distanza_km']  = round(total_km, 2) if total_km else None
    main_data['dislivello_m'] = round(total_elev)  if total_elev else None
    main_data['tappe']        = tappe_meta
    main_data['slug']         = race_slug
    if not main_data.get('race_series'):
        main_data['race_series'] = slugify(main_data.get('titolo', ''))
    else:
        # Converti a minuscolo per evitare inconsistenze
        main_data['race_series'] = main_data.get('race_series', '').lower().strip()

    # Salva JSON principale
    main_clean = {k: v for k, v in main_data.items() if v is not None}
    main_str = json.dumps(main_clean, ensure_ascii=False, indent=2)
    (GARE_DIR / f"{race_slug}.json").write_text(main_str, encoding='utf-8')
    PUBLIC_GARE_DIR.mkdir(parents=True, exist_ok=True)
    (PUBLIC_GARE_DIR / f"{race_slug}.json").write_text(main_str, encoding='utf-8')

    # Salva ogni tappa/prova come JSON separato + GPX se disponibile
    for s in stages:
        stage_slug = s['slug_tappa']
        # Per i campionati, genere/categoria sono quelli della singola prova
        # (diversi da prova a prova); per le corse a tappe si eredita dalla corsa
        stage_genere    = (s.get('genere') or main_data.get('genere', '')) if is_campionato else main_data.get('genere', '')
        stage_categoria = ([s.get('categoria')] if is_campionato and s.get('categoria') else main_data.get('categoria', []))
        # Campionati: solo il nome fisso della prova (es. "TEST WC — WJ Road Race"), senza "Prova N"
        nome_label = s['nome'] if is_campionato else f"Tappa {s['numero']}: {s['nome']}"
        stage_data = {
            "titolo":               f"{main_data['titolo']} — {nome_label}",
            "tipo":                 "tappa",
            "nome_tappa":           s['nome'],
            "numero_tappa":         s['numero'],
            "corsa_a_tappe_slug":   race_slug,
            "corsa_a_tappe_titolo": main_data['titolo'],
            "race_series":          main_data.get('race_series', ''),
            "data":                 s.get('data', ''),
            "genere":               stage_genere,
            "categoria":            stage_categoria,
            "disciplina":           s.get('disciplina', 'Strada'),
            "distanza_km":          s.get('distanza_km'),
            "dislivello_m":         s.get('dislivello_m'),
            "velocita_media_kmh":   s.get('velocita_media_kmh'),
            "luogo":                s.get('luogo') or main_data.get('luogo'),
            "slug":                 stage_slug,
            # Il viewer (gara.html) legge i giri dal JSON della tappa: senza questo
            # campo una tappa a più giri veniva mostrata come "1 giro".
            "giri":                 s.get('giri', 1) if s.get('giri', 1) > 1 else None,
        }
        gpx_reference = s.get('gpx_reference')
        if gpx_reference:
            stage_data['gpx_reference'] = gpx_reference
        # Aggiungi i dati del singolo giro se è Tipo pista
        if s.get('disciplina') == 'Tipo pista':
            if s.get('_base_km') is not None:
                stage_data['_base_km'] = s.get('_base_km')
            if s.get('_base_elev') is not None:
                stage_data['_base_elev'] = s.get('_base_elev')
        # Eredita WT dalla corsa a tappe principale
        if main_data.get('wt'):
            stage_data['wt'] = True
        stage_clean = {k: v for k, v in stage_data.items() if v is not None}
        stage_str = json.dumps(stage_clean, ensure_ascii=False, indent=2)
        (GARE_DIR / f"{stage_slug}.json").write_text(stage_str, encoding='utf-8')
        (PUBLIC_GARE_DIR / f"{stage_slug}.json").write_text(stage_str, encoding='utf-8')

        gpx_points = s.get('gpx_points')
        if gpx_reference:
            # La tappa ora usa il GPX di un'altra: il suo file proprio si elimina
            # SOLO se nessun altro lo sta usando come sorgente (altre tappe di
            # questa corsa, oppure gare/tappe di altre corse). Prima veniva
            # cancellato sempre e i riferimenti che puntavano qui restavano
            # orfani → percorso non caricato.
            still_needed = (
                stage_slug in refs_in_use
                or gpx_is_referenced(stage_slug, exclude_slugs=stage_slugs_all | {race_slug})
            )
            if not still_needed:
                for p in [
                    GPX_DIR / f"{stage_slug}-gpx.json",
                    PUBLIC_GPX_DIR / f"{stage_slug}-gpx.json",
                ]:
                    if p.exists():
                        p.unlink()
        elif gpx_points:
            gpx_data = {"slug": stage_slug, "gpx_points": gpx_points}
            gpx_str  = json.dumps(gpx_data, ensure_ascii=False, indent=2)
            GPX_DIR.mkdir(parents=True, exist_ok=True)
            (GPX_DIR / f"{stage_slug}-gpx.json").write_text(gpx_str, encoding='utf-8')
            PUBLIC_GPX_DIR.mkdir(parents=True, exist_ok=True)
            (PUBLIC_GPX_DIR / f"{stage_slug}-gpx.json").write_text(gpx_str, encoding='utf-8')

    update_gares_index()


def save_stage_race(race_slug: str, main_data: dict, stages: list, tipo: str = 'corsa_a_tappe',
                    livello: str | None = None, originale: str | None = None):
    """Salva una corsa a tappe o un campionato.

    `originale` è lo slug della corsa che si sta modificando. Ogni tappa già
    esistente porta in '_slug_originale' lo slug che aveva: da lì si capisce
    quali tappe sono state rimosse o rinominate.
    """
    prima = (leggi_gara(originale) or {}) if originale else {}
    vecchie = {t.get('slug') for t in prima.get('tappe', []) if t.get('slug')}
    tenute = {s['_slug_originale']: s['slug_tappa'] for s in stages if s.get('_slug_originale') in vecchie}
    rimosse = vecchie - set(tenute)
    mappa = {v: n for v, n in tenute.items() if v != n}
    nuove = {s['slug_tappa'] for s in stages}

    # Tracciati in memoria prima di scrivere o cancellare qualcosa
    for s in stages:
        v = s.get('_slug_originale')
        rif = s.get('gpx_reference')
        if v in mappa and not s.get('gpx_points') and not rif:
            s['gpx_points'] = _punti(v)
        if rif in rimosse:          # richiamava una tappa tolta: si tiene il tracciato
            s['gpx_points'], s['gpx_reference'] = _punti(rif), None
        elif rif in mappa:
            s['gpx_reference'] = mappa[rif]

    interne = vecchie | nuove | {race_slug, originale}
    for slug in rimosse:
        cedi_gpx(slug, escludi=interne)
    sposta_riferimenti(mappa, escludi=interne)

    # Niente GPX: non deve restare quello di chi occupava prima quello slug
    for s in stages:
        if s.get('gpx_points') or s.get('gpx_reference'):
            continue
        if s.get('_gpx_rimosso') or s.get('_slug_originale') != s['slug_tappa']:
            if s.get('_gpx_rimosso'):
                cedi_gpx(s['slug_tappa'], escludi=interne)
            _cancella(s['slug_tappa'], dettagli=False)

    _scrivi_corsa(race_slug, main_data, stages, tipo=tipo, livello=livello)

    for slug in vecchie - nuove:
        _cancella(slug)
    if originale and originale != race_slug:
        _cancella(originale, gpx=False)
    update_gares_index()


def delete_stage_race(slug: str, tappe: list):
    """Elimina una corsa a tappe e tutte le sue tappe."""
    proprie = {t['slug'] for t in tappe if t.get('slug')}
    for tappa in proprie:
        cedi_gpx(tappa, escludi=proprie | {slug})
    for tappa in proprie:
        _cancella(tappa)
    _cancella(slug, gpx=False)
    update_gares_index()


def elimina_tappa(slug: str):
    """Toglie una sola tappa o prova, anche dall'elenco della corsa. Le altre
    non vengono rinumerate (i loro indirizzi restano validi)."""
    madre = (leggi_gara(slug) or {}).get('corsa_a_tappe_slug')
    corsa_dati = leggi_gara(madre) if madre else None
    if corsa_dati is None:
        delete_race(slug)
        return
    if len(corsa_dati.get('tappe', [])) <= 1:
        raise ValueError("È l'unica tappa: elimina l'intera corsa.")
    cedi_gpx(slug)
    corsa_dati = leggi_gara(madre)      # cedi_gpx può averla aggiornata
    tappe = [t for t in corsa_dati.get('tappe', []) if t.get('slug') != slug]
    corsa_dati['tappe'] = tappe
    corsa_dati['n_tappe'] = len(tappe)
    for chiave, cifre in (('distanza_km', 2), ('dislivello_m', None)):
        totale = sum(float(t.get(chiave) or 0) for t in tappe)
        if totale:
            corsa_dati[chiave] = round(totale, cifre)
        else:
            corsa_dati.pop(chiave, None)
    _scrivi_gara(madre, corsa_dati)
    _cancella(slug)
    update_gares_index()


def _git(*args, entrata=None, timeout=60):
    # LC_ALL=C: i messaggi di git restano in inglese e si possono riconoscere
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', LC_ALL='C', GIT_LITERAL_PATHSPECS='1')
    return subprocess.run(["git", *args], cwd=ARCHIVIO_DIR, capture_output=True, text=True,
                          input=entrata, encoding='utf-8', errors='replace', env=env, timeout=timeout)


def solo_gare(percorso: str) -> bool:
    """True per i file che cambiano quando si gestiscono le gare."""
    return (percorso.startswith('gare-sorgenti/')
            or percorso in ('public/gare-index.json', 'public/gare-catalogo.json'))


def modifiche_git() -> dict | None:
    """{percorso: 'nuovo' | 'modificato' | 'eliminato'} rispetto all'ultimo commit
    (None se git non risponde)."""
    try:
        r = _git("status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None

    def stato(codice):
        if 'D' in codice:
            return 'eliminato'
        return 'nuovo' if codice == '??' or 'A' in codice else 'modificato'

    return {voce[3:]: stato(voce[:2]) for voce in sorted(r.stdout.split('\0'), key=lambda v: v[3:]) if voce}


def git_push_changes(message: str = None, files: list | None = None) -> tuple:
    """Commit e push. `files` limita il commit a quei percorsi (None = tutto).
    Ritorna (riuscito, messaggio)."""
    git = _git
    try:
        da_file = ["--pathspec-from-file=-", "--pathspec-file-nul"]
        elenco = '\0'.join(files) if files else None
        if files is None:
            r = git("add", ".")
        elif files:
            r = git("add", "-A", *da_file, entrata=elenco)
        else:
            r = None
        if r is not None and r.returncode:
            return False, f"❌ Errore git add: {r.stderr}"
        # c'è qualcosa da committare?
        if files != [] and git("diff", "--cached", "--quiet").returncode:
            testo = message or f"Update races database - {datetime.now():%Y-%m-%d %H:%M}"
            r = git("commit", "-m", testo, *(da_file if files else []), entrata=elenco)
            if r.returncode:
                return False, f"❌ Errore commit: {r.stderr or r.stdout}"
        r = git("push")
        if r.returncode:
            if 'rejected' in r.stderr or 'fetch first' in r.stderr:
                return False, ("❌ Push rifiutato: online ci sono modifiche che qui mancano.\n"
                               "Fai 'git pull' e ripeti il push.")
            if 'could not read' in r.stderr or 'Authentication failed' in r.stderr:
                return False, "❌ Errore di autenticazione Git: controlla le credenziali."
            return False, f"❌ Push non riuscito:\n{r.stderr}"
        return True, "✅ Push completato con successo!"
    except subprocess.TimeoutExpired:
        return False, "❌ Timeout: git non ha risposto entro 60 s"
    except FileNotFoundError:
        return False, "❌ Git non trovato. Assicurati che sia installato."
    except OSError as exc:
        return False, f"❌ Errore: {exc}"
