"""Dati principali della corsa: campi, calendario, slug automatico.

Parte di FormTappe (vedi __init__.py): lo stato sta in self.
"""
import calendar as cal_mod
import tkinter as tk
from datetime import date

from race_utils import CATEGORIE, GENERI, LIVELLI_CAMPIONATO, PAESI_BANDIERA, get_slug_suffix, slugify
from ui_comune import ACCENT, BG, FG


class CampiCorsa:

    def _costruisci_dati_corsa(self):
        # ── Sezione 1: dati corsa principale ──────────────────────────────
        tk.Frame(self.scroll_frame, bg=ACCENT, height=4).pack(fill="x")

        tk.Label(self.scroll_frame, text="\u26f0  Corsa a Tappe", font=("Helvetica", 14, "bold"),
                 bg=BG, fg=FG, pady=8).pack(anchor="w", padx=14)

        race_frame = tk.LabelFrame(self.scroll_frame, text="Dati corsa principale",
                                   bg=BG, fg=FG, font=("Helvetica", 10, "bold"),
                                   padx=10, pady=8)

        race_frame.pack(fill="x", padx=14, pady=(0, 8))

        race_frame.columnconfigure(1, weight=1)

        self.race_entries = {}


        self._race_field(race_frame, 0, 'titolo', "Titolo corsa" if not self.is_campionato else "Titolo campionato")

        if not self.is_campionato:
            self._race_date_field(race_frame, 1, 'data_inizio', "Data inizio",
                             self.data.get('data_inizio') or self.data.get('data') or date.today().isoformat())
            self._race_date_field(race_frame, 2, 'data_fine',   "Data fine",
                             self.data.get('data_fine') or '')
            self._race_field(race_frame, 3, 'luogo',       "Luogo")

            # Genere combo
            tk.Label(race_frame, text="Genere", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=4, column=0, sticky="w", padx=(0, 8), pady=4)
            genere_var = tk.StringVar(value=self.data.get('genere', 'Femminile'))
            tk.OptionMenu(race_frame, genere_var, *GENERI).grid(row=4, column=1, sticky="ew", pady=4)
            self.race_entries['genere'] = genere_var

            # Categoria checkboxes
            tk.Label(race_frame, text="Categorie", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=5, column=0, sticky="w", padx=(0, 8), pady=4)
            cat_frame = tk.Frame(race_frame, bg=BG)
            cat_frame.grid(row=5, column=1, sticky="ew", pady=4)
            current_cats = self.data.get('categoria', ['Junior'])
            if isinstance(current_cats, str):
                current_cats = [current_cats]
            self.cat_vars: dict[str, tk.BooleanVar] = {}
            for cat in CATEGORIE:
                v = tk.BooleanVar(value=cat in current_cats)
                tk.Checkbutton(cat_frame, text=cat, variable=v, bg=BG,
                               font=("Helvetica", 9)).pack(side="left", padx=(0, 10))
                self.cat_vars[cat] = v
            self.race_entries['categoria'] = self.cat_vars

            # World Tour (WT) — concetto non applicabile ai campionati
            tk.Label(race_frame, text="World Tour (WT)", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=6, column=0, sticky="w", padx=(0, 8), pady=4)
            self.wt_var = tk.BooleanVar(value=bool(self.data.get('wt', False)))
            tk.Checkbutton(race_frame, text="Corsa di categoria WT", variable=self.wt_var, bg=BG,
                           font=("Helvetica", 9)).grid(row=6, column=1, sticky="w", pady=4)
            self.race_entries['wt'] = self.wt_var
            self.livello_var = tk.StringVar(value='')  # non usato fuori dai campionati
        else:
            # Un campionato NON ha un range di date unico (le prove — Strada,
            # ITT, staffetta mista/cronosquadre — possono cadere anche a mesi
            # di distanza, specie nei campionati nazionali), né un luogo unico,
            # né un genere/categoria unico: quello si imposta per ogni singola
            # prova nel pannello sotto. Qui c'è solo il Livello del campionato.
            tk.Label(race_frame, text="Livello", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=1, column=0, sticky="w", padx=(0, 8), pady=4)
            self.livello_var = tk.StringVar(value=self.data.get('livello') or LIVELLI_CAMPIONATO[0])
            tk.OptionMenu(race_frame, self.livello_var, *LIVELLI_CAMPIONATO).grid(row=1, column=1, sticky="ew", pady=4)
            self.race_entries['livello'] = self.livello_var

            # Località ospitante — opzionale, generale per tutto il campionato
            # (es. "Montreal, Canada"): le singole prove possono comunque avere
            # un proprio luogo diverso, che ha la precedenza se impostato.
            tk.Label(race_frame, text="Località ospitante", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=2, column=0, sticky="w", padx=(0, 8), pady=4)
            luogo_campionato_var = tk.StringVar(value=self.data.get('luogo') or '')
            tk.Entry(race_frame, textvariable=luogo_campionato_var, font=("Helvetica", 10),
                     relief="solid", bd=1).grid(row=2, column=1, sticky="ew", pady=4)
            self.race_entries['luogo'] = luogo_campionato_var

            # Paese (per la bandiera di sfondo) — selezionato da un elenco
            # chiuso apposta: un campo libero come "Località" non garantisce
            # di riconoscere il paese in modo affidabile (refusi, sigle,
            # lingue diverse...), un selettore sì.
            tk.Label(race_frame, text="Paese (bandiera)", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
                row=3, column=0, sticky="w", padx=(0, 8), pady=4)
            NESSUN_PAESE = "— nessuna bandiera —"
            paesi_options = [NESSUN_PAESE] + sorted(PAESI_BANDIERA.keys())
            paese_iniziale = NESSUN_PAESE
            codice_esistente = self.data.get('paese')
            if codice_esistente:
                for nome, cod in PAESI_BANDIERA.items():
                    if cod == codice_esistente:
                        paese_iniziale = nome
                        break
            paese_var = tk.StringVar(value=paese_iniziale)
            tk.OptionMenu(race_frame, paese_var, *paesi_options).grid(row=3, column=1, sticky="ew", pady=4)
            self.race_entries['paese'] = paese_var

            tk.Label(
                race_frame,
                text="Data, genere, categoria e disciplina si impostano per ogni\nsingola prova nel pannello qui sotto (non a livello di campionato).",
                font=("Helvetica", 8), bg=BG, fg="#7a746b", justify="left"
            ).grid(row=4, column=0, columnspan=2, sticky="w", padx=(0, 8), pady=(0, 4))

            # Variabili "ombra" non mostrate: mantengono compatibile il resto del
            # form (validazioni, bound del calendario tappe) senza vincoli che
            # per un campionato non hanno senso (nessun range/genere unico).
            self.race_entries['data_inizio'] = tk.StringVar(value='')
            self.race_entries['data_fine']   = tk.StringVar(value='')
            self.race_entries['genere']      = tk.StringVar(value='')
            self.wt_var = tk.BooleanVar(value=False)
            self.race_entries['wt'] = self.wt_var
            self.cat_vars: dict[str, tk.BooleanVar] = {c: tk.BooleanVar(value=False) for c in CATEGORIE}
            self.race_entries['categoria'] = self.cat_vars

        # Serie (raggruppa edizioni dello stesso evento negli anni, es. "Mondiali")
        self._race_field(race_frame, 7, 'race_series', "Serie")

        # Slug (auto-generato)
        tk.Label(race_frame, text="Slug corsa", font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=8, column=0, sticky="w", padx=(0, 8), pady=4)

        self.original_slug = self.data.get('slug', '')

        self.slug_var = tk.StringVar(value=self.original_slug)

        slug_entry = tk.Entry(race_frame, textvariable=self.slug_var, font=("Helvetica", 10), relief="solid", bd=1)

        slug_entry.grid(row=8, column=1, sticky="ew", pady=4)

        self.race_entries['slug'] = self.slug_var

        self.slug_manual = [not self.is_new]  # se edit, lo slug non viene auto-rigenerato

        self.race_entries['titolo'].trace_add("write", self._auto_slug)

        if self.is_campionato:
            self.livello_var.trace_add("write", self._auto_slug)
        else:
            self.race_entries['data_inizio'].trace_add("write", self._auto_slug)
            self.race_entries['genere'].trace_add("write", self._auto_slug)
            self.wt_var.trace_add("write", self._auto_slug)
            for v in self.cat_vars.values():
                v.trace_add("write", self._auto_slug)

        slug_entry.bind("<KeyPress>", lambda e: self.slug_manual.__setitem__(0, True))

    def _open_calendar(self, parent_win, sv, min_date=None, max_date=None, reference_date=None):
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

    def _race_date_field(self, parent, row, key, label, default=""):
        """Come _race_field ma con bottone 📅 per aprire il calendario."""
        tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        f = tk.Frame(parent, bg=BG)
        f.grid(row=row, column=1, sticky="ew", pady=4)
        f.columnconfigure(0, weight=1)
        var = tk.StringVar(value=str(self.data.get(key, default) or default))
        tk.Entry(f, textvariable=var, font=("Helvetica", 10), relief="solid", bd=1).grid(
            row=0, column=0, sticky="ew")
        
        def open_cal():
            # Se è data_fine, usa data_inizio come reference per il mese iniziale
            ref_date = None
            if key == 'data_fine' and 'data_inizio' in self.race_entries:
                ref_date = self.race_entries['data_inizio'].get().strip()
                if not ref_date:
                    ref_date = None
            self._open_calendar(self.win, var, reference_date=ref_date)
        
        tk.Button(f, text="📅", font=("Helvetica", 11), bg=BG, fg=FG,
                  relief="flat", bd=0, cursor="hand2",
                  command=open_cal).grid(row=0, column=1, padx=(4, 0))
        self.race_entries[key] = var
        return var

    def _race_field(self, parent, row, key, label, default=""):
        tk.Label(parent, text=label, font=("Helvetica", 9, "bold"), bg=BG, fg=FG).grid(
            row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        var = tk.StringVar(value=str(self.data.get(key, default) or default))
        e = tk.Entry(parent, textvariable=var, font=("Helvetica", 10), relief="solid", bd=1)
        e.grid(row=row, column=1, sticky="ew", pady=4)
        self.race_entries[key] = var
        return var

    def _auto_slug(self, *_):
        if self.slug_manual[0]:
            return
        titolo = self.race_entries['titolo'].get().strip()

        if self.is_campionato:
            date_prove = sorted(s['data'] for s in self.stages if s.get('data'))
            year = (date_prove[0] if date_prove else date.today().isoformat()).split('-')[0]
            livello_code = {'Mondiale': 'mondiale', 'Europeo': 'europeo'}.get(self.livello_var.get(), slugify(self.livello_var.get()))
            if titolo:
                new_slug = slugify(titolo) + f"-{year}"
                if livello_code and livello_code not in new_slug:
                    new_slug += f"-{livello_code}"
            else:
                new_slug = ""
            self.slug_var.set(new_slug)
            self._refresh_stage_slugs()
            return

        data_s = self.race_entries['data_inizio'].get().strip()
        year = data_s.split('-')[0] if len(data_s) >= 4 else str(date.today().year)
        genere = self.race_entries['genere'].get()
        is_wt = self.wt_var.get()
        cats = [c for c, v in self.cat_vars.items() if v.get()]
        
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
        self.slug_var.set(new_slug)
        self._refresh_stage_slugs()
