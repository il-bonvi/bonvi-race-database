"""Elenco delle tappe/prove: aggiungi, togli, ordina, slug.

Parte di FormTappe (vedi __init__.py): lo stato sta in self.
"""
import re
import tkinter as tk
from datetime import date
from tkinter import messagebox

from race_utils import categoria_code, prova_nome, slugify
from ui_comune import BG, FG


class ElencoTappe:

    def _costruisci_elenco(self):
        # ── Sezione 2: Tappe ───────────────────────────────────────────────
        stages_outer = tk.LabelFrame(self.scroll_frame, text=("Prove" if self.is_campionato else "Tappe"),
                                     bg=BG, fg=FG, font=("Helvetica", 10, "bold"),
                                     padx=10, pady=8)

        stages_outer.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        # Lista a sinistra + dettaglio a destra
        self.stages_pane = tk.Frame(stages_outer, bg=BG)

        self.stages_pane.pack(fill="both", expand=True)

        left_pane = tk.Frame(self.stages_pane, bg=BG, width=220)

        left_pane.pack(side="left", fill="y", padx=(0, 8))

        left_pane.pack_propagate(False)

        lf = tk.Frame(left_pane, bg="white", relief="solid", bd=1)

        lf.pack(fill="both", expand=True)

        s_scroll = tk.Scrollbar(lf)

        s_scroll.pack(side="right", fill="y")

        self.stage_listbox = tk.Listbox(lf, yscrollcommand=s_scroll.set, bg="white",
                                   selectmode="single", font=("Courier", 9), bd=0, width=22, height=10)

        self.stage_listbox.pack(side="left", fill="both", expand=True)

        s_scroll.config(command=self.stage_listbox.yview)

        btns_l = tk.Frame(left_pane, bg=BG)

        btns_l.pack(fill="x", pady=(6, 0))

        tk.Button(btns_l, text=("+ Aggiungi Prova" if self.is_campionato else "+ Aggiungi Tappa"), font=("Helvetica", 8), bg="#059669",
                  fg="white", relief="flat", bd=0, cursor="hand2",
                  command=lambda: self._add_stage()).pack(fill="x", pady=(0, 3))

        tk.Button(btns_l, text=("− Rimuovi Prova" if self.is_campionato else "− Rimuovi Tappa"), font=("Helvetica", 8), bg="#dc2626",
                  fg="white", relief="flat", bd=0, cursor="hand2",
                  command=lambda: self._remove_stage()).pack(fill="x")

    def _popola(self):
        # Popola inizialmente
        self._refresh_stages_list()

        if self.stages:
            self.stage_listbox.selection_set(0)
            self.selected_stage[0] = 0
            self._load_stage_detail(0)

        if self.is_new:
            self._auto_slug()

    # Bottone salva tappa (applica al dict stages)
    def _resort_stages_by_date(self):
        """Riordina le prove di un campionato cronologicamente (per data) e
        aggiorna selected_stage[0] in modo che il pannello di dettaglio
        continui a mostrare la prova che era selezionata."""
        idx = self.selected_stage[0]
        current = self.stages[idx] if idx is not None and idx < len(self.stages) else None
        self.stages.sort(key=lambda s: s.get('data') or '9999-99-99')
        for i, s in enumerate(self.stages):
            s['numero'] = i + 1
        if current is not None:
            self.selected_stage[0] = self.stages.index(current)

    # ── Helper: auto slug tappa/prova ────────────────────────────────────
    def _prova_slug_suffix(self, stage: dict) -> str:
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

    def _stage_auto_slug(self, stage: dict) -> str:
        base_slug = self.slug_var.get().strip()
        if self.is_campionato:
            suffix = self._prova_slug_suffix(stage)
            candidate = f"{base_slug}-{suffix}" if suffix else (base_slug or 'prova')
            existing = {s.get('slug_tappa') for s in self.stages if s is not stage and s.get('slug_tappa')}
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

    def _refresh_stage_slugs(self):
        for s in self.stages:
            s['slug_tappa'] = self._stage_auto_slug(s)
        self._refresh_stages_list()

    # ── Helper: aggiorna listbox tappe ──────────────────────────────────
    def _refresh_stages_list(self):
        self.stage_listbox.delete(0, tk.END)
        for s in self.stages:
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
            if self.is_campionato:
                data_mark = (s.get('data') or '')[5:] if s.get('data') else '??-??'  # MM-GG
                self.stage_listbox.insert(tk.END, f"{data_mark}  {s.get('nome','?')[:18]:<18} {gpx_mark}{cat_mark}")
            else:
                self.stage_listbox.insert(tk.END, f"S{s['numero']:>2}: {s.get('nome','?')[:16]:<16} {gpx_mark}{cat_mark}")
        # Ri-seleziona
        if self.selected_stage[0] is not None and self.selected_stage[0] < len(self.stages):
            self.stage_listbox.selection_set(self.selected_stage[0])

    def _on_stage_select(self, event):
        sel = self.stage_listbox.curselection()
        if not sel:
            return
        new_idx = sel[0]
        if self.selected_stage[0] == new_idx:
            return
        if not self._save_current_stage():  # salva la tappa precedente prima di cambiare
            self.stage_listbox.selection_clear(0, tk.END)
            self.stage_listbox.selection_set(self.selected_stage[0])
            return
        self.selected_stage[0] = new_idx
        self._load_stage_detail(new_idx)
        # Ripristina la selezione corretta nel listbox (corretta dopo _refresh_stages_list)
        self.stage_listbox.selection_clear(0, tk.END)
        self.stage_listbox.selection_set(new_idx)

    # ── Aggiungi / Rimuovi tappa ─────────────────────────────────────────
    def _add_stage(self):
        if not self._save_current_stage():  # salva quella attuale prima
            return
        num = len(self.stages) + 1
        new_s = {
            'numero':       num,
            'nome':         prova_nome(None, None, 'Strada') if self.is_campionato else f"Tappa {num}",
            'slug_tappa':   '',
            'data':         (self.race_entries['data_inizio'].get() or date.today().isoformat()) if self.is_campionato else self.race_entries['data_inizio'].get(),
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
        new_s['slug_tappa'] = self._stage_auto_slug(new_s)
        self.stages.append(new_s)
        if self.is_campionato:
            self.stages.sort(key=lambda s: s.get('data') or '9999-99-99')
            for _i, _s in enumerate(self.stages):
                _s['numero'] = _i + 1
        self._refresh_stages_list()
        # Seleziona la nuova tappa (ritrova la posizione: dopo il riordino
        # per data non è detto sia l'ultima della lista)
        new_idx = self.stages.index(new_s)
        self.stage_listbox.selection_clear(0, tk.END)
        self.stage_listbox.selection_set(new_idx)
        self.selected_stage[0] = new_idx
        self._load_stage_detail(new_idx)

    def _remove_stage(self):
        idx = self.selected_stage[0]
        if idx is None:
            messagebox.showwarning("Attenzione", "Seleziona una tappa da rimuovere", parent=self.win)
            return
        ok = messagebox.askyesno("Conferma", f"Rimuovere '{self.stages[idx].get('nome', '')}'?", parent=self.win)
        if not ok:
            return
        self.stages.pop(idx)
        for i, s in enumerate(self.stages):
            s['numero'] = i + 1
            s['slug_tappa'] = self._stage_auto_slug(s)
        self.selected_stage[0] = None
        self._refresh_stages_list()
        # svuota dettaglio
        for k in ['nome', 'data', 'distanza_km', 'dislivello_m']:
            self.stage_entries[k].set('')
        self.gpx_status_var.set("Nessun GPX caricato")
