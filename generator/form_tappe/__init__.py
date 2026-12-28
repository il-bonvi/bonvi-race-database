"""Modulo di inserimento/modifica di corse a tappe e campionati.

    __init__.py    finestra e ordine di costruzione (classe FormTappe)
    dati_corsa.py  dati principali della corsa
    elenco.py      elenco delle tappe/prove
    pannello.py    campi della tappa selezionata
    gpx.py         percorso e luogo della tappa
    salva.py       controlli e salvataggio

La logica sui file è in archivio.py.
"""
import json
import tkinter as tk

from archivio import GARE_DIR, GPX_DIR, resolve_gpx_slug
from ui_comune import BG
from .dati_corsa import CampiCorsa
from .elenco import ElencoTappe
from .pannello import PannelloTappa
from .gpx import GpxTappa
from .salva import Salvataggio


class FormTappe(CampiCorsa, ElencoTappe, PannelloTappa, GpxTappa, Salvataggio):
    """Form completo per creare/modificare una corsa a tappe o un campionato.

tipo_evento: 'corsa_a_tappe' o 'campionato'. Se non passato, viene dedotto
da initial_data['tipo'] (utile per apertura in modifica), con fallback
a 'corsa_a_tappe'. Determina in modo FISSO quali campi mostrare — non è
più un dropdown modificabile a form aperto: una corsa a tappe e un
campionato sono entità diverse fin dal bottone con cui si crea la gara.
    """

    def __init__(self, app, initial_data=None, is_new=True, tipo_evento=None):
        self.app = app
        self._prepara_stato(initial_data, is_new, tipo_evento)
        self._costruisci_finestra()
        self._costruisci_dati_corsa()
        self._costruisci_elenco()
        self._costruisci_pannello()
        self._popola()
        self._costruisci_bottoni()
        self._dimensiona()

    def _prepara_stato(self, initial_data, is_new, tipo_evento):
        self.is_new = is_new
        if tipo_evento is None:
            tipo_evento = (initial_data or {}).get('tipo') or 'corsa_a_tappe'

        if tipo_evento not in ('corsa_a_tappe', 'campionato'):
            tipo_evento = 'corsa_a_tappe'

        self.is_campionato = tipo_evento == 'campionato'

        self.win = tk.Toplevel(self.app.root)

        titolo_finestra = "Nuovo campionato" if self.is_campionato else "Nuova corsa a tappe"

        self.win.title(titolo_finestra if self.is_new else f"Modifica: {(initial_data or {}).get('titolo', '')}")

        self.win.configure(bg=BG)

        # ── dati interni ───────────────────────────────────────────────────
        self.data = (initial_data or {}).copy()

        duplicate_mode = bool(self.data.pop('_duplicate_from', False))

        # Lista tappe: ognuna è un dict con chiavi:
        #   numero, nome, slug_tappa, data, disciplina, distanza_km, dislivello_m, luogo, velocita_media_kmh, gpx_points
        self.stages: list[dict] = []

        if self.data.get('tappe'):
            for t in self.data['tappe']:
                stage_slug = t.get('slug', '')
                
                # Carica i dati completi della tappa dal file JSON separato se esiste
                tappa_completa = {}
                tappa_json_path = GARE_DIR / f"{stage_slug}.json"
                if tappa_json_path.exists():
                    try:
                        tappa_completa = json.loads(tappa_json_path.read_text(encoding='utf-8'))
                    except Exception:
                        pass
                
                gpx_reference = None
                if duplicate_mode and stage_slug:
                    # Il duplicato riusa il tracciato dell'originale. Se la tappa
                    # originale è a sua volta solo un riferimento (nessun GPX proprio)
                    # bisogna puntare alla SUA sorgente, non alla tappa: altrimenti
                    # nasce un riferimento a un file che non esiste e il percorso
                    # non si carica.
                    gpx_reference = resolve_gpx_slug(stage_slug)
                else:
                    gpx_reference = tappa_completa.get('gpx_reference') or t.get('gpx_reference')
                    if gpx_reference:
                        # Auto-riparazione di riferimenti già "a catena"
                        gpx_reference = resolve_gpx_slug(gpx_reference) or gpx_reference
                        if gpx_reference == stage_slug:
                            gpx_reference = None

                # ricarica i gpx_points dal file, se esiste e non e' un riferimento
                gpx_pts = None
                if not gpx_reference:
                    gpx_path = GPX_DIR / f"{stage_slug}-gpx.json"
                    if gpx_path.exists():
                        try:
                            gd = json.loads(gpx_path.read_text(encoding='utf-8'))
                            gpx_pts = gd.get('gpx_points')
                        except Exception:
                            pass
                _giri = max(1, t.get('giri', 1))
                _km   = t.get('distanza_km')
                _elev = t.get('dislivello_m')
                
                # Se Tipo pista, usa i dati del singolo giro dal JSON se presenti
                if tappa_completa.get('disciplina') == 'Tipo pista':
                    _base_km   = tappa_completa.get('_base_km') or (_km / _giri if _km else None)
                    _base_elev = tappa_completa.get('_base_elev') or (_elev / _giri if _elev else None)
                else:
                    _base_km   = round(_km / _giri, 4) if _km else None
                    _base_elev = round(_elev / _giri) if _elev else None
                
                cat_raw = t.get('categoria')
                if cat_raw is None:
                    cat_raw = tappa_completa.get('categoria')
                if isinstance(cat_raw, list):
                    categoria_prova = cat_raw[0] if cat_raw else None
                else:
                    categoria_prova = cat_raw or None

                self.stages.append({
                    '_slug_originale': None if duplicate_mode else stage_slug,
                    'numero':       t.get('numero', len(self.stages) + 1),
                    'nome':         t.get('nome', ''),
                    'slug_tappa':   stage_slug,
                    'data':         t.get('data', ''),
                    'disciplina':   t.get('disciplina', 'Strada'),
                    'giri':         _giri,
                    'distanza_km':  _km,
                    'dislivello_m': _elev,
                    'luogo':        tappa_completa.get('luogo') or t.get('luogo'),
                    'velocita_media_kmh': tappa_completa.get('velocita_media_kmh') or t.get('velocita_media_kmh'),
                    'gpx_points':   gpx_pts,
                    'gpx_reference': gpx_reference,
                    '_base_km':     _base_km,
                    '_base_elev':   _base_elev,
                    'genere':       t.get('genere') or tappa_completa.get('genere'),
                    'categoria':    categoria_prova,
                })

        if self.is_campionato and self.stages:
            # Le prove di un campionato si mostrano sempre in ordine cronologico
            self.stages.sort(key=lambda s: s.get('data') or '9999-99-99')
            for _i, _s in enumerate(self.stages):
                _s['numero'] = _i + 1

        self.selected_stage = [None]  # indice tappa selezionata

    def _costruisci_finestra(self):
        # ── layout principale con Canvas scrollabile ────────────────────────
        main_frame = tk.Frame(self.win, bg=BG)

        main_frame.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(main_frame, bg=BG, highlightthickness=0)

        scrollbar = tk.Scrollbar(main_frame, orient="vertical", command=self.canvas.yview)

        self.canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side="right", fill="y")

        self.canvas.pack(side="left", fill="both", expand=True)

        self.scroll_frame = tk.Frame(self.canvas, bg=BG)

        self.sw_id = self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")

        self.scroll_frame.bind("<Configure>", self._on_frame_configure)

        self.canvas.bind("<Configure>", self._on_canvas_configure)

        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        self.win.bind("<Destroy>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _dimensiona(self):
        # Dimensione finestra
        self.win.update_idletasks()

        self.win.minsize(720, 800)

        self.win.geometry("750x900")

    def _on_frame_configure(self, e):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, e):
        self.canvas.itemconfig(self.sw_id, width=e.width)

    def _on_mousewheel(self, e):
        self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
