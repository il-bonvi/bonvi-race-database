#!/usr/bin/env python3
"""
gestisci_gare.py — Gestore GUI per le gare (list, view, edit, delete, add).

Uso:
    python generator/gestisci_gare.py

Funzionalità:
  - Elenco di tutte le gare nel database con filtri e sorting
  - Filtri: anno-mese, genere, categoria, disciplina
  - Ricerca per titolo/giro
  - Sort per data, km, nome
  - Visualizza dettagli race (metadati + GPX)
  - Modifica metadati race
  - Elimina race dal database
  - Aggiungi nuova race (riusa dialog genera_report.py)
  - Anteprima locale (npm run dev + apri browser)
"""

import json
import re
import logging
import os
import shutil
import subprocess
import threading
import webbrowser
from datetime import date
from tkinter import ttk, filedialog
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

from archivio import (
    ARCHIVIO_DIR, GARE_DIR, GPX_DIR, PUBLIC_GARE_DIR, PUBLIC_GPX_DIR,
    PerGiro, crea_cartelle, parse_numero, slug_occupato,
    get_all_race_series, load_all_races, resolve_gpx_slug, get_reference_info,
    save_race, delete_race, rinomina_gara, save_stage_race, delete_stage_race,
    elimina_tappa, git_push_changes, punto_arrivo, modifiche_git, solo_gare,
)
from controlla_dati import controlla, riassunto
from race_utils import (
    CATEGORIE,
    GENERI,
    DISCIPLINE,
    LIVELLI_CAMPIONATO,
    LIVELLO_NAZIONALE,
    PAESI_BANDIERA,
    prova_nome,
    nat_valori_auto,
    nat_applica_auto,
    slugify,
    categoria_code,
    get_slug_suffix,
    parse_gpx,
    reverse_geocode,
    bump_date_year,
    validate_date_string,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

crea_cartelle()

BG = "#ede9e2"
ACCENT = "#fc5200"
FG = "#1a1a1a"


# ── MAIN GUI ──────────────────────────────────────────────────────────────────

def in_background(widget, lavoro, fatto):
    """Esegue `lavoro` in un thread e passa il risultato a `fatto` nel thread
    della finestra, che intanto resta utilizzabile."""
    esito = []

    def esegui():
        try:
            esito.append(lavoro())
        except Exception as exc:
            logger.error("Operazione non riuscita: %s", exc)
            esito.append(None)

    def aspetta():
        if not widget.winfo_exists():
            return
        if esito:
            fatto(esito[0])
        else:
            widget.after(100, aspetta)

    threading.Thread(target=esegui, daemon=True).start()
    widget.after(100, aspetta)


def stato_campi(widget, salta=()) -> tuple:
    """Valori di tutti i campi sotto `widget`: serve a capire se un modulo è cambiato."""
    valori = []
    for w in widget.winfo_children():
        if w in salta or isinstance(w, tk.Toplevel):
            continue
        if isinstance(w, (tk.Entry, tk.Spinbox, ttk.Entry)):
            valori.append(w.get())
        elif isinstance(w, tk.Text):
            valori.append(w.get("1.0", "end-1c"))
        elif isinstance(w, (tk.Checkbutton, ttk.Checkbutton, tk.Radiobutton, ttk.Radiobutton)):
            valori.append(str(w.getvar(str(w.cget("variable")))))
        elif isinstance(w, (tk.Menubutton, ttk.Menubutton)) and str(w.cget("textvariable")):
            valori.append(str(w.getvar(str(w.cget("textvariable")))))
        valori.extend(stato_campi(w, salta))
    return tuple(valori)


def chiudi_modulo(win) -> bool:
    """Chiude un modulo; se ha modifiche non salvate chiede prima conferma."""
    modificato = getattr(win, 'modificato', None)
    if modificato and modificato() and not messagebox.askyesno(
            "Chiudere senza salvare?", "Le modifiche non salvate andranno perse.",
            default='no', icon='warning', parent=win):
        return False
    win.destroy()
    return True


class RaceManagerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("📋 Gestore Gare")
        self.root.state('zoomed')
        self.root.configure(bg=BG)
        
        self.root.option_add("*Background", BG)
        self.root.option_add("*Foreground", FG)
        self.root.option_add("*Font", ("Helvetica", 10))
        
        self.all_races = []  # Cache di tutte le gare
        self.filtered_races = []  # Gare filtrate
        self.expanded_stages = set()  # Slug delle corse a tappe expand nel listbox
        self.listbox_index_map = {}  # Mapping da indice listbox a slug gara/tappa
        self._preview_proc = None  # processo npm run dev (anteprima locale)
        self._preview_url = "http://localhost:4321"
        
        # State filtri
        self.filter_state = {
            'anno_mese': 'all',
            'genere': 'all',
            'categoria': 'all',
            'disciplina': 'all',
            'search': '',
            'sort': 'data-desc'
        }
        
        # Header
        header = tk.Frame(self.root, bg=ACCENT, height=60)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        
        title = tk.Label(header, text="📋 Gestore Gare", font=("Helvetica", 18, "bold"), 
                        bg=ACCENT, fg="white")
        title.pack(pady=12)
        
        # Filters Panel
        filters_frame = tk.Frame(self.root, bg=BG)
        filters_frame.pack(side="top", fill="x", padx=12, pady=12)
        
        # Row 1: Anno-Mese + Search
        row1 = tk.Frame(filters_frame, bg=BG)
        row1.pack(fill="x", pady=(0, 8))
        
        tk.Label(row1, text="Anno-Mese:", font=("Helvetica", 9, "bold"), bg=BG).pack(side="left", padx=(0, 6))
        self.anno_mese_var = tk.StringVar(value="all")
        self.anno_mese_combo = ttk.Combobox(row1, textvariable=self.anno_mese_var, width=15, state="readonly")
        self.anno_mese_combo.pack(side="left", padx=(0, 20))
        self.anno_mese_combo.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())
        
        tk.Label(row1, text="Ricerca giro:", font=("Helvetica", 9, "bold"), bg=BG).pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(row1, textvariable=self.search_var, width=30)
        self.search_entry.pack(side="left", padx=(0, 20))
        self.search_var.trace("w", lambda *args: self.apply_filters())
        
        tk.Label(row1, text="Ordina:", font=("Helvetica", 9, "bold"), bg=BG).pack(side="left", padx=(0, 6))
        self.sort_var = tk.StringVar(value="data-desc")
        sort_combo = ttk.Combobox(row1, textvariable=self.sort_var, width=15, 
                                  values=["data-asc", "data-desc", "km-asc", "km-desc", "nome"],
                                  state="readonly")
        sort_combo.pack(side="left")
        sort_combo.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())
        
        # Row 2: Genere, Categoria, Disciplina
        row2 = tk.Frame(filters_frame, bg=BG)
        row2.pack(fill="x", pady=(0, 8))
        
        tk.Label(row2, text="Genere:", font=("Helvetica", 9, "bold"), bg=BG).pack(side="left", padx=(0, 6))
        self.genere_var = tk.StringVar(value="all")
        genere_combo = ttk.Combobox(row2, textvariable=self.genere_var, 
                                    values=["all"] + GENERI, width=15, state="readonly")
        genere_combo.pack(side="left", padx=(0, 20))
        genere_combo.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())
        
        tk.Label(row2, text="Categoria:", font=("Helvetica", 9, "bold"), bg=BG).pack(side="left", padx=(0, 6))
        self.categoria_var = tk.StringVar(value="all")
        categoria_combo = ttk.Combobox(row2, textvariable=self.categoria_var,
                                       values=["all"] + CATEGORIE, width=15, state="readonly")
        categoria_combo.pack(side="left", padx=(0, 20))
        categoria_combo.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())
        
        tk.Label(row2, text="Disciplina:", font=("Helvetica", 9, "bold"), bg=BG).pack(side="left", padx=(0, 6))
        self.disciplina_var = tk.StringVar(value="all")
        disciplina_combo = ttk.Combobox(row2, textvariable=self.disciplina_var,
                                        values=["all"] + DISCIPLINE, width=15, state="readonly")
        disciplina_combo.pack(side="left", padx=(0, 20))
        disciplina_combo.bind("<<ComboboxSelected>>", lambda e: self.apply_filters())
        
        tk.Button(row2, text="Azzera filtri", font=("Helvetica", 9), bg="#d1d5db", 
                 fg=FG, padx=12, pady=4, relief="flat", bd=0, command=self.reset_filters).pack(side="left")
        
        # Content
        content = tk.Frame(self.root, bg=BG)
        content.pack(side="top", fill="both", expand=True, padx=12, pady=12)
        
        # Left: List with details
        left = tk.Frame(content, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        
        tk.Label(left, text="Gare nel database:", font=("Helvetica", 11, "bold"), bg=BG).pack(anchor="w", pady=(0, 6))
        
        list_frame = tk.Frame(left, bg="white", relief="solid", bd=1)
        list_frame.pack(fill="both", expand=True)
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        
        self.race_listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set, bg="white", 
                                       selectmode="single", font=("Courier", 9), bd=0)
        self.race_listbox.pack(side="left", fill="both", expand=True)
        self.race_listbox.bind("<<ListboxSelect>>", self.on_race_select)
        self.race_listbox.bind("<Double-Button-1>", self.on_race_double_click)
        scrollbar.config(command=self.race_listbox.yview)
        
        # Right: Details
        right = tk.Frame(content, bg=BG)
        right.pack(side="right", fill="both", expand=True, padx=(6, 0))
        
        tk.Label(right, text="Dettagli gara:", font=("Helvetica", 11, "bold"), bg=BG).pack(anchor="w", pady=(0, 6))
        
        self.info_frame = tk.Frame(right, bg="white", relief="solid", bd=1)
        self.info_frame.pack(fill="both", expand=True, padx=0, pady=0)
        
        self.info_text = tk.Text(self.info_frame, bg="white", fg=FG, font=("Courier", 9), 
                                height=20, wrap="word", relief="flat", bd=0, padx=8, pady=8)
        self.info_text.pack(fill="both", expand=True)
        self.info_text.config(state="disabled")
        
        # Buttons
        button_frame = tk.Frame(self.root, bg=BG)
        button_frame.pack(side="bottom", fill="x", padx=12, pady=12)
        
        tk.Button(button_frame, text="➕ Aggiungi corsa", font=("Helvetica", 10),
              bg=ACCENT, fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.add_race).pack(side="left", padx=(0, 6))

        tk.Button(button_frame, text="➕ Aggiungi corsa a tappe", font=("Helvetica", 10),
              bg="#059669", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.add_stage_race).pack(side="left", padx=(0, 6))

        tk.Button(button_frame, text="🏆 Aggiungi Campionato", font=("Helvetica", 10),
              bg="#7c3aed", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.add_campionato).pack(side="left", padx=(0, 6))

        tk.Button(button_frame, text="✏️ Modifica", font=("Helvetica", 10),
              bg="#9ca3af", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.edit_race).pack(side="left", padx=6)

        tk.Button(button_frame, text="🧬 Nuova edizione", font=("Helvetica", 10),
              bg="#0ea5e9", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.duplicate_race).pack(side="left", padx=6)

        tk.Button(button_frame, text="🗑️ Elimina", font=("Helvetica", 10),
              bg="#dc2626", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.delete_race).pack(side="left", padx=6)

        tk.Button(button_frame, text="🖥️ Anteprima", font=("Helvetica", 10),
              bg="#0d9488", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.open_preview).pack(side="left", padx=6)

        self.push_button = tk.Button(button_frame, text="📤 Push", font=("Helvetica", 10),
              bg="#8b5cf6", fg="white", padx=12, pady=8, relief="flat", bd=0,
              cursor="hand2", command=self.push_changes)
        self.push_button.pack(side="left", padx=6)
        
        self.refresh_list()
    
    def refresh_list(self):
        """Ricarica lista gare e popola filtri anno-mese"""
        self.all_races = load_all_races()
        
        # Popola combo anno-mese
        anni_mesi = set()
        for slug, data in self.all_races:
            data_str = data.get("data", "")
            if len(data_str) >= 7:
                anni_mesi.add(data_str[:7])
        
        anni_mesi_sorted = sorted(anni_mesi, reverse=True)
        self.anno_mese_combo['values'] = ["all"] + anni_mesi_sorted
        
        self.apply_filters()
    
    def apply_filters(self):
        """Applica filtri e sort"""
        self.filter_state['anno_mese'] = self.anno_mese_var.get()
        self.filter_state['genere'] = self.genere_var.get()
        self.filter_state['categoria'] = self.categoria_var.get()
        self.filter_state['disciplina'] = self.disciplina_var.get()
        self.filter_state['search'] = self.search_var.get().lower()
        self.filter_state['sort'] = self.sort_var.get()
        
        # Filtra
        filtered = []
        for slug, data in self.all_races:
            match = True
            # Anno-mese
            if self.filter_state['anno_mese'] != 'all':
                data_str = data.get("data", "")
                if not data_str.startswith(self.filter_state['anno_mese']):
                    match = False
            # Genere
            if match and self.filter_state['genere'] != 'all':
                if data.get('genere') != self.filter_state['genere']:
                    match = False
            # Categoria
            if match and self.filter_state['categoria'] != 'all':
                gara_cats = data.get('categoria', [])
                if isinstance(gara_cats, str):
                    gara_cats = [gara_cats]
                if self.filter_state['categoria'] not in gara_cats:
                    match = False
            # Disciplina
            if match and self.filter_state['disciplina'] != 'all':
                if data.get('disciplina') != self.filter_state['disciplina']:
                    match = False
            # Search
            if match and self.filter_state['search']:
                titolo = data.get('titolo', '').lower()
                luogo = data.get('luogo', '').lower()
                if self.filter_state['search'] not in titolo and self.filter_state['search'] not in luogo:
                    match = False
            
            if match:
                filtered.append((slug, data))
        
        # Sort
        sort_type = self.filter_state['sort']
        if sort_type == 'data-asc':
            filtered.sort(key=lambda x: x[1].get('data', ''))
        elif sort_type == 'data-desc':
            filtered.sort(key=lambda x: x[1].get('data', ''), reverse=True)
        elif sort_type == 'km-asc':
            filtered.sort(key=lambda x: float(x[1].get('distanza_km', 0) or 0))
        elif sort_type == 'km-desc':
            filtered.sort(key=lambda x: float(x[1].get('distanza_km', 0) or 0), reverse=True)
        elif sort_type == 'nome':
            filtered.sort(key=lambda x: x[1].get('titolo', '').lower())
        
        self.filtered_races = filtered
        self.update_listbox()
    
    def update_listbox(self):
        """Aggiorna listbox con gare filtrate"""
        self.race_listbox.delete(0, tk.END)
        self.listbox_index_map = {}  # Reset mapping
        current_index = 0
        
        for slug, data in self.filtered_races:
            tipo = data.get('tipo', '')
            
            # Non mostra le tappe singole se non expanded
            if tipo == 'tappa':
                continue
            
            titolo = data.get('titolo', f'[{slug}]')
            data_gara = data.get('data', '—')
            km = data.get('distanza_km', '—')
            dislivello = data.get('dislivello_m', '—')
            
            if tipo == 'corsa_a_tappe' or tipo == 'campionato':
                n_tappe = data.get('n_tappe', '?')
                is_expanded = slug in self.expanded_stages
                expand_sym = '▼' if is_expanded else '▶'
                label_t = 'P' if tipo == 'campionato' else 'T'
                liv = data.get('livello', '')
                liv_tag = f' {liv[:3].upper()}' if liv else ''
                prefix = f'{expand_sym} [⛰ {n_tappe}{label_t}{liv_tag}]'
            else:
                prefix = '[  ]'
            
            # Formattazione con colonne allineate usando monospace
            line = f"{prefix:10s} {titolo:30s} | {str(data_gara):10s} | {str(km):>7s}km | {str(dislivello):>6s}m"
            self.race_listbox.insert(tk.END, line)
            self.listbox_index_map[current_index] = slug  # Mappa indice -> slug gara
            current_index += 1
            
            # Se la corsa a tappe/campionato è expanded, mostra le tappe/prove indentate
            if (tipo == 'corsa_a_tappe' or tipo == 'campionato') and slug in self.expanded_stages:
                for tappa in data.get('tappe', []):
                    t_numero = tappa.get('numero', '?')
                    t_nome = tappa.get('nome', '—')
                    t_data = tappa.get('data', '—')
                    t_km = tappa.get('distanza_km', '—')
                    t_elev = tappa.get('dislivello_m', '—')
                    t_slug = tappa.get('slug', '')  # Slug della tappa
                    t_line = f"  └─ S{t_numero} {t_nome:26s} | {str(t_data):10s} | {str(t_km):>7s}km | {str(t_elev):>6s}m"
                    self.race_listbox.insert(tk.END, t_line)
                    self.listbox_index_map[current_index] = t_slug  # Mappa indice -> slug tappa
                    current_index += 1
    
    def reset_filters(self):
        """Azzera tutti i filtri"""
        self.anno_mese_var.set("all")
        self.genere_var.set("all")
        self.categoria_var.set("all")
        self.disciplina_var.set("all")
        self.search_var.set("")
        self.sort_var.set("data-desc")
        self.apply_filters()
    
    def on_race_select(self, event):
        """Mostra dettagli della gara selezionata"""
        idx = self.race_listbox.curselection()
        if not idx:
            return
        
        # Usa il mapping per trovare lo slug dalla posizione nel listbox
        slug = self.listbox_index_map.get(idx[0])
        if not slug:
            return
        
        # Carica i dati: dalla cache se è gara, dal JSON se è tappa
        data = None
        is_stage = False
        
        # Prova prima a trovare nella cache filtered_races
        for s, d in self.filtered_races:
            if s == slug:
                data = d
                break
        
        # Se non trovato nella cache, potrebbe essere una tappa -> carica dal JSON
        if not data:
            tappa_json_path = GARE_DIR / f"{slug}.json"
            if tappa_json_path.exists():
                try:
                    data = json.loads(tappa_json_path.read_text(encoding='utf-8'))
                    is_stage = True
                except Exception as exc:
                    logger.warning("on_race_select: impossibile leggere '%s': %s", tappa_json_path, exc)
                    return
            else:
                return
        
        if not data:
            return
        
        tipo = data.get('tipo', '')
        
        # Mostra i dettagli della gara selezionata nel pannello info
        if tipo == 'corsa_a_tappe' or tipo == 'campionato':
            tappe_info = ""
            for t in data.get('tappe', []):
                gpx_exists = (GPX_DIR / f"{t.get('slug', '')}-gpx.json").exists()
                gpx_mark = "\u2713" if gpx_exists else "\u2717"
                tappe_info += f"\n  S{t.get('numero','?')}: {t.get('nome','—')} ({t.get('distanza_km','—')}km +{t.get('dislivello_m','—')}m) GPX:{gpx_mark}"

            info = f"""TITOLO:       {data.get('titolo', '—')}
SLUG:         {slug}
TIPO:         ⛰ Corsa a tappe ({data.get('n_tappe','?')} tappe)
DATA INIZIO:  {data.get('data_inizio') or data.get('data', '—')}
DATA FINE:    {data.get('data_fine', '—')}
GENERE:       {data.get('genere', '—')}
CATEGORIE:    {', '.join(data.get('categoria', [])) if isinstance(data.get('categoria'), list) else data.get('categoria', '—')}
DIST TOTALE:  {data.get('distanza_km', '—')} km
D+ TOTALE:    {data.get('dislivello_m', '—')} m
LUOGO:        {data.get('luogo', '—')}
TAPPE:{tappe_info}"""
        elif tipo == 'tappa':
            gpx_file = GPX_DIR / f"{slug}-gpx.json"
            gpx_info = "sì" if gpx_file.exists() else "no"
            velocita = data.get('velocita_media_kmh')
            velocita_str = f"{velocita} km/h" if velocita else "—"
            
            info = f"""TITOLO:       {data.get('titolo', '—')}
SLUG:         {slug}
TIPO:         Tappa (S{data.get('numero_tappa','?')})
CORSA:        {data.get('corsa_a_tappe_titolo', '—')} ({data.get('corsa_a_tappe_slug', '—')})
NOME TAPPA:   {data.get('nome_tappa', '—')}
DATA:         {data.get('data', '—')}
DISCIPLINA:   {data.get('disciplina', '—')}
DISTANZA:     {data.get('distanza_km', '—')} km
DISLIVELLO:   {data.get('dislivello_m', '—')} m
VEL MEDIA:    {velocita_str}
LUOGO:        {data.get('luogo', '—')}
GENERE:       {data.get('genere', '—')}
CATEGORIE:    {', '.join(data.get('categoria', [])) if isinstance(data.get('categoria'), list) else data.get('categoria', '—')}
NOTE:         {(data.get('note', '') or '')[:100]}
GPX FILE:     {gpx_info}"""
        else:
            # Determina quale file GPX verrà usato per questa gara
            gpx_ref  = data.get('gpx_reference', '')
            gpx_slug = gpx_ref if gpx_ref else slug
            gpx_file = GPX_DIR / f"{gpx_slug}-gpx.json"
            if gpx_file.exists():
                if gpx_ref and gpx_ref != slug:
                    gpx_info = f"{gpx_slug}-gpx.json  [da gpx_reference]"
                else:
                    gpx_info = f"{gpx_slug}-gpx.json"
            else:
                gpx_info = "nessuno"

            info = f"""TITOLO:       {data.get('titolo', '—')}
SLUG:         {slug}
DATA:         {data.get('data', '—')}
GENERE:       {data.get('genere', '—')}
CATEGORIE:    {', '.join(data.get('categoria', [])) if isinstance(data.get('categoria'), list) else data.get('categoria', '—')}
{'WORLD TOUR:   ⭐ SÌ' if data.get('wt') else ''}
{('NAT CHAMP:    🏆 ' + str(data.get('paese', '')).upper()) if data.get('livello') == LIVELLO_NAZIONALE else ''}
DISCIPLINA:   {data.get('disciplina', '—')}
DISTANZA:     {data.get('distanza_km', '—')} km
DISLIVELLO:   {data.get('dislivello_m', '—')} m
LUOGO:        {data.get('luogo', '—')}
NOTE:         {(data.get('note', '') or '')[:100]}
GPX FILE:     {gpx_info}"""
        
        self.info_text.config(state="normal")
        self.info_text.delete(1.0, tk.END)
        self.info_text.insert(1.0, info)
        self.info_text.config(state="disabled")
    
    def on_race_double_click(self, event):
        """Doppio click: espandi/collassa corsa a tappe"""
        idx = self.race_listbox.curselection()
        if not idx:
            return
        
        # Usa il mapping per trovare lo slug
        slug = self.listbox_index_map.get(idx[0])
        if not slug:
            return
        
        # Verifica che sia una corsa a tappe o un campionato (non una tappa singola)
        data = None
        for s, d in self.filtered_races:
            if s == slug and d.get('tipo') in ('corsa_a_tappe', 'campionato'):
                data = d
                break
        
        if not data:
            return
        
        # Togglare expand/collapse
        if slug in self.expanded_stages:
            self.expanded_stages.discard(slug)
        else:
            self.expanded_stages.add(slug)
        
        self.update_listbox()
        
        # Re-seleziona lo stesso index (che è rimasto lo stesso nel listbox)
        self.race_listbox.selection_clear(0, tk.END)
        self.race_listbox.selection_set(idx[0])
    
    def add_race(self):
        """Dialogo per scegliere come aggiungere una nuova gara"""
        add_mode_win = tk.Toplevel(self.root)
        add_mode_win.title("Aggiungi nuova gara")
        add_mode_win.geometry("500x280")
        add_mode_win.configure(bg=BG)
        add_mode_win.resizable(False, False)
        
        # Header
        tk.Frame(add_mode_win, bg=ACCENT, height=4).pack(fill="x")
        tk.Label(add_mode_win, text="Come vuoi aggiungere la gara?", font=("Helvetica", 13, "bold"),
                bg=BG, fg=FG, pady=12).pack()
        
        # Description
        tk.Label(add_mode_win, text="Scegli come iniziare:", font=("Helvetica", 10),
                bg=BG, fg="#7a746b", pady=0).pack()
        
        button_frame = tk.Frame(add_mode_win, bg=BG, padx=20, pady=20)
        button_frame.pack(fill="both", expand=True)
        
        def on_load_gpx():
            add_mode_win.destroy()
            gpx_path = filedialog.askopenfilename(
                title='Seleziona file GPX',
                filetypes=[('GPX files', '*.gpx'), ('All files', '*.*')]
            )
            if gpx_path:
                self.new_race_with_gpx(Path(gpx_path))
        
        def on_use_existing():
            add_mode_win.destroy()
            self.new_race_with_existing_gpx()
        
        def on_empty():
            add_mode_win.destroy()
            self.new_race_empty()
        
        # Bottone 1: Carica GPX
        tk.Button(button_frame, text="📁 Carica file GPX", font=("Helvetica", 11, "bold"),
                 bg=ACCENT, fg="white", relief="flat", bd=0, padx=16, pady=12,
                 cursor="hand2", command=on_load_gpx, wraplength=400,
                 justify="left").pack(fill="x", pady=8)
        tk.Label(button_frame, text="Seleziona un file GPX dal computer.\nVerranno estratti automaticamente distanza, dislivello e tracciato.",
                font=("Helvetica", 9), bg=BG, fg="#7a746b", justify="left").pack(fill="x", padx=(0,0))
        
        tk.Frame(button_frame, bg="#d1d5db", height=1).pack(fill="x", pady=12)
        
        # Bottone 2: Usa GPX esistente
        tk.Button(button_frame, text="🔗 Usa GPX di gara precedente", font=("Helvetica", 11, "bold"),
                 bg="#4a7fa5", fg="white", relief="flat", bd=0, padx=16, pady=12,
                 cursor="hand2", command=on_use_existing, wraplength=400,
                 justify="left").pack(fill="x", pady=8)
        tk.Label(button_frame, text="Carica il percorso da una gara che hai già nel database.\nPerfetto se il percorso è identico solo anno diverso.",
                font=("Helvetica", 9), bg=BG, fg="#7a746b", justify="left").pack(fill="x", padx=(0,0))
        
        tk.Frame(button_frame, bg="#d1d5db", height=1).pack(fill="x", pady=12)
        
        # Bottone 3: Niente GPX
        tk.Button(button_frame, text="+  Solo dettagli (niente GPX)", font=("Helvetica", 11, "bold"),
                 bg="#8b8b8b", fg="white", relief="flat", bd=0, padx=16, pady=12,
                 cursor="hand2", command=on_empty, wraplength=400,
                 justify="left").pack(fill="x", pady=8)
        tk.Label(button_frame, text="Compila manualmente i dettagli della gara (titolo, data, categoria, ecc).\nPotrai sempre aggiungere il GPX in seguito.",
                font=("Helvetica", 9), bg=BG, fg="#7a746b", justify="left").pack(fill="x", padx=(0,0))
    
    def new_race_with_gpx(self, gpx_path: Path):
        """Aggiunge gara da file GPX"""
        print(f"[*] Lettura GPX: {gpx_path.name}...")
        gpx_data = parse_gpx(gpx_path)
        
        # Prepara dati iniziali
        new_data = {
            'titolo': gpx_path.stem,
            'race_series': gpx_path.stem,
            'data': date.today().isoformat(),
            'genere': 'Femminile',
            'categoria': ['Junior'],
            'disciplina': 'Strada',
            'giri': 1,
            'velocita_media_kmh': 40,
        }
        
        if gpx_data.get('distanza_km'):
            new_data['distanza_km'] = gpx_data['distanza_km']
        if gpx_data.get('dislivello_m'):
            new_data['dislivello_m'] = gpx_data['dislivello_m']
        if gpx_data.get('gpx_points'):
            new_data['gpx_points'] = gpx_data['gpx_points']
        
        self.open_add_race_form(new_data, is_new=True)
    
    def new_race_with_existing_gpx(self):
        """Aggiunge gara referenziando un file GPX esistente (da gare-sorgenti/gpx/)"""
        # Scansiona i file GPX disponibili
        existing_races = []
        for gpx_file in sorted(GPX_DIR.glob("*-gpx.json"), reverse=True):
            gpx_slug = gpx_file.stem[:-4]   # rimuove '-gpx'
            # Prova a trovare il titolo dal file dettagli corrispondente
            details_file = GARE_DIR / f"{gpx_slug}.json"
            titolo = gpx_slug
            data_gara = ""
            if details_file.exists():
                try:
                    d = json.loads(details_file.read_text(encoding='utf-8'))
                    titolo = d.get('titolo', gpx_slug)
                    data_gara = d.get('data', '')
                except Exception as exc:
                    logger.warning("new_race_with_existing_gpx: impossibile leggere '%s': %s", details_file, exc)
            existing_races.append((gpx_slug, titolo, data_gara))

        if not existing_races:
            messagebox.showwarning("Attenzione", "Non ci sono file GPX nel database (cartella gare-sorgenti/gpx/ vuota)")
            return
        
        select_win = tk.Toplevel(self.root)
        select_win.title("Seleziona gara di riferimento")
        select_win.geometry("500x400")
        select_win.configure(bg=BG)
        
        tk.Label(select_win, text="Seleziona la gara da cui copiare il GPX:", 
                font=("Helvetica", 11, "bold"), bg=BG, fg=FG, pady=12).pack()
        
        # Campo di ricerca
        search_frame = tk.Frame(select_win, bg=BG)
        search_frame.pack(fill="x", padx=12, pady=(0, 8))
        
        tk.Label(search_frame, text="🔍 Ricerca:", font=("Helvetica", 9, "bold"),
                bg=BG, fg="#7a746b").pack(side="left", padx=(0, 6))
        
        search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=search_var, font=("Helvetica", 10),
                               bg="white", fg=FG, relief="solid", bd=1)
        search_entry.pack(side="left", fill="x", expand=True)
        search_entry.focus()
        
        list_frame = tk.Frame(select_win, bg="white", relief="solid", bd=1)
        list_frame.pack(fill="both", expand=True, padx=12, pady=12)
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        
        race_listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set, bg="white",
                                 selectmode="single", font=("Courier", 9), bd=0)
        race_listbox.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=race_listbox.yview)
        
        # Lista di indici per track quali righe sono visibili after filtering
        displayed_indices = []
        
        def update_listbox(*args):
            """Aggiorna listbox filtrando per il testo di ricerca"""
            nonlocal displayed_indices
            race_listbox.delete(0, tk.END)
            displayed_indices = []
            
            search_text = search_var.get().lower()
            
            for idx, (slug, titolo, data_gara) in enumerate(existing_races):
                if search_text == "" or search_text in titolo.lower() or search_text in slug.lower():
                    race_listbox.insert(tk.END, f"{titolo:30s} | {data_gara}")
                    displayed_indices.append(idx)
        
        # Popola inizialmente e collega il filtro
        update_listbox()
        search_var.trace_add("write", update_listbox)
        
        def on_select():
            sel = race_listbox.curselection()
            if not sel:
                messagebox.showwarning("Attenzione", "Seleziona una gara prima")
                return

            # Recupera il vero indice dalla lista originale
            displayed_idx = sel[0]
            actual_idx = displayed_indices[displayed_idx]
            gpx_slug, titolo_ref, data_gara = existing_races[actual_idx]

            # Il riferimento punta sempre alla sorgente reale del tracciato
            gpx_slug = resolve_gpx_slug(gpx_slug) or gpx_slug

            # Eredita dalla gara scelta giri, km e dislivello. Prima si metteva
            # giri=1 con i km TOTALI della gara di riferimento: un GPX di 1 giro
            # richiamato da una gara a 9 giri appariva come "1 giro = gara completa"
            # (e alzando i giri i km venivano moltiplicati due volte).
            ref = get_reference_info(gpx_slug)

            # Crea nuova gara con riferimento GPX
            new_data = {
                'titolo':       titolo_ref,
                'data':         date.today().isoformat(),
                'genere':       'Femminile',
                'categoria':    ['Junior'],
                'disciplina':   'Strada',
                'giri':         ref['giri'],
                'gpx_reference': gpx_slug,
                'distanza_km':  ref['distanza_km'],
                'dislivello_m': ref['dislivello_m'],
            }
            if ref.get('disciplina') == 'Tipo pista':
                # Tipo pista: km/dislivello non si conteggiano, restano le metriche del singolo giro
                new_data['disciplina']   = 'Tipo pista'
                new_data['distanza_km']  = None
                new_data['dislivello_m'] = None
                new_data['_base_km']     = ref['_base_km']
                new_data['_base_elev']   = ref['_base_elev']
            if ref.get('luogo'):
                new_data['luogo'] = ref['luogo']

            select_win.destroy()
            self.open_add_race_form(new_data, is_new=True)
        
        button_frame = tk.Frame(select_win, bg=BG)
        button_frame.pack(fill="x", padx=12, pady=12)
        
        tk.Button(button_frame, text="Seleziona", bg=ACCENT, fg="white", padx=16, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=on_select).pack(side="left", padx=(0, 6))
        tk.Button(button_frame, text="Annulla", bg="#d1d5db", fg=FG, padx=16, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=select_win.destroy).pack(side="left")
    
    def new_race_empty(self):
        """Aggiunge gara senza GPX, solo metadati"""
        new_data = {
            'titolo': '',
            'data': date.today().isoformat(),
            'genere': 'Femminile',
            'categoria': ['Junior'],
            'disciplina': 'Strada',
            'giri': 1,
        }
        
        self.open_add_race_form(new_data, is_new=True)
    
    def open_race_series_selector(self, callback, parent_win=None):
        """Apre una finestra modale per selezionare una serie già inserita
        
        Args:
            callback: funzione da chiamare con la serie selezionata
            parent_win: finestra padre per posizionamento modale
        """
        select_win = tk.Toplevel(parent_win or self.root)
        select_win.title("Seleziona Serie")
        select_win.geometry("500x400")
        select_win.configure(bg=BG)
        select_win.resizable(True, True)
        
        # Header
        tk.Label(select_win, text="Seleziona una serie esistente", font=("Helvetica", 11, "bold"),
                bg=BG, fg=FG, pady=8).pack(fill="x", padx=12)
        
        # Frame ricerca
        search_frame = tk.Frame(select_win, bg=BG)
        search_frame.pack(fill="x", padx=12, pady=(6, 12))
        
        tk.Label(search_frame, text="🔍 Ricerca:", font=("Helvetica", 9, "bold"),
                bg=BG, fg="#7a746b").pack(side="left", padx=(0, 6))
        
        search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=search_var, font=("Helvetica", 10),
                               bg="white", fg=FG, relief="solid", bd=1)
        search_entry.pack(side="left", fill="x", expand=True)
        search_entry.focus()
        
        # Frame listbox
        list_frame = tk.Frame(select_win, bg="white", relief="solid", bd=1)
        list_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        
        series_listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set, bg="white",
                                   selectmode="single", font=("Courier", 10), bd=0)
        series_listbox.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=series_listbox.yview)
        
        # Track indici visibili per filtro
        displayed_indices = []
        
        def update_listbox(*args):
            """Aggiorna listbox filtrando per il testo di ricerca"""
            nonlocal displayed_indices
            series_listbox.delete(0, tk.END)
            displayed_indices = []
            
            search_text = search_var.get().lower()
            all_series = get_all_race_series()
            
            for idx, series in enumerate(all_series):
                if search_text == "" or search_text in series.lower():
                    series_listbox.insert(tk.END, series)
                    displayed_indices.append(idx)
        
        # Popola inizialmente
        update_listbox()
        search_var.trace_add("write", update_listbox)
        
        def on_double_click(event):
            """Doppio click per selezionare"""
            sel = series_listbox.curselection()
            if sel:
                on_select()
        
        series_listbox.bind("<Double-Button-1>", on_double_click)
        
        def on_select():
            sel = series_listbox.curselection()
            if not sel:
                messagebox.showwarning("Attenzione", "Seleziona una serie prima")
                return
            
            # Recupera la serie selezionata
            all_series = get_all_race_series()
            displayed_idx = sel[0]
            actual_idx = displayed_indices[displayed_idx]
            selected_series = all_series[actual_idx]
            
            # Chiama la callback con la serie selezionata
            callback(selected_series)
            select_win.destroy()
        
        # Frame bottoni
        button_frame = tk.Frame(select_win, bg=BG)
        button_frame.pack(fill="x", padx=12, pady=12)
        
        tk.Button(button_frame, text="Seleziona", bg=ACCENT, fg="white", padx=16, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=on_select).pack(side="left", padx=(0, 6))
        tk.Button(button_frame, text="Annulla", bg="#d1d5db", fg=FG, padx=16, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=select_win.destroy).pack(side="left")
    
    def open_add_race_form(self, initial_data: dict, is_new: bool = False, original_slug: str = ""):
        """Apre il form per compilare/modificare i dettagli della gara"""
        edit_win = tk.Toplevel(self.root)
        edit_win.title("Aggiungi gara" if is_new else f"Modifica: {initial_data.get('titolo', '')}")
        edit_win.geometry("500x930")
        edit_win.configure(bg=BG)
        
        # Crea copia per modifiche
        data = initial_data.copy()

        # NAT Champ: "nat_champ"/"paese_nat" sono campi SOLO del form. Nel JSON diventano
        # livello = "Nazionale" + paese = <codice ISO> (vedi save_changes).
        _nome_da_codice = {cod: nome for nome, cod in PAESI_BANDIERA.items()}
        data['nat_champ'] = data.get('livello') == LIVELLO_NAZIONALE
        data['paese_nat'] = _nome_da_codice.get(data.get('paese'), "—")
        
        # Calcolo valori raw (per singolo giro)
        giri_iniziali = max(1, int(data.get('giri') or 1))
        km_iniziale = float(data.get('distanza_km') or 0)          # 'or 0': il valore può essere None (Tipo pista)
        dislivello_iniziale = float(data.get('dislivello_m') or 0)
        km_raw = km_iniziale / giri_iniziali if giri_iniziali > 0 else 0
        dislivello_raw = dislivello_iniziale / giri_iniziali if giri_iniziali > 0 else 0
        if data.get('disciplina') == 'Tipo pista':
            if data.get('_base_km') is not None:
                km_raw = float(data.get('_base_km') or 0)
            if data.get('_base_elev') is not None:
                dislivello_raw = float(data.get('_base_elev') or 0)
        
        per_giro = PerGiro(giri_iniziali, km_raw, dislivello_raw,
                           testo_km=str(data.get('distanza_km', "") or ""),
                           testo_elev=str(data.get('dislivello_m', "") or ""))

        def scrivi_totali(giri):
            km_txt, elev_txt = per_giro.totali(giri)
            for campo, testo in (('distanza_km', km_txt), ('dislivello_m', elev_txt)):
                entries[campo].delete(0, tk.END)
                entries[campo].insert(0, testo)

        def riferimento_scelto():
            var = entries.get('gpx_reference')
            testo = var.get() if var else ''
            return '' if testo.startswith('[') else testo.split(' (')[0]

        def cerca_luogo():
            """Pulsante 🔍: legge il luogo dall'arrivo del percorso."""
            punto = punto_arrivo(data.get('gpx_points'), riferimento_scelto(),
                                 None if is_new else original_slug)
            if not punto:
                messagebox.showwarning("Attenzione", "Carica prima un GPX o scegline uno di riferimento.",
                                       parent=edit_win)
                return
            feedback_label.config(text="⏳ Ricerca in corso…", fg="#7a746b")

            def mostra(luogo):
                if luogo:
                    entries['luogo'].delete(0, tk.END)
                    entries['luogo'].insert(0, luogo)
                    feedback_label.config(text=f"✓ {luogo}", fg="#059669")
                else:
                    feedback_label.config(text="✗ Nessun luogo trovato", fg="#dc2626")
                edit_win.after(3000, lambda: feedback_label.config(text=""))

            in_background(edit_win, lambda: reverse_geocode(*punto), mostra)

        def on_riferimento(*args):
            """Scegliendo il GPX di un'altra gara se ne richiama anche il luogo."""
            slug_ref = riferimento_scelto()
            if not slug_ref:
                return
            luogo = get_reference_info(slug_ref).get('luogo')
            if luogo:
                entries['luogo'].delete(0, tk.END)
                entries['luogo'].insert(0, luogo)

        # Ottieni lista dei file GPX disponibili per il riferimento
        gpx_files_list = sorted(GPX_DIR.glob("*-gpx.json"))
        gpx_slugs = []
        for gpx_f in gpx_files_list:
            gs = gpx_f.stem[:-4]  # rimuove '-gpx'
            gpx_slugs.append(gs)
        opzioni_gare = ["[GPX Caricato]"] + [f"{gs} ({gs}-gpx.json)" for gs in gpx_slugs]
        opzioni_gare_vals = [""] + gpx_slugs
        
        fields = [
            ("slug", "Slug", "entry"),
            ("titolo", "Titolo", "entry"),
            ("race_series", "Serie", "entry"),
            ("data", "Data (AAAA-MM-GG)", "date_with_calendar"),
            ("luogo", "Luogo", "entry"),
            ("giri", "Giri del circuito", "spinner"),
            ("distanza_km", "Distanza (km)", "entry"),
            ("dislivello_m", "Dislivello (m)", "entry"),
            ("velocita_media_kmh", "Velocità media prevista (km/h)", "entry"),
            ("genere", "Genere", "combo", GENERI),
            ("categoria", "Categorie", "categoria_checkboxes", CATEGORIE),
            ("disciplina", "Disciplina", "combo", DISCIPLINE),
            ("wt", "World Tour (WT)", "checkbox"),
            ("nat_champ", "Campionato nazionale (NAT Champ)", "checkbox"),
            ("paese_nat", "Paese del campionato", "combo", ["—"] + sorted(PAESI_BANDIERA.keys())),
            ("gpx_reference", "GPX di riferimento (slug)", "combo_gare", opzioni_gare, opzioni_gare_vals),
        ]
        
        entries = {}
        
        for i, field_info in enumerate(fields):
            key = field_info[0]
            label = field_info[1]
            widget_type = field_info[2]
            
            tk.Label(edit_win, text=label, font=("Helvetica", 10, "bold"), bg=BG).grid(
                row=i, column=0, sticky="w", padx=12, pady=6)
            
            if widget_type == "spinner":
                var = tk.IntVar(value=data.get(key, 1))
                spinner = tk.Spinbox(edit_win, from_=1, to=50, textvariable=var,
                                   font=("Helvetica", 10), width=10)
                spinner.grid(row=i, column=1, sticky="w", padx=12, pady=6)
                entries[key] = var
                
                def on_giri_change(*args):
                    try:
                        giri = int(entries['giri'].get())
                    except (ValueError, tk.TclError):
                        return
                    if giri < 1:
                        return
                    if entries['disciplina'].get() == 'Tipo pista':
                        per_giro.giri = giri
                        return
                    per_giro.leggi(entries['distanza_km'].get(), entries['dislivello_m'].get())
                    scrivi_totali(giri)
                
                var.trace_add("write", on_giri_change)
                
            elif widget_type == "combo_gare":
                opzioni_labels = field_info[3]
                var = tk.StringVar(value=data.get(key, "") or "")
                combo = tk.OptionMenu(edit_win, var, *opzioni_labels)
                combo.config(width=40)
                combo.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                entries[key] = var
                
            elif widget_type == "combo":
                options = field_info[3]
                var = tk.StringVar(value=data.get(key, ""))
                combo = tk.OptionMenu(edit_win, var, *options)
                combo.config(width=40)
                combo.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                entries[key] = var
            
            elif widget_type == "categoria_checkboxes":
                options = field_info[3]
                current_cats = data.get(key, [])
                if isinstance(current_cats, str):
                    current_cats = [current_cats] if current_cats else []
                
                cat_frame = tk.Frame(edit_win, bg=BG)
                cat_frame.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                
                cat_vars = {}
                for cat in options:
                    var = tk.BooleanVar(value=cat in current_cats)
                    cb = tk.Checkbutton(cat_frame, text=cat, variable=var, bg=BG, font=("Helvetica", 9))
                    cb.pack(side="left", padx=(0, 12))
                    cat_vars[cat] = var
                
                entries[key] = cat_vars
            
            elif widget_type == "checkbox":
                var = tk.BooleanVar(value=bool(data.get(key, False)))
                cb = tk.Checkbutton(edit_win, text="", variable=var, bg=BG, font=("Helvetica", 10))
                cb.grid(row=i, column=1, sticky="w", padx=12, pady=6)
                entries[key] = var
            
            elif widget_type == "date_with_calendar":
                # Entry data + bottone calendario popup
                from datetime import date as date_cls
                import calendar as cal_mod
                
                f_row = tk.Frame(edit_win, bg=BG)
                f_row.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                f_row.grid_columnconfigure(0, weight=1)
                
                date_entry = tk.Entry(f_row, font=("Helvetica", 10), fg=FG, relief="solid", bd=1)
                date_entry.grid(row=0, column=0, sticky="ew")
                date_entry.insert(0, str(data.get(key, "") or ""))
                
                def open_cal(de=date_entry, parent=edit_win):
                    # Leggi data iniziale
                    try:
                        parts = de.get().split("-")
                        cur_year, cur_month = int(parts[0]), int(parts[1])
                    except Exception:
                        today = date_cls.today()
                        cur_year, cur_month = today.year, today.month
                    
                    top = tk.Toplevel(parent)
                    top.title("Seleziona data")
                    top.resizable(False, False)
                    top.attributes("-topmost", True)
                    top.configure(bg=BG)
                    top.grab_set()
                    
                    state = {"year": cur_year, "month": cur_month}
                    
                    # Header navigazione
                    nav = tk.Frame(top, bg=BG)
                    nav.pack(fill="x", padx=10, pady=(10,4))
                    
                    lbl_month = tk.Label(nav, text="", font=("Helvetica", 11, "bold"),
                                        bg=BG, fg=FG, width=16)
                    lbl_month.pack(side="left", expand=True)
                    
                    def prev_month():
                        if state["month"] == 1:
                            state["month"] = 12; state["year"] -= 1
                        else:
                            state["month"] -= 1
                        refresh()
                    
                    def next_month():
                        if state["month"] == 12:
                            state["month"] = 1; state["year"] += 1
                        else:
                            state["month"] += 1
                        refresh()
                    
                    tk.Button(nav, text="◀", font=("Helvetica", 10), bg=BG, fg=FG,
                             relief="flat", bd=0, cursor="hand2",
                             command=prev_month).pack(side="left")
                    tk.Button(nav, text="▶", font=("Helvetica", 10), bg=BG, fg=FG,
                             relief="flat", bd=0, cursor="hand2",
                             command=next_month).pack(side="right")
                    
                    # Griglia giorni
                    grid_frame = tk.Frame(top, bg=BG)
                    grid_frame.pack(padx=10, pady=(0,10))
                    
                    GIORNI = ["Lu", "Ma", "Me", "Gi", "Ve", "Sa", "Do"]
                    for col, g in enumerate(GIORNI):
                        tk.Label(grid_frame, text=g, font=("Helvetica", 9, "bold"),
                                bg=BG, fg="#7a746b", width=3).grid(row=0, column=col, pady=(0,4))
                    
                    day_buttons = []
                    
                    def refresh():
                        for btn in day_buttons:
                            btn.destroy()
                        day_buttons.clear()
                        
                        y, m = state["year"], state["month"]
                        lbl_month.config(text=f"{cal_mod.month_name[m]} {y}")
                        
                        first_wd = cal_mod.weekday(y, m, 1)
                        days_in_month = cal_mod.monthrange(y, m)[1]
                        today = date_cls.today()
                        
                        cell = 0
                        for blank in range(first_wd):
                            tk.Label(grid_frame, text="", bg=BG, width=3).grid(
                                row=1 + cell // 7, column=cell % 7)
                            cell += 1
                        
                        for day in range(1, days_in_month + 1):
                            d = day
                            is_today = (y == today.year and m == today.month and d == today.day)
                            bg_col = ACCENT if is_today else BG
                            fg_col = "white" if is_today else FG
                            
                            btn = tk.Button(
                                grid_frame, text=str(d), font=("Helvetica", 10),
                                bg=bg_col, fg=fg_col, relief="flat", bd=0,
                                width=3, cursor="hand2",
                                activebackground=ACCENT, activeforeground="white",
                            )
                            btn.config(command=lambda dd=d: select_day(dd))
                            btn.grid(row=1 + cell // 7, column=cell % 7, pady=1)
                            day_buttons.append(btn)
                            cell += 1
                    
                    def select_day(day):
                        chosen = f"{state['year']:04d}-{state['month']:02d}-{day:02d}"
                        de.delete(0, tk.END)
                        de.insert(0, chosen)
                        top.destroy()
                    
                    refresh()
                
                tk.Button(f_row, text="📅", font=("Helvetica", 11), bg=BG, fg=FG,
                         relief="flat", bd=0, cursor="hand2",
                         command=open_cal).grid(row=0, column=1, padx=(4,0))
                
                entries[key] = date_entry
            
            else:
                # Caso speciale per race_series: entry + bottone per selezionare da lista
                if key == "race_series":
                    f_row = tk.Frame(edit_win, bg=BG)
                    f_row.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                    f_row.grid_columnconfigure(0, weight=1)
                    
                    series_entry = tk.Entry(f_row, font=("Helvetica", 10), fg=FG, relief="solid", bd=1)
                    series_entry.grid(row=0, column=0, sticky="ew")
                    series_entry.insert(0, str(data.get(key, "") or ""))
                    
                    def open_series_selector(series_entry=series_entry, parent=edit_win):
                        """Callback per il bottone di selezione serie"""
                        def on_series_selected(selected_series):
                            series_entry.delete(0, tk.END)
                            series_entry.insert(0, selected_series)
                        
                        self.open_race_series_selector(on_series_selected, parent)
                    
                    tk.Button(f_row, text="📋", font=("Helvetica", 11), bg=BG, fg=FG,
                             relief="flat", bd=0, cursor="hand2",
                             command=open_series_selector).grid(row=0, column=1, padx=(4,0))
                    
                    entries[key] = series_entry
                else:
                    # Luogo: campo libero + 🔍 che lo legge dall'arrivo del percorso
                    if key == "luogo":
                        f_row = tk.Frame(edit_win, bg=BG)
                        f_row.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                        f_row.grid_columnconfigure(0, weight=1)

                        luogo_entry = tk.Entry(f_row, font=("Helvetica", 10), fg=FG, relief="solid", bd=1)
                        luogo_entry.grid(row=0, column=0, sticky="ew")
                        luogo_entry.insert(0, str(data.get(key, "") or ""))

                        feedback_label = tk.Label(f_row, text="", font=("Helvetica", 8),
                                                  fg="#059669", bg=BG)
                        feedback_label.grid(row=1, column=0, sticky="w", padx=0, pady=(2,0))

                        tk.Button(f_row, text="🔍", font=("Helvetica", 11), bg=BG, fg=FG,
                                  relief="flat", bd=0, cursor="hand2",
                                  command=lambda: cerca_luogo()).grid(row=0, column=1, padx=(4,0))

                        entries[key] = luogo_entry
                    else:
                        entry = tk.Entry(edit_win, width=35, font=("Helvetica", 10))
                        entry.insert(0, str(data.get(key, "") or ""))
                        entry.grid(row=i, column=1, sticky="ew", padx=12, pady=6)
                        entries[key] = entry
        
        # Auto-slug: quando cambia titolo o data, aggiorna slug automaticamente
        slug_manual = tk.BooleanVar(value=False)
        
        def update_slug(*args):
            """Aggiorna slug automaticamente dal titolo, data, genere e categoria se non modificato manualmente"""
            if not slug_manual.get():
                try:
                    titolo = entries['titolo'].get().strip()
                    data_str = entries['data'].get().strip()
                    year = data_str.split('-')[0] if data_str and len(data_str) >= 4 else "2026"
                    
                    # Aggiungi il codice categoria allo slug, considerando il flag WT
                    genere = entries['genere'].get() if isinstance(entries['genere'], tk.StringVar) else ""
                    
                    # Estrai il valore di WT dal checkbox
                    is_wt = entries.get('wt', tk.BooleanVar()).get() if hasattr(entries.get('wt'), 'get') else False
                    
                    # Estrai TUTTE le categorie selezionate e ordinale
                    categoria_order = ['Allievi', 'Junior', 'U23', 'Elite']
                    categorie_selezionate = []
                    if isinstance(entries['categoria'], dict):
                        for cat in categoria_order:
                            if cat in entries['categoria'] and entries['categoria'][cat].get():
                                categorie_selezionate.append(cat)
                    
                    # Genera i codici categoria per ogni categoria selezionata (o WT se is_wt=True)
                    cat_codes = []
                    for categoria in categorie_selezionate:
                        cat_code = get_slug_suffix(genere, categoria, is_wt)
                        if cat_code:
                            cat_codes.append(cat_code)
                            # Se WT, aggiungi solo una volta
                            if is_wt:
                                break
                    
                    if titolo:
                        new_auto_slug = slugify(titolo) + f"-{year}"
                        if cat_codes:
                            new_auto_slug += f"-{'-'.join(cat_codes)}"
                    else:
                        new_auto_slug = ""
                    
                    entries['slug'].delete(0, tk.END)
                    entries['slug'].insert(0, new_auto_slug)
                except:
                    pass
        
        # Collega i binding SOLO per gare nuove
        if is_new:
            # Collega i binding per titolo e data
            if isinstance(entries['titolo'], tk.Entry):
                entries['titolo'].bind("<KeyRelease>", update_slug)
            
            if isinstance(entries['data'], tk.Entry):
                entries['data'].bind("<KeyRelease>", update_slug)
                entries['data'].bind("<FocusOut>", update_slug)
            
            # Collega binding per genere (StringVar)
            if isinstance(entries['genere'], tk.StringVar):
                entries['genere'].trace_add("write", update_slug)
            
            # Collega binding per categoria (dict di BooleanVar)
            if isinstance(entries['categoria'], dict):
                for cat, var in entries['categoria'].items():
                    var.trace_add("write", update_slug)
            
            # Collega binding per WT (BooleanVar)
            if 'wt' in entries and hasattr(entries['wt'], 'trace_add'):
                entries['wt'].trace_add("write", update_slug)
        
        # Quando l'utente modifica lo slug manualmente, disabilita l'auto-update
        if isinstance(entries['slug'], tk.Entry):
            def on_slug_edit(event):
                slug_manual.set(True)
            entries['slug'].bind("<KeyPress>", on_slug_edit)
        
        # ── NAT Champ: auto-popola titolo, serie e slug ──────────────────────────
        # Spuntando "Campionato nazionale" e scegliendo Paese + Disciplina il form compila da solo
        #   titolo  → es. "Italiano Strada"     serie → es. "ita road"     slug → es. italiano-strada-2026-DJ
        # Un campo modificato a mano non viene più sovrascritto (finché non si ri-spunta NAT Champ).
        # In modifica lo slug NON viene toccato (si rinominerebbero i file): usa "Rigenera slug".
        nat_state = {'ultimo_auto': {}, 'forza': False}

        def _nat_autofill(*_):
            if not entries['nat_champ'].get():
                return
            auto = nat_valori_auto(PAESI_BANDIERA.get(entries['paese_nat'].get()), entries['disciplina'].get())
            if not auto:
                return  # paese o disciplina non ancora scelti: si riprova al prossimo cambio
            attuali = {'titolo': entries['titolo'].get(), 'race_series': entries['race_series'].get()}
            da_scrivere = nat_applica_auto(auto, attuali, nat_state['ultimo_auto'], nat_state['forza'])
            nat_state['forza'] = False
            nat_state['ultimo_auto'] = auto
            for campo, valore in da_scrivere.items():
                entries[campo].delete(0, tk.END)
                entries[campo].insert(0, valore)
            if is_new:
                update_slug()

        def _on_nat_toggle(*_):
            if entries['nat_champ'].get():
                nat_state['forza'] = True   # appena spuntato: sovrascrive anche titolo/serie già presenti
            _nat_autofill()

        entries['nat_champ'].trace_add("write", _on_nat_toggle)
        entries['paese_nat'].trace_add("write", _nat_autofill)
        entries['disciplina'].trace_add("write", _nat_autofill)
        
        # Genera slug iniziale SOLO per gare nuove
        if is_new:
            update_slug()
        
        # ── Tipo pista: km e dislivello non si conteggiano ─────────────────────
        era_pista = [data.get('disciplina') == 'Tipo pista']

        def on_disciplina_change(*args):
            pista = entries['disciplina'].get() == "Tipo pista"
            if pista == era_pista[0]:
                return      # es. Strada → ITT: i valori scritti restano
            era_pista[0] = pista
            if pista:
                per_giro.leggi(entries['distanza_km'].get(), entries['dislivello_m'].get())
                per_giro.scritto = {'km': '', 'elev': ''}
                entries['distanza_km'].delete(0, tk.END)
                entries['dislivello_m'].delete(0, tk.END)
            else:
                try:
                    scrivi_totali(int(entries['giri'].get()))
                except (ValueError, tk.TclError):
                    scrivi_totali(per_giro.giri)

        # Se la disciplina è una StringVar, collega il binding
        if isinstance(entries['disciplina'], tk.StringVar):
            entries['disciplina'].trace_add("write", on_disciplina_change)
        
        if isinstance(entries.get('gpx_reference'), tk.StringVar):
            entries['gpx_reference'].trace_add("write", on_riferimento)

        def load_gpx_file():
            """Carica file GPX e aggiorna i dati della gara"""
            gpx_file = filedialog.askopenfilename(
                title="Seleziona file GPX",
                filetypes=[('GPX files', '*.gpx'), ('All files', '*.*')],
                parent=edit_win
            )
            
            if not gpx_file:
                return
            
            try:
                gpx_data = parse_gpx(Path(gpx_file))
                
                if not gpx_data.get('gpx_points'):
                    messagebox.showwarning("Attenzione", "Il file GPX non contiene dati validi")
                    return
                
                # Il GPX è un giro: i totali si calcolano con i giri impostati
                per_giro.base = {'km': gpx_data.get('distanza_km'), 'elev': gpx_data.get('dislivello_m')}
                if entries['disciplina'].get() != "Tipo pista":
                    try:
                        scrivi_totali(int(entries['giri'].get()))
                    except (ValueError, tk.TclError):
                        scrivi_totali(per_giro.giri)
                
                # Salva i punti GPX nei dati (save_race() li sposterà nel file separato)
                data['gpx_points'] = gpx_data['gpx_points']
                # Pulisci gpx_reference se si carica un gpx proprio
                if 'gpx_reference' in data:
                    del data['gpx_reference']
                # Aggiorna anche il widget del combo GPX reference
                if isinstance(entries.get('gpx_reference'), tk.StringVar):
                    entries['gpx_reference'].set(opzioni_gare[0])  # Imposta a "[GPX Caricato]"
                
                messagebox.showinfo("Successo", "GPX caricato con successo!\nDistanza e dislivello sono stati aggiornati.")
                
                # Porta la finestra di modifica in primo piano
                edit_win.lift()
                edit_win.attributes("-topmost", True)
                edit_win.after(500, lambda: edit_win.attributes("-topmost", False))
            
            except Exception as e:
                messagebox.showerror("Errore", f"Errore nel caricamento del GPX:\n{str(e)}")
        
        def save_changes():
            new_slug = None
            
            for key, widget in entries.items():
                if key == "categoria":
                    # Estrai categorie selezionate dai checkbutton
                    if isinstance(widget, dict):
                        selected_cats = [cat for cat, var in widget.items() if var.get()]
                        data[key] = selected_cats
                    continue
                
                if key == "wt":
                    # Estrai valore booleano dal checkbox WT
                    data[key] = widget.get() if hasattr(widget, 'get') else bool(widget)
                    # Se è False, non lo salvare nel JSON (per ridurre dimensione)
                    if not data[key] and key in data:
                        del data[key]
                    continue
                
                if key in ("nat_champ", "paese_nat"):
                    # Campi solo-form: vengono tradotti in livello/paese dopo il ciclo
                    data[key] = widget.get()
                    continue
                
                if key == "gpx_reference":
                    current_val = widget.get()
                    if not current_val or current_val == "[GPX Caricato]":
                        if key in data:
                            del data[key]
                    else:
                        # Formato: "gpx-slug (gpx-slug-gpx.json)" → prendi la parte prima del spazio
                        gpx_ref_slug = current_val.split(" (")[0].strip()
                        if gpx_ref_slug:
                            data[key] = gpx_ref_slug
                    continue
                
                val = widget.get() if hasattr(widget, 'get') else widget
                
                if key == "slug":
                    new_slug = val
                    data[key] = val
                    continue
                
                if key in ("distanza_km", "dislivello_m", "giri", "velocita_media_kmh"):
                    try:
                        if key == "giri":
                            val = max(1, int(val)) if str(val).strip() else 1
                        else:
                            val = parse_numero(val)
                    except (ValueError, tk.TclError):
                        messagebox.showerror("Errore", f"Valore non numerico nel campo '{key}': {val}", parent=edit_win)
                        return
                elif key == "race_series":
                    # Rendi case-insensitive: converti a minuscolo
                    val = val.lower() if val else ""
                               
                data[key] = val
            
            # Se è Tipo pista, forza distanza_km e dislivello_m a None (non conteggiati)
            # e salva SOLO metriche lap in _base_km/_base_elev.
            if data.get('disciplina') == 'Tipo pista':
                data['distanza_km'] = None
                data['dislivello_m'] = None
                data['_base_km'] = per_giro.base['km']
                data['_base_elev'] = per_giro.base['elev']
            else:
                data.pop('_base_km', None)
                data.pop('_base_elev', None)
            
            # Se è nuova gara, genera slug automaticamente
            if is_new and (not new_slug or new_slug.strip() == ""):
                year = data.get('data', '').split('-')[0] if data.get('data') else "2026"
                new_slug = slugify(data.get('titolo', '')) + f"-{year}"
                data['slug'] = new_slug
            elif new_slug:
                data['slug'] = new_slug
            
            # Validazioni
            if not data.get('titolo', '').strip():
                messagebox.showerror("Errore", "Titolo obbligatorio")
                return
            
            if not data.get('race_series', '').strip():
                messagebox.showerror("Errore", "Serie obbligatoria")
                return
            
            if not data.get('slug', '').strip():
                messagebox.showerror("Errore", "Slug obbligatorio")
                return
            
            if not validate_date_string(data.get('data', '')):
                messagebox.showerror("Errore", "Data non valida (formato AAAA-MM-GG)", parent=edit_win)
                return

            motivo = slug_occupato(data['slug'], None if is_new else original_slug)
            if motivo:
                messagebox.showerror("Errore", motivo, parent=edit_win)
                return

            # NAT Champ: campi del form → livello/paese nel JSON.
            # Validato PRIMA di rinominare/spostare i file, così un errore non lascia dati a metà.
            nat_attivo = bool(data.get('nat_champ', False))
            codice_paese = PAESI_BANDIERA.get(data.get('paese_nat', "—"))
            if nat_attivo and not codice_paese:
                messagebox.showerror("Errore", "NAT Champ: seleziona il paese del campionato")
                return
            data.pop('nat_champ', None)
            data.pop('paese_nat', None)
            if nat_attivo:
                data['livello'] = LIVELLO_NAZIONALE
                data['paese'] = codice_paese
            elif data.get('livello') == LIVELLO_NAZIONALE:
                # NAT Champ disattivato: rimuove i due campi
                data.pop('livello', None)
                data.pop('paese', None)
            
            # Slug cambiato: il GPX si sposta e chi lo richiamava viene aggiornato
            if not is_new and original_slug and original_slug != data.get('slug'):
                rinomina_gara(original_slug, data['slug'])

            # Salva
            save_race(data.get('slug'), data)
            messagebox.showinfo("Salvato", "Gara modificata con successo!")
            self.refresh_list()
            edit_win.destroy()
        
        row_button = len(fields)
        button_frame = tk.Frame(edit_win, bg=BG)
        button_frame.grid(row=row_button, column=0, columnspan=2, sticky="ew", padx=12, pady=12)
        
        def regenerate_slug():
            """Forza la rigenerazione dello slug automatico"""
            slug_manual.set(False)
            update_slug()
        
        tk.Button(button_frame, text="📁 Carica GPX", bg="#8b5cf6", fg="white", padx=12, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=load_gpx_file).pack(side="left", padx=(0, 6))
        tk.Button(button_frame, text="🔧 Rigenera slug", bg="#06b6d4", fg="white", padx=12, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=regenerate_slug).pack(side="left", padx=(0, 6))
        tk.Button(button_frame, text="Salva", bg=ACCENT, fg="white", padx=16, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=save_changes).pack(side="left", padx=(0, 6))
        tk.Button(button_frame, text="Annulla", bg="#d1d5db", fg=FG, padx=16, pady=6,
                 relief="flat", bd=0, cursor="hand2", command=lambda: chiudi_modulo(edit_win)).pack(side="left")
        
        edit_win.columnconfigure(1, weight=1)

        def stato():
            return stato_campi(edit_win), id(data.get('gpx_points'))

        iniziale = stato()
        edit_win.modificato = lambda: stato() != iniziale
        edit_win.protocol("WM_DELETE_WINDOW", lambda: chiudi_modulo(edit_win))
    
    def add_stage_race(self):
        """Apre il form per creare una nuova corsa a tappe"""
        self.open_stage_race_form(initial_data=None, is_new=True, tipo_evento='corsa_a_tappe')

    def add_campionato(self):
        """Apre il form per creare un nuovo campionato (Mondiale/Europeo/...)"""
        self.open_stage_race_form(initial_data=None, is_new=True, tipo_evento='campionato')

    def open_stage_race_form(self, initial_data: dict = None, is_new: bool = True, tipo_evento: str = None):
        """Form completo per creare/modificare una corsa a tappe o un campionato.

        tipo_evento: 'corsa_a_tappe' o 'campionato'. Se non passato, viene dedotto
        da initial_data['tipo'] (utile per apertura in modifica), con fallback
        a 'corsa_a_tappe'. Determina in modo FISSO quali campi mostrare — non è
        più un dropdown modificabile a form aperto: una corsa a tappe e un
        campionato sono entità diverse fin dal bottone con cui si crea la gara.
        """
        if tipo_evento is None:
            tipo_evento = (initial_data or {}).get('tipo') or 'corsa_a_tappe'
        if tipo_evento not in ('corsa_a_tappe', 'campionato'):
            tipo_evento = 'corsa_a_tappe'
        is_campionato = tipo_evento == 'campionato'

        win = tk.Toplevel(self.root)
        titolo_finestra = "Nuovo campionato" if is_campionato else "Nuova corsa a tappe"
        win.title(titolo_finestra if is_new else f"Modifica: {(initial_data or {}).get('titolo', '')}")
        win.configure(bg=BG)

        # ── dati interni ───────────────────────────────────────────────────
        data = (initial_data or {}).copy()
        duplicate_mode = bool(data.pop('_duplicate_from', False))
        # Lista tappe: ognuna è un dict con chiavi:
        #   numero, nome, slug_tappa, data, disciplina, distanza_km, dislivello_m, luogo, velocita_media_kmh, gpx_points
        stages: list[dict] = []
        if data.get('tappe'):
            for t in data['tappe']:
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

                stages.append({
                    '_slug_originale': None if duplicate_mode else stage_slug,
                    'numero':       t.get('numero', len(stages) + 1),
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

        if is_campionato and stages:
            # Le prove di un campionato si mostrano sempre in ordine cronologico
            stages.sort(key=lambda s: s.get('data') or '9999-99-99')
            for _i, _s in enumerate(stages):
                _s['numero'] = _i + 1

        selected_stage = [None]  # indice tappa selezionata

        # ── layout principale con Canvas scrollabile ────────────────────────
        main_frame = tk.Frame(win, bg=BG)
        main_frame.pack(fill="both", expand=True)

        canvas = tk.Canvas(main_frame, bg=BG, highlightthickness=0)
        scrollbar = tk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        scroll_frame = tk.Frame(canvas, bg=BG)
        sw_id = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")

        def _on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))
        def _on_canvas_configure(e):
            canvas.itemconfig(sw_id, width=e.width)

        scroll_frame.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        def _on_mousewheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        win.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))

        # ── Sezione 1: dati corsa principale ──────────────────────────────
        tk.Frame(scroll_frame, bg=ACCENT, height=4).pack(fill="x")
        tk.Label(scroll_frame, text="\u26f0  Corsa a Tappe", font=("Helvetica", 14, "bold"),
                 bg=BG, fg=FG, pady=8).pack(anchor="w", padx=14)

        race_frame = tk.LabelFrame(scroll_frame, text="Dati corsa principale",
                                   bg=BG, fg=FG, font=("Helvetica", 10, "bold"),
                                   padx=10, pady=8)
        race_frame.pack(fill="x", padx=14, pady=(0, 8))
        race_frame.columnconfigure(1, weight=1)

        race_entries = {}

        import calendar as cal_mod

        def _open_calendar(parent_win, sv, min_date=None, max_date=None, reference_date=None):
            """Popup calendario. sv è un tk.StringVar che contiene la data AAAA-MM-GG.
            min_date e max_date sono stringhe AAAA-MM-GG per limitare le date selezionabili.
            reference_date è una stringa AAAA-MM-GG per impostare il mese/anno iniziale (invece di today)."""
            try:
                parts = sv.get().split("-")
                cur_year, cur_month = int(parts[0]), int(parts[1])
            except Exception:
                # Se reference_date è fornito, usa quello come punto di partenza
                if reference_date:
                    try:
                        p = reference_date.split("-")
                        cur_year, cur_month = int(p[0]), int(p[1])
                    except:
                        _td = date.today()
                        cur_year, cur_month = _td.year, _td.month
                else:
                    _td = date.today()
                    cur_year, cur_month = _td.year, _td.month
            
            # Converti min_date e max_date in date objects
            min_d = None
            max_d = None
            if min_date:
                try:
                    p = min_date.split("-")
                    min_d = date(int(p[0]), int(p[1]), int(p[2]))
                except:
                    pass
            if max_date:
                try:
                    p = max_date.split("-")
                    max_d = date(int(p[0]), int(p[1]), int(p[2]))
                except:
                    pass
            
            top = tk.Toplevel(parent_win)
            top.title("Seleziona data")
            top.resizable(False, False)
            top.attributes("-topmost", True)
            top.configure(bg=BG)
            top.grab_set()
            state = {"year": cur_year, "month": cur_month}
            
            # ── Navigazione mese/anno con controllo anno ──
            nav = tk.Frame(top, bg=BG)
            nav.pack(fill="x", padx=10, pady=(10, 4))
            
            # Bottone anno (cliccabile per scegliere l'anno)
            lbl_mese = tk.Label(nav, text="", font=("Helvetica", 11, "bold"),
                                bg=BG, fg=FG, width=18, cursor="hand2")
            lbl_mese.pack(side="left", expand=True)
            
            def open_year_picker():
                """Popup per scegliere l'anno rapidamente"""
                year_win = tk.Toplevel(top)
                year_win.title("Scegli anno")
                year_win.resizable(False, False)
                year_win.attributes("-topmost", True)
                year_win.configure(bg=BG)
                year_win.grab_set()
                
                # Range di anni: da 2020 a 2035
                years = list(range(2020, 2036))
                
                tk.Label(year_win, text="Seleziona anno:", font=("Helvetica", 10, "bold"),
                        bg=BG, fg=FG, pady=8).pack()
                
                buttons_frame = tk.Frame(year_win, bg=BG, padx=10)
                buttons_frame.pack(pady=8)
                
                for i, y in enumerate(years):
                    col = i % 4
                    row = i // 4
                    bg_y = ACCENT if y == state["year"] else BG
                    fg_y = "white" if y == state["year"] else FG
                    
                    def _select_year(yy=y):
                        state["year"] = yy
                        year_win.destroy()
                        _cal_ref()
                    
                    tk.Button(buttons_frame, text=str(y), font=("Helvetica", 9),
                             bg=bg_y, fg=fg_y, relief="solid", bd=1,
                             width=5, cursor="hand2",
                             activebackground=ACCENT, activeforeground="white",
                             command=_select_year).grid(row=row, column=col, padx=2, pady=2)
            
            lbl_mese.bind("<Button-1>", lambda e: open_year_picker())
            
            def prev_m():
                if state["month"] == 1: state["month"] = 12; state["year"] -= 1
                else: state["month"] -= 1
                _cal_ref()
            
            def next_m():
                if state["month"] == 12: state["month"] = 1; state["year"] += 1
                else: state["month"] += 1
                _cal_ref()
            
            tk.Button(nav, text="◀◀", font=("Helvetica", 9), bg=BG, fg=FG,
                      relief="flat", bd=0, cursor="hand2",
                      command=lambda: (state.update({"year": state["year"] - 1}), _cal_ref())).pack(side="left", padx=2)
            tk.Button(nav, text="◄", font=("Helvetica", 10), bg=BG, fg=FG,
                      relief="flat", bd=0, cursor="hand2", command=prev_m).pack(side="left", padx=2)
            tk.Button(nav, text="►", font=("Helvetica", 10), bg=BG, fg=FG,
                      relief="flat", bd=0, cursor="hand2", command=next_m).pack(side="right", padx=2)
            tk.Button(nav, text="►►", font=("Helvetica", 9), bg=BG, fg=FG,
                      relief="flat", bd=0, cursor="hand2",
                      command=lambda: (state.update({"year": state["year"] + 1}), _cal_ref())).pack(side="right", padx=2)
            
            grid_f = tk.Frame(top, bg=BG)
            grid_f.pack(padx=10, pady=(0, 10))
            for col, g in enumerate(["Lu", "Ma", "Me", "Gi", "Ve", "Sa", "Do"]):
                tk.Label(grid_f, text=g, font=("Helvetica", 9, "bold"),
                         bg=BG, fg="#7a746b", width=3).grid(row=0, column=col, pady=(0, 4))
            day_btns = []
            
            def _cal_ref():
                for b in day_btns: b.destroy()
                day_btns.clear()
                y, m = state["year"], state["month"]
                lbl_mese.config(text=f"{cal_mod.month_name[m]} {y}")
                first_wd = cal_mod.weekday(y, m, 1)
                n_days = cal_mod.monthrange(y, m)[1]
                _today = date.today()
                cell = 0
                for _ in range(first_wd):
                    tk.Label(grid_f, text="", bg=BG, width=3).grid(
                        row=1 + cell // 7, column=cell % 7)
                    cell += 1
                for d in range(1, n_days + 1):
                    curr_date = date(y, m, d)
                    is_today = (y == _today.year and m == _today.month and d == _today.day)
                    
                    # Verifica se la data è nel range (se specificato)
                    is_in_range = True
                    if min_d and curr_date < min_d:
                        is_in_range = False
                    if max_d and curr_date > max_d:
                        is_in_range = False
                    
                    # Colore e stato del bottone
                    if is_in_range:
                        bg_color = ACCENT if is_today else BG
                        fg_color = "white" if is_today else FG
                        state_active = "normal"
                        cursor = "hand2"
                    else:
                        # Disabilitato: grigio scuro con forte contrasto
                        bg_color = "#d0d0d0"
                        fg_color = "#555555"
                        state_active = "disabled"
                        cursor = "arrow"
                    
                    btn = tk.Button(
                        grid_f, text=str(d), font=("Helvetica", 10),
                        bg=bg_color, fg=fg_color,
                        relief="solid", bd=1, width=3, cursor=cursor,
                        activebackground=ACCENT if is_in_range else "#c8c8c8",
                        activeforeground="white" if is_in_range else "#333333",
                        state=state_active,
                    )
                    if is_in_range:
                        btn.config(command=lambda dd=d: _pick(dd))
                    btn.grid(row=1 + cell // 7, column=cell % 7, pady=1)
                    day_btns.append(btn)
                    cell += 1
            
            def _pick(day):
                sv.set(f"{state['year']:04d}-{state['month']:02d}-{day:02d}")
                top.destroy()
            
            _cal_ref()

        def _race_date_field(parent, row, key, label, default=""):
            """Come _race_field ma con bottone 📅 per aprire il calendario."""
            tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            f = tk.Frame(parent, bg=BG)
            f.grid(row=row, column=1, sticky="ew", pady=4)
            f.columnconfigure(0, weight=1)
            var = tk.StringVar(value=str(data.get(key, default) or default))
            tk.Entry(f, textvariable=var, font=("Helvetica", 10), relief="solid", bd=1).grid(
                row=0, column=0, sticky="ew")
            
            def open_cal():
                # Se è data_fine, usa data_inizio come reference per il mese iniziale
                ref_date = None
                if key == 'data_fine' and 'data_inizio' in race_entries:
                    ref_date = race_entries['data_inizio'].get().strip()
                    if not ref_date:
                        ref_date = None
                _open_calendar(win, var, reference_date=ref_date)
            
            tk.Button(f, text="📅", font=("Helvetica", 11), bg=BG, fg=FG,
                      relief="flat", bd=0, cursor="hand2",
                      command=open_cal).grid(row=0, column=1, padx=(4, 0))
            race_entries[key] = var
            return var

        def _race_field(parent, row, key, label, default=""):
            tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            var = tk.StringVar(value=str(data.get(key, default) or default))
            e = tk.Entry(parent, textvariable=var, font=("Helvetica", 10), relief="solid", bd=1)
            e.grid(row=row, column=1, sticky="ew", pady=4)
            race_entries[key] = var
            return var

        _race_field(race_frame, 0, 'titolo', "Titolo corsa" if not is_campionato else "Titolo campionato")

        if not is_campionato:
            _race_date_field(race_frame, 1, 'data_inizio', "Data inizio",
                             data.get('data_inizio') or data.get('data') or date.today().isoformat())
            _race_date_field(race_frame, 2, 'data_fine',   "Data fine",
                             data.get('data_fine') or '')
            _race_field(race_frame, 3, 'luogo',       "Luogo")

            # Genere combo
            tk.Label(race_frame, text="Genere", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=4, column=0, sticky="w", padx=(0, 8), pady=4)
            genere_var = tk.StringVar(value=data.get('genere', 'Femminile'))
            tk.OptionMenu(race_frame, genere_var, *GENERI).grid(row=4, column=1, sticky="ew", pady=4)
            race_entries['genere'] = genere_var

            # Categoria checkboxes
            tk.Label(race_frame, text="Categorie", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=5, column=0, sticky="w", padx=(0, 8), pady=4)
            cat_frame = tk.Frame(race_frame, bg=BG)
            cat_frame.grid(row=5, column=1, sticky="ew", pady=4)
            current_cats = data.get('categoria', ['Junior'])
            if isinstance(current_cats, str):
                current_cats = [current_cats]
            cat_vars: dict[str, tk.BooleanVar] = {}
            for cat in CATEGORIE:
                v = tk.BooleanVar(value=cat in current_cats)
                tk.Checkbutton(cat_frame, text=cat, variable=v, bg=BG,
                               font=("Helvetica", 9)).pack(side="left", padx=(0, 10))
                cat_vars[cat] = v
            race_entries['categoria'] = cat_vars

            # World Tour (WT) — concetto non applicabile ai campionati
            tk.Label(race_frame, text="World Tour (WT)", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=6, column=0, sticky="w", padx=(0, 8), pady=4)
            wt_var = tk.BooleanVar(value=bool(data.get('wt', False)))
            tk.Checkbutton(race_frame, text="Corsa di categoria WT", variable=wt_var, bg=BG,
                           font=("Helvetica", 9)).grid(row=6, column=1, sticky="w", pady=4)
            race_entries['wt'] = wt_var
            livello_var = tk.StringVar(value='')  # non usato fuori dai campionati
        else:
            # Un campionato NON ha un range di date unico (le prove — Strada,
            # ITT, staffetta mista/cronosquadre — possono cadere anche a mesi
            # di distanza, specie nei campionati nazionali), né un luogo unico,
            # né un genere/categoria unico: quello si imposta per ogni singola
            # prova nel pannello sotto. Qui c'è solo il Livello del campionato.
            tk.Label(race_frame, text="Livello", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=1, column=0, sticky="w", padx=(0, 8), pady=4)
            livello_var = tk.StringVar(value=data.get('livello') or LIVELLI_CAMPIONATO[0])
            tk.OptionMenu(race_frame, livello_var, *LIVELLI_CAMPIONATO).grid(row=1, column=1, sticky="ew", pady=4)
            race_entries['livello'] = livello_var

            # Località ospitante — opzionale, generale per tutto il campionato
            # (es. "Montreal, Canada"): le singole prove possono comunque avere
            # un proprio luogo diverso, che ha la precedenza se impostato.
            tk.Label(race_frame, text="Località ospitante", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=2, column=0, sticky="w", padx=(0, 8), pady=4)
            luogo_campionato_var = tk.StringVar(value=data.get('luogo') or '')
            tk.Entry(race_frame, textvariable=luogo_campionato_var, font=("Helvetica", 10),
                     relief="solid", bd=1).grid(row=2, column=1, sticky="ew", pady=4)
            race_entries['luogo'] = luogo_campionato_var

            # Paese (per la bandiera di sfondo) — selezionato da un elenco
            # chiuso apposta: un campo libero come "Località" non garantisce
            # di riconoscere il paese in modo affidabile (refusi, sigle,
            # lingue diverse...), un selettore sì.
            tk.Label(race_frame, text="Paese (bandiera)", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=3, column=0, sticky="w", padx=(0, 8), pady=4)
            NESSUN_PAESE = "— nessuna bandiera —"
            paesi_options = [NESSUN_PAESE] + sorted(PAESI_BANDIERA.keys())
            paese_iniziale = NESSUN_PAESE
            codice_esistente = data.get('paese')
            if codice_esistente:
                for nome, cod in PAESI_BANDIERA.items():
                    if cod == codice_esistente:
                        paese_iniziale = nome
                        break
            paese_var = tk.StringVar(value=paese_iniziale)
            tk.OptionMenu(race_frame, paese_var, *paesi_options).grid(row=3, column=1, sticky="ew", pady=4)
            race_entries['paese'] = paese_var

            tk.Label(
                race_frame,
                text="Data, genere, categoria e disciplina si impostano per ogni\nsingola prova nel pannello qui sotto (non a livello di campionato).",
                font=("Helvetica", 8), bg=BG, fg="#7a746b", justify="left"
            ).grid(row=4, column=0, columnspan=2, sticky="w", padx=(0, 8), pady=(0, 4))

            # Variabili "ombra" non mostrate: mantengono compatibile il resto del
            # form (validazioni, bound del calendario tappe) senza vincoli che
            # per un campionato non hanno senso (nessun range/genere unico).
            race_entries['data_inizio'] = tk.StringVar(value='')
            race_entries['data_fine']   = tk.StringVar(value='')
            race_entries['genere']      = tk.StringVar(value='')
            wt_var = tk.BooleanVar(value=False)
            race_entries['wt'] = wt_var
            cat_vars: dict[str, tk.BooleanVar] = {c: tk.BooleanVar(value=False) for c in CATEGORIE}
            race_entries['categoria'] = cat_vars

        # Serie (raggruppa edizioni dello stesso evento negli anni, es. "Mondiali")
        _race_field(race_frame, 7, 'race_series', "Serie")

        # Slug (auto-generato)
        tk.Label(race_frame, text="Slug corsa", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=8, column=0, sticky="w", padx=(0, 8), pady=4)
        original_slug = data.get('slug', '')
        slug_var = tk.StringVar(value=original_slug)
        slug_entry = tk.Entry(race_frame, textvariable=slug_var, font=("Helvetica", 10), relief="solid", bd=1)
        slug_entry.grid(row=8, column=1, sticky="ew", pady=4)
        race_entries['slug'] = slug_var
        slug_manual = [not is_new]  # se edit, lo slug non viene auto-rigenerato

        def _auto_slug(*_):
            if slug_manual[0]:
                return
            titolo = race_entries['titolo'].get().strip()

            if is_campionato:
                date_prove = sorted(s['data'] for s in stages if s.get('data'))
                year = (date_prove[0] if date_prove else date.today().isoformat()).split('-')[0]
                livello_code = {'Mondiale': 'mondiale', 'Europeo': 'europeo'}.get(livello_var.get(), slugify(livello_var.get()))
                if titolo:
                    new_slug = slugify(titolo) + f"-{year}"
                    if livello_code and livello_code not in new_slug:
                        new_slug += f"-{livello_code}"
                else:
                    new_slug = ""
                slug_var.set(new_slug)
                _refresh_stage_slugs()
                return

            data_s = race_entries['data_inizio'].get().strip()
            year = data_s.split('-')[0] if len(data_s) >= 4 else str(date.today().year)
            genere = race_entries['genere'].get()
            is_wt = wt_var.get()
            cats = [c for c, v in cat_vars.items() if v.get()]
            
            # Genera il suffisso categoria considerando WT
            cat_codes = []
            for cat in ['Allievi', 'Junior', 'U23', 'Elite']:
                if cat in cats:
                    cat_code = get_slug_suffix(genere, cat, is_wt)
                    if cat_code:
                        cat_codes.append(cat_code)
                        # Se WT, aggiungi solo una volta
                        if is_wt:
                            break
            
            cat_code_str = '-'.join(cat_codes)
            if titolo:
                new_slug = slugify(titolo) + f"-{year}"
                if cat_code_str:
                    new_slug += f"-{cat_code_str}"
            else:
                new_slug = ""
            slug_var.set(new_slug)
            _refresh_stage_slugs()

        race_entries['titolo'].trace_add("write", _auto_slug)
        if is_campionato:
            livello_var.trace_add("write", _auto_slug)
        else:
            race_entries['data_inizio'].trace_add("write", _auto_slug)
            race_entries['genere'].trace_add("write", _auto_slug)
            wt_var.trace_add("write", _auto_slug)
            for v in cat_vars.values():
                v.trace_add("write", _auto_slug)
        slug_entry.bind("<KeyPress>", lambda e: slug_manual.__setitem__(0, True))

        # ── Sezione 2: Tappe ───────────────────────────────────────────────
        stages_outer = tk.LabelFrame(scroll_frame, text=("Prove" if is_campionato else "Tappe"),
                                     bg=BG, fg=FG, font=("Helvetica", 10, "bold"),
                                     padx=10, pady=8)
        stages_outer.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        # Lista a sinistra + dettaglio a destra
        stages_pane = tk.Frame(stages_outer, bg=BG)
        stages_pane.pack(fill="both", expand=True)

        left_pane = tk.Frame(stages_pane, bg=BG, width=220)
        left_pane.pack(side="left", fill="y", padx=(0, 8))
        left_pane.pack_propagate(False)

        lf = tk.Frame(left_pane, bg="white", relief="solid", bd=1)
        lf.pack(fill="both", expand=True)
        s_scroll = tk.Scrollbar(lf)
        s_scroll.pack(side="right", fill="y")
        stage_listbox = tk.Listbox(lf, yscrollcommand=s_scroll.set, bg="white",
                                   selectmode="single", font=("Courier", 9), bd=0, width=22, height=10)
        stage_listbox.pack(side="left", fill="both", expand=True)
        s_scroll.config(command=stage_listbox.yview)

        btns_l = tk.Frame(left_pane, bg=BG)
        btns_l.pack(fill="x", pady=(6, 0))
        tk.Button(btns_l, text=("+ Aggiungi Prova" if is_campionato else "+ Aggiungi Tappa"), font=("Helvetica", 8), bg="#059669",
                  fg="white", relief="flat", bd=0, cursor="hand2",
                  command=lambda: _add_stage()).pack(fill="x", pady=(0, 3))
        tk.Button(btns_l, text=("− Rimuovi Prova" if is_campionato else "− Rimuovi Tappa"), font=("Helvetica", 8), bg="#dc2626",
                  fg="white", relief="flat", bd=0, cursor="hand2",
                  command=lambda: _remove_stage()).pack(fill="x")

        # Pannello dettaglio tappa (destra)
        right_pane = tk.Frame(stages_pane, bg=BG)
        right_pane.pack(side="left", fill="both", expand=True)

        detail_lf = tk.LabelFrame(right_pane, text=("Dettaglio prova selezionata" if is_campionato else "Dettaglio tappa selezionata"),
                                   bg=BG, fg=FG, font=("Helvetica", 9, "bold"),
                                   padx=8, pady=6)
        detail_lf.pack(fill="both", expand=True)
        detail_lf.columnconfigure(1, weight=1)

        stage_entries: dict[str, tk.Variable] = {}
        stage_widgets: dict[str, tk.Widget] = {}

        def _make_detail_field(parent, row, key, label, default=""):
            tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=row, column=0, sticky="w", padx=(0, 6), pady=3)
            var = tk.StringVar(value=default)
            e = tk.Entry(parent, textvariable=var, font=("Helvetica", 9), relief="solid", bd=1)
            e.grid(row=row, column=1, sticky="ew", pady=3)
            stage_entries[key] = var
            stage_widgets[key] = e
            return var

        def _make_detail_date_field(parent, row, key, label):
            """Come _make_detail_field ma con bottone 📅 per aprire il calendario.
            Per le tappe, limita il range al data_inizio - data_fine della corsa."""
            tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=row, column=0, sticky="w", padx=(0, 6), pady=3)
            f = tk.Frame(parent, bg=BG)
            f.grid(row=row, column=1, sticky="ew", pady=3)
            f.columnconfigure(0, weight=1)
            var = tk.StringVar()
            tk.Entry(f, textvariable=var, font=("Helvetica", 9), relief="solid", bd=1).grid(
                row=0, column=0, sticky="ew")
            # Bottone calendario: passa il range della corsa a tappe
            tk.Button(f, text="📅", font=("Helvetica", 10), bg=BG, fg=FG,
                      relief="flat", bd=0, cursor="hand2",
                      command=lambda sv=var: _open_calendar(
                          win, sv,
                          min_date=race_entries['data_inizio'].get(),
                          max_date=race_entries['data_fine'].get()
                      )).grid(
                row=0, column=1, padx=(4, 0))
            stage_entries[key] = var
            return var

        # Numero tappa (editabile per riordinare) — per i campionati non esiste:
        # le prove si ordinano automaticamente per data
        numero_tappa_var = tk.IntVar(value=1)
        if not is_campionato:
            tk.Label(detail_lf, text="Numero tappa", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=0, column=0, sticky="w", padx=(0, 6), pady=3)
            tk.Spinbox(detail_lf, from_=1, to=99, textvariable=numero_tappa_var,
                       font=("Helvetica", 9), width=6).grid(row=0, column=1, sticky="w", pady=3)
        stage_entries['numero'] = numero_tappa_var
        
        _make_detail_field(detail_lf, 1, 'nome',         "Nome prova (auto)" if is_campionato else "Nome Tappa")
        if is_campionato:
            # Nome FISSO: si genera da genere/categoria/disciplina, non si digita
            stage_widgets['nome'].config(state="readonly", readonlybackground="#ede9e2")
        _make_detail_date_field(detail_lf, 2, 'data',    "Data")
        _make_detail_field(detail_lf, 3, 'distanza_km',  "Distanza (km)")
        _make_detail_field(detail_lf, 4, 'dislivello_m', "Dislivello (m)")
        _make_detail_field(detail_lf, 5, 'velocita_media_kmh', "Velocità media (km/h)")

        # Giri
        tk.Label(detail_lf, text="Giri circuito", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=6, column=0, sticky="w", padx=(0, 6), pady=3)
        giri_var = tk.IntVar(value=1)
        per_stage = [PerGiro()]        # valori per giro della tappa nel pannello
        caricando = [False]            # mentre si riempie il pannello, niente ricalcoli
        era_pista_s = [False]

        def _scrivi_totali_stage(giri):
            km_txt, elev_txt = per_stage[0].totali(giri)
            stage_entries['distanza_km'].set(km_txt)
            stage_entries['dislivello_m'].set(elev_txt)

        tk.Spinbox(detail_lf, from_=1, to=50, textvariable=giri_var,
                   font=("Helvetica", 9), width=6).grid(row=6, column=1, sticky="w", pady=3)
        stage_entries['giri'] = giri_var

        def _on_giri_change(*_):
            if selected_stage[0] is None or caricando[0]:
                return
            try:
                giri = max(1, int(giri_var.get()))
            except (ValueError, tk.TclError):
                return
            if disc_s_var.get() == 'Tipo pista':
                per_stage[0].giri = giri
                return
            per_stage[0].leggi(stage_entries['distanza_km'].get(), stage_entries['dislivello_m'].get())
            _scrivi_totali_stage(giri)

        giri_var.trace_add("write", _on_giri_change)

        tk.Label(detail_lf, text="Disciplina", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=7, column=0, sticky="w", padx=(0, 6), pady=3)
        disc_s_var = tk.StringVar(value="Strada")
        disc_s_menu = tk.OptionMenu(detail_lf, disc_s_var, *DISCIPLINE)
        disc_s_menu.config(font=("Helvetica", 9))
        disc_s_menu.grid(row=7, column=1, sticky="ew", pady=3)
        stage_entries['disciplina'] = disc_s_var
        
        def _on_stage_disciplina_change(*args):
            """Tipo pista: km e dislivello non si conteggiano."""
            if caricando[0]:
                return
            pista = disc_s_var.get() == "Tipo pista"
            if pista == era_pista_s[0]:
                return
            era_pista_s[0] = pista
            if pista:
                per_stage[0].leggi(stage_entries['distanza_km'].get(), stage_entries['dislivello_m'].get())
                per_stage[0].scritto = {'km': '', 'elev': ''}
                stage_entries['distanza_km'].set('')
                stage_entries['dislivello_m'].set('')
            else:
                _scrivi_totali_stage(per_stage[0].giri)

        disc_s_var.trace_add("write", _on_stage_disciplina_change)

        # Riga luogo + bottone reverse geocoding (on-demand, usa coordinate GPX della tappa)
        tk.Label(detail_lf, text="Luogo", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=8, column=0, sticky="w", padx=(0, 6), pady=3)
        luogo_frame = tk.Frame(detail_lf, bg=BG)
        luogo_frame.grid(row=8, column=1, sticky="ew", pady=3)
        luogo_frame.columnconfigure(0, weight=1)

        luogo_stage_var = tk.StringVar()
        luogo_stage_entry = tk.Entry(luogo_frame, textvariable=luogo_stage_var,
                                     font=("Helvetica", 9), relief="solid", bd=1)
        luogo_stage_entry.grid(row=0, column=0, sticky="ew")

        luogo_feedback_lbl = tk.Label(luogo_frame, text="", font=("Helvetica", 8),
                                      fg="#059669", bg=BG)
        luogo_feedback_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))

        def _cerca_luogo_tappa():
            """Pulsante 🔍: legge il luogo dall'arrivo del percorso della tappa."""
            idx = selected_stage[0]
            if idx is None:
                return
            tappa = stages[idx]
            salvato = None if tappa.get('_gpx_rimosso') else (tappa.get('_slug_originale') or tappa.get('slug_tappa'))
            punto = punto_arrivo(tappa.get('gpx_points'), tappa.get('gpx_reference'), salvato)
            if not punto:
                messagebox.showwarning("Attenzione", "Carica prima un GPX per questa tappa.", parent=win)
                return
            luogo_feedback_lbl.config(text="⏳ Ricerca in corso…", fg="#7a746b")

            def mostra(luogo):
                if luogo:
                    tappa['luogo'] = luogo
                    i_ora = selected_stage[0]
                    if i_ora is not None and stages[i_ora] is tappa:
                        luogo_stage_var.set(luogo)
                    luogo_feedback_lbl.config(text=f"✓ {luogo}", fg="#059669")
                else:
                    luogo_feedback_lbl.config(text="✗ Nessun luogo trovato", fg="#dc2626")
                win.after(3000, lambda: luogo_feedback_lbl.config(text=""))

            in_background(win, lambda: reverse_geocode(*punto), mostra)

        tk.Button(luogo_frame, text="🔍", font=("Helvetica", 10), bg=BG, fg=FG,
                  relief="flat", bd=0, cursor="hand2",
                  command=_cerca_luogo_tappa).grid(row=0, column=1, padx=(4, 0))

        stage_entries['luogo'] = luogo_stage_var

        # Genere e Categoria della singola prova (rilevanti solo per i Campionati:
        # in una corsa a tappe normale restano vuoti ed ereditano quelli della corsa)
        tk.Label(detail_lf, text="Genere prova", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=9, column=0, sticky="w", padx=(0, 6), pady=3)
        genere_stage_var = tk.StringVar(value="")
        tk.OptionMenu(detail_lf, genere_stage_var, "", *GENERI).grid(row=9, column=1, sticky="ew", pady=3)
        stage_entries['genere'] = genere_stage_var

        tk.Label(detail_lf, text="Categoria prova", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=10, column=0, sticky="w", padx=(0, 6), pady=3)
        categoria_stage_var = tk.StringVar(value="")
        tk.OptionMenu(detail_lf, categoria_stage_var, "", *CATEGORIE).grid(row=10, column=1, sticky="ew", pady=3)
        stage_entries['categoria'] = categoria_stage_var

        # Campionati: nome prova FISSO "<genere><categoria> <disciplina>" (es. "WJ Road Race"),
        # ricalcolato ogni volta che cambia uno dei tre campi
        if is_campionato:
            def _refresh_prova_nome(*_):
                stage_entries['nome'].set(prova_nome(
                    genere_stage_var.get().strip() or None,
                    categoria_stage_var.get().strip() or None,
                    disc_s_var.get(),
                ))
            for _v in (genere_stage_var, categoria_stage_var, disc_s_var):
                _v.trace_add("write", _refresh_prova_nome)
            _refresh_prova_nome()

        # Riga slug tappa con bottone rigenerazione
        tk.Label(detail_lf, text="Slug tappa", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=11, column=0, sticky="w", padx=(0, 6), pady=3)
        slug_frame = tk.Frame(detail_lf, bg=BG)
        slug_frame.grid(row=11, column=1, sticky="ew", pady=3)
        slug_frame.columnconfigure(0, weight=1)
        
        slug_t_var = tk.StringVar()
        slug_t_entry = tk.Entry(slug_frame, textvariable=slug_t_var, font=("Helvetica", 9),
                                state="readonly", relief="solid", bd=1,
                                readonlybackground="#ede9e2")
        slug_t_entry.grid(row=0, column=0, sticky="ew")
        
        def _regenerate_stage_slug():
            """Rigenerazione dello slug della tappa/prova in base ai dati correnti nel pannello"""
            idx = selected_stage[0]
            if idx is None:
                return
            # Costruisce un dict "provvisorio" con i valori attuali dei widget
            # (senza toccare numero/ordine, gestiti altrove) per calcolare lo slug
            temp_stage = dict(stages[idx])
            temp_stage['genere']     = stage_entries['genere'].get().strip() or None
            temp_stage['categoria']  = stage_entries['categoria'].get().strip() or None
            temp_stage['disciplina'] = stage_entries['disciplina'].get()
            if not is_campionato:
                try:
                    temp_stage['numero'] = int(numero_tappa_var.get())
                except (ValueError, TypeError):
                    temp_stage['numero'] = idx + 1
            novo_slug = _stage_auto_slug(temp_stage)
            slug_t_var.set(novo_slug)
            stages[idx]['slug_tappa'] = novo_slug
        
        tk.Button(slug_frame, text="🔄", font=("Helvetica", 10), bg=BG, fg=FG,
                  relief="flat", bd=0, cursor="hand2",
                  command=_regenerate_stage_slug).grid(row=0, column=1, padx=(4, 0))
        
        stage_entries['slug_tappa'] = slug_t_var

        # Stato GPX
        tk.Label(detail_lf, text="GPX", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=12, column=0, sticky="w", padx=(0, 6), pady=3)
        gpx_status_var = tk.StringVar(value="Nessun GPX caricato")
        gpx_status_lbl = tk.Label(detail_lf, textvariable=gpx_status_var,
                                   font=("Helvetica", 9), bg=BG, fg="#7a746b")
        gpx_status_lbl.grid(row=12, column=1, sticky="w", pady=3)

        gpx_btn_frame = tk.Frame(detail_lf, bg=BG)
        gpx_btn_frame.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        def _load_gpx_for_stage():
            idx = selected_stage[0]
            if idx is None:
                messagebox.showwarning("Attenzione", "Seleziona una tappa prima", parent=win)
                return
            gpx_path = filedialog.askopenfilename(
                title="Seleziona GPX per la tappa",
                filetypes=[("GPX files", "*.gpx"), ("All files", "*.*")],
                parent=win
            )
            if not gpx_path:
                return
            gpx_data = parse_gpx(Path(gpx_path))
            if not gpx_data.get('gpx_points'):
                messagebox.showwarning("Attenzione", "Il file GPX non contiene dati validi", parent=win)
                return
            stages[idx]['gpx_points'] = gpx_data['gpx_points']
            stages[idx]['gpx_reference'] = None
            stages[idx].pop('_gpx_rimosso', None)
            stages[idx]['_base_km']   = gpx_data.get('distanza_km')
            stages[idx]['_base_elev'] = gpx_data.get('dislivello_m')
            per_stage[0].base = {'km': gpx_data.get('distanza_km'), 'elev': gpx_data.get('dislivello_m')}
            # Se è Tipo pista i totali non si conteggiano
            if stage_entries['disciplina'].get() != 'Tipo pista':
                try:
                    giri = max(1, int(stage_entries['giri'].get()))
                except (ValueError, tk.TclError):
                    giri = 1
                _scrivi_totali_stage(giri)
            
            gpx_status_var.set("GPX caricato")
            gpx_status_lbl.config(fg="#059669")
            messagebox.showinfo("Successo", "GPX caricato per la tappa!", parent=win)

        def _clear_gpx_for_stage():
            idx = selected_stage[0]
            if idx is None:
                return
            stages[idx]['gpx_points'] = None
            stages[idx]['gpx_reference'] = None
            stages[idx]['_gpx_rimosso'] = True
            stages[idx].pop('_base_km',   None)
            stages[idx].pop('_base_elev', None)
            gpx_status_var.set("Nessun GPX caricato")
            gpx_status_lbl.config(fg="#7a746b")
            _refresh_stages_list()

        def _set_gpx_reference_for_stage():
            """Apre una finestra per scegliere un GPX già presente nel database."""
            idx = selected_stage[0]
            if idx is None:
                messagebox.showwarning("Attenzione", "Seleziona una tappa prima", parent=win)
                return

            # Raccoglie tutti i file GPX disponibili
            existing_races = []
            for gpx_file in sorted(GPX_DIR.glob("*-gpx.json"), reverse=True):
                gpx_slug = gpx_file.stem[:-4]   # rimuove '-gpx'
                details_file = GARE_DIR / f"{gpx_slug}.json"
                titolo = gpx_slug
                data_gara = ""
                if details_file.exists():
                    try:
                        d = json.loads(details_file.read_text(encoding='utf-8'))
                        titolo = d.get('titolo', gpx_slug)
                        data_gara = d.get('data', '')
                    except Exception as exc:
                        logger.warning("_set_gpx_reference_for_stage: impossibile leggere '%s': %s",
                                       details_file, exc)
                existing_races.append((gpx_slug, titolo, data_gara))

            if not existing_races:
                messagebox.showwarning(
                    "Attenzione",
                    "Non ci sono file GPX nel database (cartella gare-sorgenti/gpx/ vuota)",
                    parent=win,
                )
                return

            # Finestra di selezione
            ref_win = tk.Toplevel(win)
            ref_win.title("Seleziona GPX di riferimento")
            ref_win.geometry("520x420")
            ref_win.configure(bg=BG)
            ref_win.grab_set()

            tk.Label(ref_win, text="Seleziona la gara da cui usare il GPX:",
                     font=("Helvetica", 11, "bold"), bg=BG, fg=FG, pady=10).pack()

            # Campo ricerca
            search_frame = tk.Frame(ref_win, bg=BG)
            search_frame.pack(fill="x", padx=12, pady=(0, 8))
            tk.Label(search_frame, text="🔍 Ricerca:", font=("Helvetica", 9, "bold"),
                     bg=BG, fg="#7a746b").pack(side="left", padx=(0, 6))
            search_var_ref = tk.StringVar()
            search_entry_ref = tk.Entry(search_frame, textvariable=search_var_ref,
                                        font=("Helvetica", 10), bg="white", fg=FG,
                                        relief="solid", bd=1)
            search_entry_ref.pack(side="left", fill="x", expand=True)
            search_entry_ref.focus()

            list_frame_ref = tk.Frame(ref_win, bg="white", relief="solid", bd=1)
            list_frame_ref.pack(fill="both", expand=True, padx=12, pady=8)
            scrollbar_ref = tk.Scrollbar(list_frame_ref)
            scrollbar_ref.pack(side="right", fill="y")
            ref_listbox = tk.Listbox(list_frame_ref, yscrollcommand=scrollbar_ref.set,
                                     bg="white", selectmode="single",
                                     font=("Courier", 9), bd=0)
            ref_listbox.pack(side="left", fill="both", expand=True)
            scrollbar_ref.config(command=ref_listbox.yview)

            displayed_ref_indices = []

            def _update_ref_listbox(*args):
                nonlocal displayed_ref_indices
                ref_listbox.delete(0, tk.END)
                displayed_ref_indices = []
                needle = search_var_ref.get().lower()
                for i, (gs, titolo, data_gara) in enumerate(existing_races):
                    if needle == "" or needle in titolo.lower() or needle in gs.lower():
                        label = f"{data_gara or '????-??-??'}  {titolo[:40]:<40}  [{gs}]"
                        ref_listbox.insert(tk.END, label)
                        displayed_ref_indices.append(i)

            _update_ref_listbox()
            search_var_ref.trace_add("write", _update_ref_listbox)

            def _on_ref_select():
                sel = ref_listbox.curselection()
                if not sel:
                    messagebox.showwarning("Attenzione", "Seleziona una gara prima", parent=ref_win)
                    return
                chosen_slug, chosen_titolo, _ = existing_races[displayed_ref_indices[sel[0]]]
                # Il riferimento punta sempre alla sorgente reale del tracciato
                chosen_slug = resolve_gpx_slug(chosen_slug) or chosen_slug
                # Eredita dalla gara/tappa scelta giri, km e dislivello: prima si
                # azzeravano _base_km/_base_elev e il numero di giri restava a 1,
                # così un tracciato "1 giro" salvato come "9 giri" veniva mostrato
                # come 1 giro = gara completa.
                ref_info = get_reference_info(chosen_slug)
                # Applica il riferimento alla tappa corrente
                stages[idx]['gpx_reference'] = chosen_slug
                stages[idx]['gpx_points']    = None
                stages[idx]['giri']          = ref_info['giri']
                stages[idx]['_base_km']      = ref_info['_base_km']
                stages[idx]['_base_elev']    = ref_info['_base_elev']
                if ref_info.get('luogo'):     # il luogo si richiama insieme al GPX
                    stages[idx]['luogo'] = ref_info['luogo']
                    luogo_stage_var.set(ref_info['luogo'])
                stages[idx].pop('_gpx_rimosso', None)
                per_stage[0].base = {'km': ref_info['_base_km'], 'elev': ref_info['_base_elev']}
                per_stage[0].giri = ref_info['giri']
                caricando[0] = True
                stage_entries['giri'].set(ref_info['giri'])
                caricando[0] = False
                if stage_entries['disciplina'].get() == 'Tipo pista':
                    stage_entries['distanza_km'].set('')
                    stage_entries['dislivello_m'].set('')
                else:
                    _scrivi_totali_stage(ref_info['giri'])
                gpx_status_var.set(f"GPX di riferimento: {chosen_slug}")
                gpx_status_lbl.config(fg="#2563eb")
                _refresh_stages_list()
                ref_win.destroy()

            ref_listbox.bind("<Double-Button-1>", lambda e: _on_ref_select())

            btn_frame_ref = tk.Frame(ref_win, bg=BG)
            btn_frame_ref.pack(fill="x", padx=12, pady=(0, 12))
            tk.Button(btn_frame_ref, text="Seleziona", bg=ACCENT, fg="white", padx=16, pady=6,
                      relief="flat", bd=0, cursor="hand2",
                      command=_on_ref_select).pack(side="left", padx=(0, 6))
            tk.Button(btn_frame_ref, text="Annulla", bg="#d1d5db", fg=FG, padx=16, pady=6,
                      relief="flat", bd=0, cursor="hand2",
                      command=ref_win.destroy).pack(side="left")

        tk.Button(gpx_btn_frame, text="📁 Carica GPX", font=("Helvetica", 8),
                  bg="#8b5cf6", fg="white", relief="flat", bd=0, cursor="hand2",
                  command=_load_gpx_for_stage).pack(side="left", padx=(0, 6))
        tk.Button(gpx_btn_frame, text="🔗 Usa GPX esistente", font=("Helvetica", 8),
                  bg="#4a7fa5", fg="white", relief="flat", bd=0, cursor="hand2",
                  command=_set_gpx_reference_for_stage).pack(side="left", padx=(0, 6))
        tk.Button(gpx_btn_frame, text="✕ Rimuovi GPX", font=("Helvetica", 8),
                  bg="#6b7280", fg="white", relief="flat", bd=0, cursor="hand2",
                  command=_clear_gpx_for_stage).pack(side="left")

        # Bottone salva tappa (applica al dict stages)
        def _resort_stages_by_date():
            """Riordina le prove di un campionato cronologicamente (per data) e
            aggiorna selected_stage[0] in modo che il pannello di dettaglio
            continui a mostrare la prova che era selezionata."""
            idx = selected_stage[0]
            current = stages[idx] if idx is not None and idx < len(stages) else None
            stages.sort(key=lambda s: s.get('data') or '9999-99-99')
            for i, s in enumerate(stages):
                s['numero'] = i + 1
            if current is not None:
                selected_stage[0] = stages.index(current)

        def _save_current_stage() -> bool:
            idx = selected_stage[0]
            if idx is None:
                return True
            numeri = {}
            for campo in ('distanza_km', 'dislivello_m', 'velocita_media_kmh'):
                testo = stage_entries[campo].get()
                try:
                    numeri[campo] = parse_numero(testo)
                except ValueError:
                    messagebox.showerror("Errore", f"Valore non numerico nel campo '{campo}': {testo}", parent=win)
                    return False
            km, elev, vel = numeri['distanza_km'], numeri['dislivello_m'], numeri['velocita_media_kmh']
            try:
                giri = int(stage_entries['giri'].get())
            except (ValueError, TypeError):
                giri = 1
            try:
                nuovo_numero = int(numero_tappa_var.get())
            except (ValueError, TypeError):
                nuovo_numero = stages[idx].get('numero', idx + 1)
            
            if is_campionato:
                # Le prove non hanno un "numero" editabile: si riordinano da
                # sole cronologicamente subito dopo il salvataggio.
                stages[idx]['numero'] = stages[idx].get('numero', idx + 1)
            else:
                # Se il numero è cambiato, è necessario riordinare le tappe
                old_numero = stages[idx]['numero']
                if nuovo_numero != old_numero:
                    # Sposta la tappa nella lista
                    stage = stages.pop(idx)
                    stage['numero'] = nuovo_numero
                    # Inserisci nella posizione corretta (numero - 1)
                    insertion_pos = min(nuovo_numero - 1, len(stages))
                    stages.insert(insertion_pos, stage)
                    # Rinumera tutte le tappe per assicurare coerenza
                    for i, s in enumerate(stages):
                        s['numero'] = i + 1
                    selected_stage[0] = stages.index(stage)
                    idx = selected_stage[0]
                else:
                    stages[idx]['numero'] = nuovo_numero
            
            stages[idx]['nome']         = stage_entries['nome'].get().strip()
            stages[idx]['data']         = stage_entries['data'].get().strip()
            stages[idx]['distanza_km']  = km
            stages[idx]['dislivello_m'] = elev
            stages[idx]['velocita_media_kmh'] = vel
            stages[idx]['disciplina']   = stage_entries['disciplina'].get()
            stages[idx]['luogo']        = stage_entries['luogo'].get().strip()
            stages[idx]['giri']         = max(1, giri)
            stages[idx]['slug_tappa']   = slug_t_var.get()
            stages[idx]['genere']       = stage_entries['genere'].get().strip() or None
            stages[idx]['categoria']    = stage_entries['categoria'].get().strip() or None
            if is_campionato:
                stages[idx]['nome'] = prova_nome(stages[idx]['genere'], stages[idx]['categoria'], stages[idx]['disciplina'])
            
            if stages[idx]['disciplina'] == 'Tipo pista':
                stages[idx]['distanza_km'] = None
                stages[idx]['dislivello_m'] = None
            else:
                per_stage[0].giri = stages[idx]['giri']
                per_stage[0].leggi(stage_entries['distanza_km'].get(), stage_entries['dislivello_m'].get())
            stages[idx]['_base_km'] = per_stage[0].base['km']
            stages[idx]['_base_elev'] = per_stage[0].base['elev']
            
            if is_campionato:
                _resort_stages_by_date()
            _refresh_stages_list()
            return True

        tk.Button(detail_lf, text=("Applica modifiche prova" if is_campionato else "Applica modifiche tappa"), font=("Helvetica", 9, "bold"),
                  bg=ACCENT, fg="white", relief="flat", bd=0, cursor="hand2",
                  command=_save_current_stage).grid(row=14, column=0, columnspan=2,
                                                    sticky="ew", pady=(8, 0))

        # ── Helper: auto slug tappa/prova ────────────────────────────────────
        def _prova_slug_suffix(stage: dict) -> str:
            """Suffisso slug basato su genere+categoria+disciplina della prova
            (stesso schema delle gare singole, es. 'DELI', 'MU23'), niente numero."""
            genere     = stage.get('genere') or ''
            categoria  = stage.get('categoria') or ''
            disciplina = stage.get('disciplina') or ''
            parts = []
            cc = categoria_code(genere, categoria) if genere and categoria else ''
            if cc:
                parts.append(cc.lower())
            elif categoria:
                parts.append(slugify(categoria))
            disc_map = {
                'Strada': '', 'ITT': 'itt', 'TTT': 'ttt', 'Criterium': 'crit',
                'Tipo pista': 'pista', 'Mixed Relay': 'mixed-relay',
            }
            dc = disc_map.get(disciplina, slugify(disciplina) if disciplina else '')
            if dc:
                parts.append(dc)
            return '-'.join(parts)

        def _stage_auto_slug(stage: dict) -> str:
            base_slug = slug_var.get().strip()
            if is_campionato:
                suffix = _prova_slug_suffix(stage)
                candidate = f"{base_slug}-{suffix}" if suffix else (base_slug or 'prova')
                existing = {s.get('slug_tappa') for s in stages if s is not stage and s.get('slug_tappa')}
                final = candidate
                i = 2
                while final in existing:
                    final = f"{candidate}-{i}"
                    i += 1
                return final
            stage_num = stage.get('numero', 1)
            # Prova a inserire S{N} prima dell'anno (4 cifre)
            m = re.search(r'-(\d{4})-', base_slug)
            if m:
                pos = m.start()
                return base_slug[:pos] + f"-S{stage_num}" + base_slug[pos:]
            else:
                return base_slug + f"-S{stage_num}" if base_slug else f"tappa-S{stage_num}"

        def _refresh_stage_slugs():
            for s in stages:
                s['slug_tappa'] = _stage_auto_slug(s)
            _refresh_stages_list()

        # ── Helper: aggiorna listbox tappe ──────────────────────────────────
        def _refresh_stages_list():
            stage_listbox.delete(0, tk.END)
            for s in stages:
                if s.get('gpx_reference'):
                    gpx_mark = "R"
                elif s.get('gpx_points'):
                    gpx_mark = "OK"
                else:
                    gpx_mark = "--"
                cat_mark = ''
                if s.get('genere') or s.get('categoria'):
                    g_sym = '♀' if s.get('genere') == 'Femminile' else ('♂' if s.get('genere') == 'Maschile' else '')
                    cat_mark = f" [{s.get('categoria','') or ''}{g_sym}]"
                if is_campionato:
                    data_mark = (s.get('data') or '')[5:] if s.get('data') else '??-??'  # MM-GG
                    stage_listbox.insert(tk.END, f"{data_mark}  {s.get('nome','?')[:18]:<18} {gpx_mark}{cat_mark}")
                else:
                    stage_listbox.insert(tk.END, f"S{s['numero']:>2}: {s.get('nome','?')[:16]:<16} {gpx_mark}{cat_mark}")
            # Ri-seleziona
            if selected_stage[0] is not None and selected_stage[0] < len(stages):
                stage_listbox.selection_set(selected_stage[0])

        # ── Helper: carica dettagli tappa nel pannello ──────────────────────
        pannello_caricato = [None]    # campi della tappa com'erano appena mostrati

        def _load_stage_detail(idx: int):
            if idx is None or idx >= len(stages):
                return
            s = stages[idx]
            caricando[0] = True
            
            numero_tappa_var.set(int(s.get('numero', idx + 1)))
            stage_entries['nome'].set(s.get('nome', ''))
            stage_entries['data'].set(s.get('data', ''))
            stage_entries['distanza_km'].set(str(s.get('distanza_km', '') or ''))
            stage_entries['dislivello_m'].set(str(s.get('dislivello_m', '') or ''))
            stage_entries['velocita_media_kmh'].set(str(s.get('velocita_media_kmh', '') or ''))
            stage_entries['disciplina'].set(s.get('disciplina', 'Strada'))
            stage_entries['luogo'].set(s.get('luogo') or '')
            luogo_feedback_lbl.config(text="")   # resetta feedback geocoding
            stage_entries['giri'].set(int(s.get('giri', 1)))
            slug_t_var.set(s.get('slug_tappa') or _stage_auto_slug(s))
            stage_entries['genere'].set(s.get('genere') or '')
            stage_entries['categoria'].set(s.get('categoria') or '')
            if s.get('gpx_reference'):
                gpx_status_var.set(f"GPX di riferimento: {s.get('gpx_reference')}")
                gpx_status_lbl.config(fg="#2563eb")
            elif s.get('gpx_points'):
                gpx_status_var.set("GPX caricato")
                gpx_status_lbl.config(fg="#059669")
            else:
                gpx_status_var.set("Nessun GPX caricato")
                gpx_status_lbl.config(fg="#7a746b")
            
            giri = max(1, int(s.get('giri') or 1))
            pista = s.get('disciplina') == 'Tipo pista'
            if pista:
                stage_entries['distanza_km'].set('')
                stage_entries['dislivello_m'].set('')
            base = {}
            for chiave, campo in (('_base_km', 'distanza_km'), ('_base_elev', 'dislivello_m')):
                base[chiave] = s.get(chiave) or (s[campo] / giri if s.get(campo) else None)
            per_stage[0] = PerGiro(giri, base['_base_km'], base['_base_elev'],
                                   testo_km=stage_entries['distanza_km'].get(),
                                   testo_elev=stage_entries['dislivello_m'].get())
            era_pista_s[0] = pista
            caricando[0] = False
            pannello_caricato[0] = stato_campi(detail_lf)

        def _on_stage_select(event):
            sel = stage_listbox.curselection()
            if not sel:
                return
            new_idx = sel[0]
            if selected_stage[0] == new_idx:
                return
            if not _save_current_stage():  # salva la tappa precedente prima di cambiare
                stage_listbox.selection_clear(0, tk.END)
                stage_listbox.selection_set(selected_stage[0])
                return
            selected_stage[0] = new_idx
            _load_stage_detail(new_idx)
            # Ripristina la selezione corretta nel listbox (corretta dopo _refresh_stages_list)
            stage_listbox.selection_clear(0, tk.END)
            stage_listbox.selection_set(new_idx)

        stage_listbox.bind("<<ListboxSelect>>", _on_stage_select)

        # ── Aggiungi / Rimuovi tappa ─────────────────────────────────────────
        def _add_stage():
            if not _save_current_stage():  # salva quella attuale prima
                return
            num = len(stages) + 1
            new_s = {
                'numero':       num,
                'nome':         prova_nome(None, None, 'Strada') if is_campionato else f"Tappa {num}",
                'slug_tappa':   '',
                'data':         (race_entries['data_inizio'].get() or date.today().isoformat()) if is_campionato else race_entries['data_inizio'].get(),
                'disciplina':   'Strada',
                'giri':         1,
                'distanza_km':  None,
                'dislivello_m': None,
                'luogo':        None,
                'velocita_media_kmh': None,
                'gpx_points':   None,
                'gpx_reference': None,
                'genere':       None,
                'categoria':    None,
            }
            new_s['slug_tappa'] = _stage_auto_slug(new_s)
            stages.append(new_s)
            if is_campionato:
                stages.sort(key=lambda s: s.get('data') or '9999-99-99')
                for _i, _s in enumerate(stages):
                    _s['numero'] = _i + 1
            _refresh_stages_list()
            # Seleziona la nuova tappa (ritrova la posizione: dopo il riordino
            # per data non è detto sia l'ultima della lista)
            new_idx = stages.index(new_s)
            stage_listbox.selection_clear(0, tk.END)
            stage_listbox.selection_set(new_idx)
            selected_stage[0] = new_idx
            _load_stage_detail(new_idx)

        def _remove_stage():
            idx = selected_stage[0]
            if idx is None:
                messagebox.showwarning("Attenzione", "Seleziona una tappa da rimuovere", parent=win)
                return
            ok = messagebox.askyesno("Conferma", f"Rimuovere '{stages[idx].get('nome', '')}'?", parent=win)
            if not ok:
                return
            stages.pop(idx)
            for i, s in enumerate(stages):
                s['numero'] = i + 1
                s['slug_tappa'] = _stage_auto_slug(s)
            selected_stage[0] = None
            _refresh_stages_list()
            # svuota dettaglio
            for k in ['nome', 'data', 'distanza_km', 'dislivello_m']:
                stage_entries[k].set('')
            gpx_status_var.set("Nessun GPX caricato")

        # Popola inizialmente
        _refresh_stages_list()
        if stages:
            stage_listbox.selection_set(0)
            selected_stage[0] = 0
            _load_stage_detail(0)

        if is_new:
            _auto_slug()

        # ── Bottoni finali ───────────────────────────────────────────────────
        btn_frame = tk.Frame(scroll_frame, bg=BG, padx=14, pady=10)
        btn_frame.pack(fill="x")

        def _save_all():
            if not _save_current_stage():  # assicura che l'ultima tappa sia salvata
                return

            titolo      = race_entries['titolo'].get().strip()
            race_series = race_entries['race_series'].get().strip()
            race_slug   = race_entries['slug'].get().strip()
            livello     = race_entries.get('livello').get() if is_campionato else None

            if not titolo:
                messagebox.showerror("Errore", "Titolo obbligatorio", parent=win); return
            if not race_slug:
                messagebox.showerror("Errore", "Slug obbligatorio", parent=win); return
            if not stages:
                messagebox.showerror("Errore", f"Aggiungi almeno una {'prova' if is_campionato else 'tappa'}", parent=win); return

            if is_campionato:
                for s in stages:
                    if not s.get('data'):
                        messagebox.showerror("Errore", f"Prova {s['numero']} ({s.get('nome','')}): data obbligatoria", parent=win)
                        return
                    if not s.get('categoria'):
                        messagebox.showerror("Errore", f"Prova {s['numero']} ({s.get('nome','')}): categoria obbligatoria", parent=win)
                        return
                    # Il genere non è richiesto per le prove miste (es. Mixed Relay)
                    if s.get('disciplina') != 'Mixed Relay' and not s.get('genere'):
                        messagebox.showerror(
                            "Errore",
                            f"Prova {s['numero']} ({s.get('nome','')}): genere obbligatorio (tranne per Mixed Relay)",
                            parent=win
                        )
                        return
            else:
                data_inizio = race_entries['data_inizio'].get().strip()
                data_fine   = race_entries['data_fine'].get().strip()
                cats        = [c for c in CATEGORIE if cat_vars[c].get()]
                if not data_inizio:
                    messagebox.showerror("Errore", "Data inizio obbligatoria", parent=win); return
                if data_fine and data_fine < data_inizio:
                    messagebox.showerror("Errore", "La data di fine non può essere precedente alla data di inizio", parent=win); return
                if not cats:
                    messagebox.showerror("Errore", "Seleziona almeno una categoria", parent=win); return
                for s in stages:
                    if not s.get('nome'):
                        messagebox.showerror("Errore", f"Tappa {s['numero']}: nome obbligatorio", parent=win)
                        return

            if is_new:
                _auto_slug()            # l'anno del campionato viene dalle date delle prove
                _refresh_stage_slugs()
                race_slug = race_entries['slug'].get().strip()

            date_inserite = [s['data'] for s in stages if s.get('data')]
            if not is_campionato:
                date_inserite += [v for v in (race_entries['data_inizio'].get().strip(),
                                              race_entries['data_fine'].get().strip()) if v]
            for testo in date_inserite:
                if not validate_date_string(testo):
                    messagebox.showerror("Errore", f"Data non valida: {testo} (formato AAAA-MM-GG)", parent=win); return

            # Nessuno slug deve sovrascrivere una gara di qualcun altro
            prima = original_slug if not is_new else None
            proprie = set() if is_new else {t.get('slug') for t in data.get('tappe', [])}
            motivo = slug_occupato(race_slug, prima)
            visti = {race_slug}
            for s in stages:
                slug_t = s['slug_tappa']
                if motivo:
                    break
                motivo = (f"Due {'prove' if is_campionato else 'tappe'} hanno lo slug '{slug_t}'"
                          if slug_t in visti else slug_occupato(slug_t, propri=proprie))
                visti.add(slug_t)
            if motivo:
                messagebox.showerror("Errore", motivo, parent=win); return

            if is_campionato:
                # Nessun range di date unico: la data "principale" (usata per
                # l'ordinamento cronologico nell'archivio) è la più vicina tra
                # quelle delle prove.
                date_prove = sorted(s.get('data') for s in stages if s.get('data'))
                paese_sel = race_entries['paese'].get()
                paese_codice = PAESI_BANDIERA.get(paese_sel)
                main = {
                    'titolo':       titolo,
                    'race_series':  race_series or slugify(titolo),
                    'data':         date_prove[0] if date_prove else date.today().isoformat(),
                    'genere':       None,
                    'categoria':    [],
                    'luogo':        race_entries['luogo'].get().strip() or None,
                    'paese':        paese_codice,
                }
            else:
                data_inizio = race_entries['data_inizio'].get().strip()
                data_fine   = race_entries['data_fine'].get().strip()
                luogo       = race_entries['luogo'].get().strip()
                genere      = race_entries['genere'].get()
                cats        = [c for c in CATEGORIE if cat_vars[c].get()]
                main = {
                    'titolo':       titolo,
                    'race_series':  race_series or slugify(titolo),
                    'data':         data_inizio,   # backward compat per index/filtri
                    'data_inizio':  data_inizio,
                    'data_fine':    data_fine or None,
                    'genere':       genere,
                    'categoria':    cats,
                    'luogo':        luogo or None,
                }
                # Aggiungi WT se selezionato (non applicabile ai campionati)
                if race_entries['wt'].get():
                    main['wt'] = True

            save_stage_race(
                race_slug, main, stages,
                tipo='campionato' if is_campionato else 'corsa_a_tappe',
                livello=livello,
                originale=None if is_new else original_slug,
            )

            messagebox.showinfo("Salvato", "Corsa a tappe salvata con successo!", parent=win)
            win.destroy()
            self.refresh_list()

        tk.Button(btn_frame, text=("💾 Salva campionato" if is_campionato else "💾 Salva corsa a tappe"), font=("Helvetica", 10, "bold"),
                  bg="#059669", fg="white", padx=14, pady=8, relief="flat", bd=0,
                  cursor="hand2", command=_save_all).pack(side="left", padx=(0, 8))
        tk.Button(btn_frame, text="Annulla", font=("Helvetica", 10),
                  bg="#d1d5db", fg=FG, padx=14, pady=8, relief="flat", bd=0,
                  cursor="hand2", command=lambda: chiudi_modulo(win)).pack(side="left")

        def firma_tappa(s):
            def testo(v):
                if v is None or v == '':
                    return ''
                return str(float(v)) if isinstance(v, (int, float)) else str(v)
            return (tuple(testo(s.get(k)) for k in (
                        'numero', 'nome', 'data', 'disciplina', 'distanza_km', 'dislivello_m',
                        'velocita_media_kmh', 'luogo', 'slug_tappa', 'genere', 'categoria', 'gpx_reference'))
                    + (testo(s.get('giri') or 1), len(s.get('gpx_points') or []), bool(s.get('_gpx_rimosso'))))

        def stato():
            return stato_campi(win, salta=(detail_lf,)), tuple(firma_tappa(s) for s in stages)

        iniziale = stato()
        win.modificato = lambda: (stato() != iniziale or (
            selected_stage[0] is not None and stato_campi(detail_lf) != pannello_caricato[0]))
        win.protocol("WM_DELETE_WINDOW", lambda: chiudi_modulo(win))

        # Dimensione finestra
        win.update_idletasks()
        win.minsize(720, 800)
        win.geometry("750x900")

    def edit_race(self):
        """Modifica metadati della gara selezionata"""
        idx = self.race_listbox.curselection()
        if not idx:
            messagebox.showwarning("Attenzione", "Seleziona una gara prima")
            return
        
        # Usa il mapping per trovare lo slug dalla posizione nel listbox
        slug = self.listbox_index_map.get(idx[0])
        if not slug:
            messagebox.showwarning("Attenzione", "Gara non trovata")
            return
        
        # Carica i dati
        data = None
        for s, d in self.filtered_races:
            if s == slug:
                data = d
                break
        
        # Se non trovato nella cache, potrebbe essere una tappa -> carica dal JSON
        if not data:
            tappa_json_path = GARE_DIR / f"{slug}.json"
            if tappa_json_path.exists():
                try:
                    data = json.loads(tappa_json_path.read_text(encoding='utf-8'))
                except Exception:
                    messagebox.showerror("Errore", "Impossibile caricare i dati della tappa")
                    return
            else:
                messagebox.showwarning("Attenzione", "Gara non trovata")
                return
        
        # Se è una tappa, carica la corsa a tappe principale
        if data.get('tipo') == 'tappa':
            stage_race_slug = data.get('corsa_a_tappe_slug')
            if stage_race_slug:
                stage_race_path = GARE_DIR / f"{stage_race_slug}.json"
                if stage_race_path.exists():
                    try:
                        stage_race_data = json.loads(stage_race_path.read_text(encoding='utf-8'))
                        self.open_stage_race_form(initial_data=stage_race_data.copy(), is_new=False)
                        return
                    except Exception as e:
                        messagebox.showerror("Errore", f"Impossibile caricare la corsa a tappe: {e}")
                        return
            messagebox.showwarning("Attenzione", "Corsa a tappe principale non trovata")
            return
        elif data.get('tipo') in ('corsa_a_tappe', 'campionato'):
            self.open_stage_race_form(initial_data=data.copy(), is_new=False)
        else:
            self.open_add_race_form(data.copy(), is_new=False, original_slug=slug)

    def duplicate_race(self):
        """Crea una nuova edizione duplicando la gara selezionata."""
        idx = self.race_listbox.curselection()
        if not idx:
            messagebox.showwarning("Attenzione", "Seleziona una gara prima")
            return

        slug = self.listbox_index_map.get(idx[0])
        if not slug:
            messagebox.showwarning("Attenzione", "Gara non trovata")
            return

        data = None
        for s, d in self.filtered_races:
            if s == slug:
                data = d
                break

        if not data:
            tappa_json_path = GARE_DIR / f"{slug}.json"
            if tappa_json_path.exists():
                try:
                    data = json.loads(tappa_json_path.read_text(encoding='utf-8'))
                except Exception:
                    messagebox.showerror("Errore", "Impossibile caricare i dati della tappa")
                    return
            else:
                messagebox.showwarning("Attenzione", "Gara non trovata")
                return

        if data.get('tipo') == 'tappa':
            stage_race_slug = data.get('corsa_a_tappe_slug')
            if stage_race_slug:
                stage_race_path = GARE_DIR / f"{stage_race_slug}.json"
                if stage_race_path.exists():
                    try:
                        data = json.loads(stage_race_path.read_text(encoding='utf-8'))
                    except Exception as e:
                        messagebox.showerror("Errore", f"Impossibile caricare la corsa a tappe: {e}")
                        return
            if not data or data.get('tipo') not in ('corsa_a_tappe', 'campionato'):
                messagebox.showwarning("Attenzione", "Corsa a tappe/campionato principale non trovato")
                return

        # Copia profonda per non alterare la cache
        new_data = json.loads(json.dumps(data))
        new_data.pop('slug', None)

        if new_data.get('tipo') in ('corsa_a_tappe', 'campionato'):
            if new_data.get('data_inizio'):
                new_data['data_inizio'] = bump_date_year(new_data.get('data_inizio'))
            if new_data.get('data_fine'):
                new_data['data_fine'] = bump_date_year(new_data.get('data_fine'))
            if new_data.get('data'):
                new_data['data'] = bump_date_year(new_data.get('data'))
            if new_data.get('tappe'):
                for t in new_data['tappe']:
                    if t.get('data'):
                        t['data'] = bump_date_year(t.get('data'))
            new_data['_duplicate_from'] = True
            self.open_stage_race_form(initial_data=new_data, is_new=True)
        else:
            if new_data.get('data'):
                new_data['data'] = bump_date_year(new_data.get('data'))
            if not new_data.get('gpx_reference'):
                sorgente = resolve_gpx_slug(slug)
                if sorgente:
                    new_data['gpx_reference'] = sorgente
            self.open_add_race_form(new_data, is_new=True)
    
    
    def delete_race(self):
        """Elimina race"""
        idx = self.race_listbox.curselection()
        if not idx:
            messagebox.showwarning("Attenzione", "Seleziona una gara prima")
            return
        
        # Usa il mapping per trovare lo slug dalla posizione nel listbox
        slug = self.listbox_index_map.get(idx[0])
        if not slug:
            messagebox.showwarning("Attenzione", "Gara non trovata")
            return
        
        # Carica i dati
        data = None
        for s, d in self.filtered_races:
            if s == slug:
                data = d
                break
        
        # Se non trovato, carica dal JSON se è una tappa
        if not data:
            tappa_json_path = GARE_DIR / f"{slug}.json"
            if tappa_json_path.exists():
                try:
                    data = json.loads(tappa_json_path.read_text(encoding='utf-8'))
                except Exception:
                    messagebox.showerror("Errore", "Impossibile caricare i dati della tappa")
                    return
        
        if not data:
            messagebox.showwarning("Attenzione", "Gara non trovata")
            return
        
        title = data.get("titolo", slug)
        tipo  = data.get('tipo', '')
        
        if tipo in ('corsa_a_tappe', 'campionato'):
            n = data.get('n_tappe', 0)
            elemento = 'prove' if tipo == 'campionato' else 'tappe'
            ok = messagebox.askyesno(
                "Conferma",
                f"Eliminare '{title}' e TUTTE le sue {n} {elemento}?\nQuesta azione è irreversibile."
            )
            if ok:
                delete_stage_race(slug, data.get('tappe', []))
                messagebox.showinfo("Eliminato", f"{'Campionato' if tipo == 'campionato' else 'Corsa a tappe'} e tutte le {elemento} rimosse dal database")
                self.refresh_list()
        elif tipo == 'tappa':
            ok = messagebox.askyesno("Conferma", f"Eliminare '{title}' dalla sua corsa?\nQuesta azione è irreversibile.")
            if ok:
                try:
                    elimina_tappa(slug)
                except ValueError as exc:
                    messagebox.showerror("Errore", str(exc))
                    return
                messagebox.showinfo("Eliminato", "Tappa rimossa")
                self.refresh_list()
        else:
            ok = messagebox.askyesno("Conferma", f"Eliminare '{title}'?\nQuesta azione è irreversibile.")
            if ok:
                delete_race(slug)
                messagebox.showinfo("Eliminato", "Gara rimossa dal database")
                self.refresh_list()
    
    def open_preview(self):
        """Avvia `npm run dev` (se non già in esecuzione) e apre il browser sulla preview."""
        # Se il server è già attivo, riapri solo il browser
        if self._preview_proc is not None and self._preview_proc.poll() is None:
            webbrowser.open(self._preview_url)
            messagebox.showinfo(
                "Anteprima",
                f"Server di sviluppo già in esecuzione.\nApro {self._preview_url}"
            )
            return

        package_json = ARCHIVIO_DIR / "package.json"
        if not package_json.exists():
            messagebox.showerror(
                "Errore",
                f"package.json non trovato in:\n{ARCHIVIO_DIR}\n\n"
                "Assicurati di avviare gestisci_gare.py dalla root del progetto."
            )
            return

        # Controlla se la porta tipica è già in ascolto (server avviato fuori dalla GUI)
        if any(self._port_in_use(port) for port in (4321, 5173, 3000, 4173, 8080)):
            for port in (4321, 5173, 3000, 4173, 8080):
                if self._port_in_use(port):
                    self._preview_url = f"http://localhost:{port}"
                    break
            webbrowser.open(self._preview_url)
            messagebox.showinfo(
                "Anteprima",
                f"Sembra già attivo un server su {self._preview_url}.\nApro il browser."
            )
            return

        def _reader(proc):
            """Legge stdout di npm e cerca l'URL locale (Vite/Next/Astro...)."""
            url_re = re.compile(
                r"https?://(?:localhost|127\.0\.0\.1):\d+[^\s]*",
                re.IGNORECASE,
            )
            opened = False
            try:
                for line in iter(proc.stdout.readline, ""):
                    if not line:
                        break
                    line = line.rstrip()
                    logger.info("[npm] %s", line)
                    m = url_re.search(line)
                    if m and not opened:
                        url = m.group(0).rstrip("/")
                        if "localhost" in url or "127.0.0.1" in url:
                            self._preview_url = url
                            self.root.after(0, lambda u=url: webbrowser.open(u))
                            opened = True
            except Exception as exc:
                logger.warning("open_preview reader: %s", exc)
            finally:
                try:
                    proc.stdout.close()
                except Exception:
                    pass

        try:
            env = os.environ.copy()
            env["BROWSER"] = "none"  # evita che Vite apra un secondo tab
            npm_command = shutil.which("npm.cmd" if os.name == "nt" else "npm")
            if not npm_command:
                raise FileNotFoundError("npm.cmd" if os.name == "nt" else "npm")
            self._preview_proc = subprocess.Popen(
                [npm_command, "run", "dev"],
                cwd=str(ARCHIVIO_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
                start_new_session=True,
            )
        except FileNotFoundError:
            messagebox.showerror(
                "Errore",
                "npm non trovato.\nInstalla Node.js / npm e riprova."
            )
            self._preview_proc = None
            return
        except Exception as e:
            messagebox.showerror("Errore", f"Impossibile avviare npm run dev:\n{e}")
            self._preview_proc = None
            return

        threading.Thread(
            target=_reader, args=(self._preview_proc,), daemon=True
        ).start()

        # Fallback: dopo qualche secondo apri comunque la URL tipica Vite
        def _fallback_open():
            if self._preview_proc is not None and self._preview_proc.poll() is None:
                webbrowser.open(self._preview_url)

        self.root.after(3500, _fallback_open)
        messagebox.showinfo(
            "Anteprima",
            "Avvio di `npm run dev` in corso…\n"
            "Il browser si aprirà appena il server sarà pronto\n"
            f"(di solito {self._preview_url})."
        )

    @staticmethod
    def _port_in_use(port: int) -> bool:
        """True se qualcosa è in ascolto su localhost:port."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            try:
                return s.connect_ex(("127.0.0.1", port)) == 0
            except OSError:
                return False

    def stop_preview(self):
        """Ferma il server di sviluppo avviato dalla GUI (se attivo)."""
        proc = self._preview_proc
        if proc is None or proc.poll() is not None:
            self._preview_proc = None
            return
        try:
            if os.name == 'nt':     # npm avvia Node come figlio: si chiude tutto l'albero
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True, check=True)
            else:
                os.killpg(os.getpgid(proc.pid), 15)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
        self._preview_proc = None

    def push_changes(self):
        """Controlla i dati, poi esegue git push automatico"""
        errori, avvisi = controlla(ARCHIVIO_DIR)
        if errori or avvisi:
            print(riassunto(errori, avvisi))
            domanda = (f"{len(errori)} errori, {len(avvisi)} avvisi\n\n"
                       f"{riassunto(errori, avvisi, 15)}\n\nFare comunque il push?")
            if not messagebox.askyesno("Controllo dati", domanda, default='no' if errori else 'yes',
                                       icon='warning'):
                return
        files = modifiche_git()
        if files is None:
            messagebox.showerror("Errore Git", "Non riesco a leggere lo stato della repo (git è installato?).")
        elif files:
            self._scegli_cosa_pubblicare(files)
        else:
            self._esegui_push([])       # niente di nuovo: partono i commit rimasti

    def _scegli_cosa_pubblicare(self, files: dict):
        """Mostra i file che finiranno online prima di fare commit e push."""
        gare = [f for f in files if solo_gare(f)]
        altri = [f for f in files if not solo_gare(f)]
        win = tk.Toplevel(self.root)
        win.title("Cosa pubblicare")
        win.geometry("760x520")
        win.configure(bg=BG)
        win.transient(self.root)
        win.grab_set()

        VERDE, VIOLA = "#059669", "#4f46e5"      # stessi colori dei due pulsanti
        STATI = {                                 # simbolo, testo, sfondo riga
            'nuovo':      ("+", "#047857", "#ecfdf5"),
            'modificato': ("●", "#b45309", "#fffbeb"),
            'eliminato':  ("✕", "#b91c1c", "#fef2f2"),
        }

        testata = tk.Frame(win, bg=BG)
        testata.pack(fill="x", padx=12, pady=(12, 6))
        for testo, numero, colore in (("Gare", len(gare), VERDE), ("Altri file", len(altri), VIOLA)):
            tk.Label(testata, text=f"{testo}: {numero}", font=("Helvetica", 11, "bold"),
                     bg=colore, fg="white", padx=12, pady=5).pack(side="left", padx=(0, 8))
        for nome, (simbolo, colore, _) in reversed(list(STATI.items())):
            tk.Label(testata, text=f"{simbolo} {nome}", font=("Helvetica", 9, "bold"),
                     bg=BG, fg=colore).pack(side="right", padx=(8, 0))

        bottoni = tk.Frame(win, bg=BG)
        bottoni.pack(side="bottom", fill="x", padx=12, pady=12)
        riquadro = tk.Frame(win, bg="white", relief="solid", bd=1)
        riquadro.pack(fill="both", expand=True, padx=12)
        barra = tk.Scrollbar(riquadro)
        barra.pack(side="right", fill="y")
        elenco = tk.Listbox(riquadro, font=("Consolas", 10), bg="white", bd=0, highlightthickness=0,
                            activestyle="none", yscrollcommand=barra.set)
        elenco.pack(side="left", fill="both", expand=True)
        barra.config(command=elenco.yview)

        def riga(testo, colore, sfondo):
            elenco.insert(tk.END, testo)
            elenco.itemconfig(tk.END, fg=colore, bg=sfondo,
                              selectforeground=colore, selectbackground=sfondo)

        for titolo, gruppo, colore in (("ALTRI FILE", altri, VIOLA), ("GARE", gare, VERDE)):
            if gruppo:
                riga(f"  {titolo}", "white", colore)
                for f in gruppo:
                    simbolo, testo_colore, sfondo = STATI[files[f]]
                    riga(f"  {simbolo}  {f}", testo_colore, sfondo)

        def pubblica(scelti):
            win.destroy()
            self._esegui_push(scelti)

        def bottone(testo, comando, colore, lato="left"):
            tk.Button(bottoni, text=testo, bg=colore, fg="white" if colore != "#d1d5db" else FG,
                      relief="flat", bd=0, padx=14, pady=7, cursor="hand2",
                      command=comando).pack(side=lato, padx=(0, 8))

        if gare:
            bottone("Pubblica solo le gare", lambda: pubblica(gare), "#059669")
        if altri:
            bottone("Pubblica tutto", lambda: pubblica(list(files)), "#4f46e5")
        bottone("Annulla", win.destroy, "#d1d5db", "right")

    def _esegui_push(self, files: list):
        self.push_button.config(state="disabled", text="⏳ Push in corso…")

        def fine(esito):
            self.push_button.config(state="normal", text="📤 Push")
            success, msg = esito or (False, "❌ Push interrotto: vedi la console.")
            if success:
                messagebox.showinfo("Git Push", msg)
            else:
                messagebox.showerror("Errore Git", msg)

        in_background(self.root, lambda: git_push_changes(files=files), fine)


if __name__ == "__main__":
    root = tk.Tk()
    app = RaceManagerApp(root)

    def _on_close():
        for w in list(root.winfo_children()):
            if isinstance(w, tk.Toplevel) and hasattr(w, 'modificato') and not chiudi_modulo(w):
                return
        app.stop_preview()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _on_close)
    root.mainloop()
