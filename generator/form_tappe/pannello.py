"""Pannello della tappa selezionata: campi, giri, disciplina.

Parte di FormTappe (vedi __init__.py): lo stato sta in self.
"""
import tkinter as tk
from tkinter import messagebox

from archivio import PerGiro, parse_numero
from race_utils import CATEGORIE, DISCIPLINE, GENERI, prova_nome
from ui_comune import ACCENT, BG, FG, stato_campi


class PannelloTappa:

    def _costruisci_pannello(self):
        # Pannello dettaglio tappa (destra)
        right_pane = tk.Frame(self.stages_pane, bg=BG)

        right_pane.pack(side="left", fill="both", expand=True)

        self.detail_lf = tk.LabelFrame(right_pane, text=("Dettaglio prova selezionata" if self.is_campionato else "Dettaglio tappa selezionata"),
                                   bg=BG, fg=FG, font=("Helvetica", 9, "bold"),
                                   padx=8, pady=6)

        self.detail_lf.pack(fill="both", expand=True)

        self.detail_lf.columnconfigure(1, weight=1)

        self.stage_entries: dict[str, tk.Variable] = {}

        self.stage_widgets: dict[str, tk.Widget] = {}

        # Numero tappa (editabile per riordinare) — per i campionati non esiste:
        # le prove si ordinano automaticamente per data
        self.numero_tappa_var = tk.IntVar(value=1)

        if not self.is_campionato:
            tk.Label(self.detail_lf, text="Numero tappa", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=0, column=0, sticky="w", padx=(0, 6), pady=3)
            tk.Spinbox(self.detail_lf, from_=1, to=99, textvariable=self.numero_tappa_var,
                       font=("Helvetica", 9), width=6).grid(row=0, column=1, sticky="w", pady=3)

        self.stage_entries['numero'] = self.numero_tappa_var

        self._make_detail_field(self.detail_lf, 1, 'nome',         "Nome prova (auto)" if self.is_campionato else "Nome Tappa")

        if self.is_campionato:
            # Nome FISSO: si genera da genere/categoria/disciplina, non si digita
            self.stage_widgets['nome'].config(state="readonly", readonlybackground="#ede9e2")

        self._make_detail_date_field(self.detail_lf, 2, 'data',    "Data")

        self._make_detail_field(self.detail_lf, 3, 'distanza_km',  "Distanza (km)")

        self._make_detail_field(self.detail_lf, 4, 'dislivello_m', "Dislivello (m)")

        self._make_detail_field(self.detail_lf, 5, 'velocita_media_kmh', "Velocità media (km/h)")

        # Giri
        tk.Label(self.detail_lf, text="Giri circuito", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=6, column=0, sticky="w", padx=(0, 6), pady=3)

        self.giri_var = tk.IntVar(value=1)

        self.per_stage = [PerGiro()]        # valori per giro della tappa nel pannello

        self.caricando = [False]            # mentre si riempie il pannello, niente ricalcoli

        self.era_pista_s = [False]

        tk.Spinbox(self.detail_lf, from_=1, to=50, textvariable=self.giri_var,
                   font=("Helvetica", 9), width=6).grid(row=6, column=1, sticky="w", pady=3)

        self.stage_entries['giri'] = self.giri_var

        self.giri_var.trace_add("write", self._on_giri_change)

        tk.Label(self.detail_lf, text="Disciplina", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=7, column=0, sticky="w", padx=(0, 6), pady=3)

        self.disc_s_var = tk.StringVar(value="Strada")

        disc_s_menu = tk.OptionMenu(self.detail_lf, self.disc_s_var, *DISCIPLINE)

        disc_s_menu.config(font=("Helvetica", 9))

        disc_s_menu.grid(row=7, column=1, sticky="ew", pady=3)

        self.stage_entries['disciplina'] = self.disc_s_var

        self.disc_s_var.trace_add("write", self._on_stage_disciplina_change)

        # Riga luogo + bottone reverse geocoding (on-demand, usa coordinate GPX della tappa)
        tk.Label(self.detail_lf, text="Luogo", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=8, column=0, sticky="w", padx=(0, 6), pady=3)

        luogo_frame = tk.Frame(self.detail_lf, bg=BG)

        luogo_frame.grid(row=8, column=1, sticky="ew", pady=3)

        luogo_frame.columnconfigure(0, weight=1)

        self.luogo_stage_var = tk.StringVar()

        luogo_stage_entry = tk.Entry(luogo_frame, textvariable=self.luogo_stage_var,
                                     font=("Helvetica", 9), relief="solid", bd=1)

        luogo_stage_entry.grid(row=0, column=0, sticky="ew")

        self.luogo_feedback_lbl = tk.Label(luogo_frame, text="", font=("Helvetica", 8),
                                      fg="#059669", bg=BG)

        self.luogo_feedback_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))

        tk.Button(luogo_frame, text="🔍", font=("Helvetica", 10), bg=BG, fg=FG,
                  relief="flat", bd=0, cursor="hand2",
                  command=self._cerca_luogo_tappa).grid(row=0, column=1, padx=(4, 0))

        self.stage_entries['luogo'] = self.luogo_stage_var

        # Genere e Categoria della singola prova (rilevanti solo per i Campionati:
        # in una corsa a tappe normale restano vuoti ed ereditano quelli della corsa)
        tk.Label(self.detail_lf, text="Genere prova", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=9, column=0, sticky="w", padx=(0, 6), pady=3)

        genere_stage_var = tk.StringVar(value="")

        tk.OptionMenu(self.detail_lf, genere_stage_var, "", *GENERI).grid(row=9, column=1, sticky="ew", pady=3)

        self.stage_entries['genere'] = genere_stage_var

        tk.Label(self.detail_lf, text="Categoria prova", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=10, column=0, sticky="w", padx=(0, 6), pady=3)

        categoria_stage_var = tk.StringVar(value="")

        tk.OptionMenu(self.detail_lf, categoria_stage_var, "", *CATEGORIE).grid(row=10, column=1, sticky="ew", pady=3)

        self.stage_entries['categoria'] = categoria_stage_var

        # Campionati: nome prova FISSO "<genere><categoria> <disciplina>" (es. "WJ Road Race"),
        # ricalcolato ogni volta che cambia uno dei tre campi
        if self.is_campionato:
            def _refresh_prova_nome(*_):
                self.stage_entries['nome'].set(prova_nome(
                    genere_stage_var.get().strip() or None,
                    categoria_stage_var.get().strip() or None,
                    self.disc_s_var.get(),
                ))
            for _v in (genere_stage_var, categoria_stage_var, self.disc_s_var):
                _v.trace_add("write", _refresh_prova_nome)
            _refresh_prova_nome()

        # Riga slug tappa con bottone rigenerazione
        tk.Label(self.detail_lf, text="Slug tappa", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=11, column=0, sticky="w", padx=(0, 6), pady=3)

        slug_frame = tk.Frame(self.detail_lf, bg=BG)

        slug_frame.grid(row=11, column=1, sticky="ew", pady=3)

        slug_frame.columnconfigure(0, weight=1)

        self.slug_t_var = tk.StringVar()

        slug_t_entry = tk.Entry(slug_frame, textvariable=self.slug_t_var, font=("Helvetica", 9),
                                state="readonly", relief="solid", bd=1,
                                readonlybackground="#ede9e2")

        slug_t_entry.grid(row=0, column=0, sticky="ew")

        tk.Button(slug_frame, text="🔄", font=("Helvetica", 10), bg=BG, fg=FG,
                  relief="flat", bd=0, cursor="hand2",
                  command=self._regenerate_stage_slug).grid(row=0, column=1, padx=(4, 0))

        self.stage_entries['slug_tappa'] = self.slug_t_var

        # Stato GPX
        tk.Label(self.detail_lf, text="GPX", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=12, column=0, sticky="w", padx=(0, 6), pady=3)

        self.gpx_status_var = tk.StringVar(value="Nessun GPX caricato")

        self.gpx_status_lbl = tk.Label(self.detail_lf, textvariable=self.gpx_status_var,
                                   font=("Helvetica", 9), bg=BG, fg="#7a746b")

        self.gpx_status_lbl.grid(row=12, column=1, sticky="w", pady=3)

        gpx_btn_frame = tk.Frame(self.detail_lf, bg=BG)

        gpx_btn_frame.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        tk.Button(gpx_btn_frame, text="📁 Carica GPX", font=("Helvetica", 8),
                  bg="#8b5cf6", fg="white", relief="flat", bd=0, cursor="hand2",
                  command=self._load_gpx_for_stage).pack(side="left", padx=(0, 6))

        tk.Button(gpx_btn_frame, text="🔗 Usa GPX esistente", font=("Helvetica", 8),
                  bg="#4a7fa5", fg="white", relief="flat", bd=0, cursor="hand2",
                  command=self._set_gpx_reference_for_stage).pack(side="left", padx=(0, 6))

        tk.Button(gpx_btn_frame, text="✕ Rimuovi GPX", font=("Helvetica", 8),
                  bg="#6b7280", fg="white", relief="flat", bd=0, cursor="hand2",
                  command=self._clear_gpx_for_stage).pack(side="left")

        tk.Button(self.detail_lf, text=("Applica modifiche prova" if self.is_campionato else "Applica modifiche tappa"), font=("Helvetica", 9, "bold"),
                  bg=ACCENT, fg="white", relief="flat", bd=0, cursor="hand2",
                  command=self._save_current_stage).grid(row=14, column=0, columnspan=2,
                                                    sticky="ew", pady=(8, 0))

        # ── Helper: carica dettagli tappa nel pannello ──────────────────────
        self.pannello_caricato = [None]    # campi della tappa com'erano appena mostrati

        self.stage_listbox.bind("<<ListboxSelect>>", self._on_stage_select)

    def _make_detail_field(self, parent, row, key, label, default=""):
        tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=row, column=0, sticky="w", padx=(0, 6), pady=3)
        var = tk.StringVar(value=default)
        e = tk.Entry(parent, textvariable=var, font=("Helvetica", 9), relief="solid", bd=1)
        e.grid(row=row, column=1, sticky="ew", pady=3)
        self.stage_entries[key] = var
        self.stage_widgets[key] = e
        return var

    def _make_detail_date_field(self, parent, row, key, label):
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
                  command=lambda sv=var: self._open_calendar(
                      self.win, sv,
                      min_date=self.race_entries['data_inizio'].get(),
                      max_date=self.race_entries['data_fine'].get()
                  )).grid(
            row=0, column=1, padx=(4, 0))
        self.stage_entries[key] = var
        return var

    def _scrivi_totali_stage(self, giri):
        km_txt, elev_txt = self.per_stage[0].totali(giri)
        self.stage_entries['distanza_km'].set(km_txt)
        self.stage_entries['dislivello_m'].set(elev_txt)

    def _on_giri_change(self, *_):
        if self.selected_stage[0] is None or self.caricando[0]:
            return
        try:
            giri = max(1, int(self.giri_var.get()))
        except (ValueError, tk.TclError):
            return
        if self.disc_s_var.get() == 'Tipo pista':
            self.per_stage[0].giri = giri
            return
        self.per_stage[0].leggi(self.stage_entries['distanza_km'].get(), self.stage_entries['dislivello_m'].get())
        self._scrivi_totali_stage(giri)

    def _on_stage_disciplina_change(self, *args):
        """Tipo pista: km e dislivello non si conteggiano."""
        if self.caricando[0]:
            return
        pista = self.disc_s_var.get() == "Tipo pista"
        if pista == self.era_pista_s[0]:
            return
        self.era_pista_s[0] = pista
        if pista:
            self.per_stage[0].leggi(self.stage_entries['distanza_km'].get(), self.stage_entries['dislivello_m'].get())
            self.per_stage[0].scritto = {'km': '', 'elev': ''}
            self.stage_entries['distanza_km'].set('')
            self.stage_entries['dislivello_m'].set('')
        else:
            self._scrivi_totali_stage(self.per_stage[0].giri)

    def _regenerate_stage_slug(self):
        """Rigenerazione dello slug della tappa/prova in base ai dati correnti nel pannello"""
        idx = self.selected_stage[0]
        if idx is None:
            return
        # Costruisce un dict "provvisorio" con i valori attuali dei widget
        # (senza toccare numero/ordine, gestiti altrove) per calcolare lo slug
        temp_stage = dict(self.stages[idx])
        temp_stage['genere']     = self.stage_entries['genere'].get().strip() or None
        temp_stage['categoria']  = self.stage_entries['categoria'].get().strip() or None
        temp_stage['disciplina'] = self.stage_entries['disciplina'].get()
        if not self.is_campionato:
            try:
                temp_stage['numero'] = int(self.numero_tappa_var.get())
            except (ValueError, TypeError):
                temp_stage['numero'] = idx + 1
        novo_slug = self._stage_auto_slug(temp_stage)
        self.slug_t_var.set(novo_slug)
        self.stages[idx]['slug_tappa'] = novo_slug

    def _save_current_stage(self) -> bool:
        idx = self.selected_stage[0]
        if idx is None:
            return True
        numeri = {}
        for campo in ('distanza_km', 'dislivello_m', 'velocita_media_kmh'):
            testo = self.stage_entries[campo].get()
            try:
                numeri[campo] = parse_numero(testo)
            except ValueError:
                messagebox.showerror("Errore", f"Valore non numerico nel campo '{campo}': {testo}", parent=self.win)
                return False
        km, elev, vel = numeri['distanza_km'], numeri['dislivello_m'], numeri['velocita_media_kmh']
        try:
            giri = int(self.stage_entries['giri'].get())
        except (ValueError, TypeError):
            giri = 1
        try:
            nuovo_numero = int(self.numero_tappa_var.get())
        except (ValueError, TypeError):
            nuovo_numero = self.stages[idx].get('numero', idx + 1)
        
        if self.is_campionato:
            # Le prove non hanno un "numero" editabile: si riordinano da
            # sole cronologicamente subito dopo il salvataggio.
            self.stages[idx]['numero'] = self.stages[idx].get('numero', idx + 1)
        else:
            # Se il numero è cambiato, è necessario riordinare le tappe
            old_numero = self.stages[idx]['numero']
            if nuovo_numero != old_numero:
                # Sposta la tappa nella lista
                stage = self.stages.pop(idx)
                stage['numero'] = nuovo_numero
                # Inserisci nella posizione corretta (numero - 1)
                insertion_pos = min(nuovo_numero - 1, len(self.stages))
                self.stages.insert(insertion_pos, stage)
                # Rinumera tutte le tappe per assicurare coerenza
                for i, s in enumerate(self.stages):
                    s['numero'] = i + 1
                self.selected_stage[0] = self.stages.index(stage)
                idx = self.selected_stage[0]
            else:
                self.stages[idx]['numero'] = nuovo_numero
        
        self.stages[idx]['nome']         = self.stage_entries['nome'].get().strip()
        self.stages[idx]['data']         = self.stage_entries['data'].get().strip()
        self.stages[idx]['distanza_km']  = km
        self.stages[idx]['dislivello_m'] = elev
        self.stages[idx]['velocita_media_kmh'] = vel
        self.stages[idx]['disciplina']   = self.stage_entries['disciplina'].get()
        self.stages[idx]['luogo']        = self.stage_entries['luogo'].get().strip()
        self.stages[idx]['giri']         = max(1, giri)
        self.stages[idx]['slug_tappa']   = self.slug_t_var.get()
        self.stages[idx]['genere']       = self.stage_entries['genere'].get().strip() or None
        self.stages[idx]['categoria']    = self.stage_entries['categoria'].get().strip() or None
        if self.is_campionato:
            self.stages[idx]['nome'] = prova_nome(self.stages[idx]['genere'], self.stages[idx]['categoria'], self.stages[idx]['disciplina'])
        
        if self.stages[idx]['disciplina'] == 'Tipo pista':
            self.stages[idx]['distanza_km'] = None
            self.stages[idx]['dislivello_m'] = None
        else:
            self.per_stage[0].giri = self.stages[idx]['giri']
            self.per_stage[0].leggi(self.stage_entries['distanza_km'].get(), self.stage_entries['dislivello_m'].get())
        self.stages[idx]['_base_km'] = self.per_stage[0].base['km']
        self.stages[idx]['_base_elev'] = self.per_stage[0].base['elev']
        
        if self.is_campionato:
            self._resort_stages_by_date()
        self._refresh_stages_list()
        return True

    def _load_stage_detail(self, idx: int):
        if idx is None or idx >= len(self.stages):
            return
        s = self.stages[idx]
        self.caricando[0] = True
        
        self.numero_tappa_var.set(int(s.get('numero', idx + 1)))
        self.stage_entries['nome'].set(s.get('nome', ''))
        self.stage_entries['data'].set(s.get('data', ''))
        self.stage_entries['distanza_km'].set(str(s.get('distanza_km', '') or ''))
        self.stage_entries['dislivello_m'].set(str(s.get('dislivello_m', '') or ''))
        self.stage_entries['velocita_media_kmh'].set(str(s.get('velocita_media_kmh', '') or ''))
        self.stage_entries['disciplina'].set(s.get('disciplina', 'Strada'))
        self.stage_entries['luogo'].set(s.get('luogo') or '')
        self.luogo_feedback_lbl.config(text="")   # resetta feedback geocoding
        self.stage_entries['giri'].set(int(s.get('giri', 1)))
        self.slug_t_var.set(s.get('slug_tappa') or self._stage_auto_slug(s))
        self.stage_entries['genere'].set(s.get('genere') or '')
        self.stage_entries['categoria'].set(s.get('categoria') or '')
        if s.get('gpx_reference'):
            self.gpx_status_var.set(f"GPX di riferimento: {s.get('gpx_reference')}")
            self.gpx_status_lbl.config(fg="#2563eb")
        elif s.get('gpx_points'):
            self.gpx_status_var.set("GPX caricato")
            self.gpx_status_lbl.config(fg="#059669")
        else:
            self.gpx_status_var.set("Nessun GPX caricato")
            self.gpx_status_lbl.config(fg="#7a746b")
        
        giri = max(1, int(s.get('giri') or 1))
        pista = s.get('disciplina') == 'Tipo pista'
        if pista:
            self.stage_entries['distanza_km'].set('')
            self.stage_entries['dislivello_m'].set('')
        base = {}
        for chiave, campo in (('_base_km', 'distanza_km'), ('_base_elev', 'dislivello_m')):
            base[chiave] = s.get(chiave) or (s[campo] / giri if s.get(campo) else None)
        self.per_stage[0] = PerGiro(giri, base['_base_km'], base['_base_elev'],
                               testo_km=self.stage_entries['distanza_km'].get(),
                               testo_elev=self.stage_entries['dislivello_m'].get())
        self.era_pista_s[0] = pista
        self.caricando[0] = False
        self.pannello_caricato[0] = stato_campi(self.detail_lf)
