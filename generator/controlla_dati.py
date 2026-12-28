"""
Controllo dei dati delle gare (sola lettura: non modifica nulla).

Uso:  python generator/controlla_dati.py
      python generator/controlla_dati.py --pulisci   (unica opzione che scrive:
      toglie dai JSON i campi interni del modulo, _center_lat/_center_lon)
Gira anche da solo quando si fa il push da gestisci_gare.py.

ERRORI = qualcosa sul sito non funziona. AVVISI = da controllare.
"""
import json
import sys
from pathlib import Path

from race_utils import _haversine, validate_date_string

ROOT = Path(__file__).parent.parent
MADRI = ('corsa_a_tappe', 'campionato')


def _leggi(path: Path, errori: list):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception as exc:
        errori.append(f"{path.name}: file illeggibile ({exc})")
        return None


def controlla(root: Path = ROOT) -> tuple:
    """Ritorna (errori, avvisi)."""
    errori, avvisi = [], []
    cartella = root / 'gare-sorgenti'

    gare = {}
    for p in sorted((cartella / 'dettagli').glob('*.json')):
        d = _leggi(p, errori)
        if d is not None:
            gare[p.stem] = d

    km_gpx = {}  # slug -> lunghezza in km della traccia
    for p in sorted((cartella / 'gpx').glob('*-gpx.json')):
        slug = p.name[:-len('-gpx.json')]
        d = _leggi(p, errori)
        punti = (d or {}).get('gpx_points') or []
        try:
            km_gpx[slug] = sum(_haversine(a['lat'], a['lon'], b['lat'], b['lon'])
                               for a, b in zip(punti, punti[1:])) / 1000
        except (KeyError, TypeError):
            km_gpx[slug] = 0
        if d is not None and (len(punti) < 2 or not km_gpx[slug]):
            errori.append(f"{p.name}: traccia vuota o rovinata")

    usati = set()
    for slug, g in gare.items():
        if g.get('slug') != slug:
            errori.append(f"{slug}: il campo slug ({g.get('slug')}) non corrisponde al nome del file")
        if g.get('data') and not validate_date_string(g['data']):
            errori.append(f"{slug}: data non valida ({g['data']})")

        madre = g.get('corsa_a_tappe_slug')
        if madre and madre not in gare:
            errori.append(f"{slug}: tappa della corsa {madre}, che non esiste")

        if g.get('tipo') in MADRI:
            for t in g.get('tappe', []):
                st = t.get('slug')
                tappa = gare.get(st)
                if tappa is None:
                    errori.append(f"{slug}: manca il file della tappa {st}")
                    continue
                if (t.get('giri') or 1) != (tappa.get('giri') or 1):
                    avvisi.append(f"{st}: giri diversi (corsa: {t.get('giri') or 1}, tappa: {tappa.get('giri') or 1})")
                if t.get('gpx_reference') != tappa.get('gpx_reference'):
                    avvisi.append(f"{st}: GPX richiamato diverso tra corsa ({t.get('gpx_reference') or 'nessuno'}) "
                                  f"e tappa ({tappa.get('gpx_reference') or 'nessuno'})")
            continue

        rif = g.get('gpx_reference')
        if rif:
            usati.add(rif)
            if rif not in km_gpx:
                errori.append(f"{slug}: richiama il GPX di {rif}, che non ha un file GPX")
                continue
        sorgente = rif or slug
        if sorgente not in km_gpx:
            avvisi.append(f"{slug}: nessun percorso")
            continue

        # Distanza dichiarata contro traccia × giri (tolleranza 7%)
        km, lungo = g.get('distanza_km'), km_gpx[sorgente]
        try:
            giri = int(g.get('giri') or 1)
            if km and lungo and abs(float(km) / (lungo * giri) - 1) > 0.07:
                avvisi.append(f"{slug}: {km} km dichiarati, ma la traccia è {lungo:.1f} km × {giri} giri")
        except (ValueError, TypeError, ZeroDivisionError):
            errori.append(f"{slug}: distanza o numero di giri non numerici")

    for slug in km_gpx:
        if slug not in gare and slug not in usati:
            avvisi.append(f"{slug}-gpx.json: traccia che nessuna gara usa")

    return errori, avvisi


def riassunto(errori: list, avvisi: list, massimo: int = 0) -> str:
    righe = [f"ERRORE  {m}" for m in errori] + [f"avviso  {m}" for m in avvisi]
    if massimo and len(righe) > massimo:
        righe = righe[:massimo] + [f"… e altri {len(righe) - massimo}"]
    return "\n".join(righe)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')  # console Windows
    if '--pulisci' in sys.argv:
        import archivio
        n = 0
        for f in sorted(archivio.GARE_DIR.glob('*.json')):
            d = archivio.leggi_gara(f.stem)
            if d and any(k in d for k in archivio.CAMPI_INTERNI):
                archivio._scrivi_gara(f.stem, {k: v for k, v in d.items() if k not in archivio.CAMPI_INTERNI})
                n += 1
        print(f"Puliti {n} file")
    errori, avvisi = controlla()
    if errori or avvisi:
        print(riassunto(errori, avvisi))
    print(f"\n{len(errori)} errori, {len(avvisi)} avvisi")
    sys.exit(1 if errori else 0)
