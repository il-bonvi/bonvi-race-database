"""Percorso della tappa: carica, rimuovi, richiama da un'altra gara, luogo.

Parte di FormTappe (vedi __init__.py): lo stato sta in self.
"""
import logging
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox

from archivio import GARE_DIR, GPX_DIR, get_reference_info, punto_arrivo, resolve_gpx_slug
from race_utils import parse_gpx, reverse_geocode
from ui_comune import ACCENT, BG, FG, in_background

logger = logging.getLogger(__name__)


class GpxTappa:

    def _load_gpx_for_stage(self):
        idx = self.selected_stage[0]
        if idx is None:
            messagebox.showwarning("Attenzione", "Seleziona una tappa prima", parent=self.win)
            return
        gpx_path = filedialog.askopenfilename(
            title="Seleziona GPX per la tappa",
            filetypes=[("GPX files", "*.gpx"), ("All files", "*.*")],
            parent=self.win
        )
        if not gpx_path:
            return
        gpx_data = parse_gpx(Path(gpx_path))
        if not gpx_data.get('gpx_points'):
            messagebox.showwarning("Attenzione", "Il file GPX non contiene dati validi", parent=self.win)
            return
        self.stages[idx]['gpx_points'] = gpx_data['gpx_points']
        self.stages[idx]['gpx_reference'] = None
        self.stages[idx].pop('_gpx_rimosso', None)
        self.stages[idx]['_base_km']   = gpx_data.get('distanza_km')
        self.stages[idx]['_base_elev'] = gpx_data.get('dislivello_m')
        self.per_stage[0].base = {'km': gpx_data.get('distanza_km'), 'elev': gpx_data.get('dislivello_m')}
        # Se è Tipo pista i totali non si conteggiano
        if self.stage_entries['disciplina'].get() != 'Tipo pista':
            try:
                giri = max(1, int(self.stage_entries['giri'].get()))
            except (ValueError, tk.TclError):
                giri = 1
            self._scrivi_totali_stage(giri)
        
        self.gpx_status_var.set("GPX caricato")
        self.gpx_status_lbl.config(fg="#059669")
        messagebox.showinfo("Successo", "GPX caricato per la tappa!", parent=self.win)

    def _clear_gpx_for_stage(self):
        idx = self.selected_stage[0]
        if idx is None:
            return
        self.stages[idx]['gpx_points'] = None
        self.stages[idx]['gpx_reference'] = None
        self.stages[idx]['_gpx_rimosso'] = True
        self.stages[idx].pop('_base_km',   None)
        self.stages[idx].pop('_base_elev', None)
        self.gpx_status_var.set("Nessun GPX caricato")
        self.gpx_status_lbl.config(fg="#7a746b")
        self._refresh_stages_list()

    def _set_gpx_reference_for_stage(self):
        """Apre una finestra per scegliere un GPX già presente nel database."""
        idx = self.selected_stage[0]
        if idx is None:
            messagebox.showwarning("Attenzione", "Seleziona una tappa prima", parent=self.win)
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
                parent=self.win,
            )
            return

        # Finestra di selezione
        ref_win = tk.Toplevel(self.win)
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
            self.stages[idx]['gpx_reference'] = chosen_slug
            self.stages[idx]['gpx_points']    = None
            self.stages[idx]['giri']          = ref_info['giri']
            self.stages[idx]['_base_km']      = ref_info['_base_km']
            self.stages[idx]['_base_elev']    = ref_info['_base_elev']
            if ref_info.get('luogo'):     # il luogo si richiama insieme al GPX
                self.stages[idx]['luogo'] = ref_info['luogo']
                self.luogo_stage_var.set(ref_info['luogo'])
            self.stages[idx].pop('_gpx_rimosso', None)
            self.per_stage[0].base = {'km': ref_info['_base_km'], 'elev': ref_info['_base_elev']}
            self.per_stage[0].giri = ref_info['giri']
            self.caricando[0] = True
            self.stage_entries['giri'].set(ref_info['giri'])
            self.caricando[0] = False
            if self.stage_entries['disciplina'].get() == 'Tipo pista':
                self.stage_entries['distanza_km'].set('')
                self.stage_entries['dislivello_m'].set('')
            else:
                self._scrivi_totali_stage(ref_info['giri'])
            self.gpx_status_var.set(f"GPX di riferimento: {chosen_slug}")
            self.gpx_status_lbl.config(fg="#2563eb")
            self._refresh_stages_list()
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

    def _cerca_luogo_tappa(self):
        """Pulsante 🔍: legge il luogo dall'arrivo del percorso della tappa."""
        idx = self.selected_stage[0]
        if idx is None:
            return
        tappa = self.stages[idx]
        salvato = None if tappa.get('_gpx_rimosso') else (tappa.get('_slug_originale') or tappa.get('slug_tappa'))
        punto = punto_arrivo(tappa.get('gpx_points'), tappa.get('gpx_reference'), salvato)
        if not punto:
            messagebox.showwarning("Attenzione", "Carica prima un GPX per questa tappa.", parent=self.win)
            return
        self.luogo_feedback_lbl.config(text="⏳ Ricerca in corso…", fg="#7a746b")

        def mostra(luogo):
            if luogo:
                tappa['luogo'] = luogo
                i_ora = self.selected_stage[0]
                if i_ora is not None and self.stages[i_ora] is tappa:
                    self.luogo_stage_var.set(luogo)
                self.luogo_feedback_lbl.config(text=f"✓ {luogo}", fg="#059669")
            else:
                self.luogo_feedback_lbl.config(text="✗ Nessun luogo trovato", fg="#dc2626")
            self.win.after(3000, lambda: self.luogo_feedback_lbl.config(text=""))

        in_background(self.win, lambda: reverse_geocode(*punto), mostra)
