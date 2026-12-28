"""Bottoni finali, controlli, salvataggio e modifiche non salvate.

Parte di FormTappe (vedi __init__.py): lo stato sta in self.
"""
import tkinter as tk
from datetime import date
from tkinter import messagebox

from archivio import save_stage_race, slug_occupato
from race_utils import CATEGORIE, PAESI_BANDIERA, slugify, validate_date_string
from ui_comune import BG, FG, chiudi_modulo, stato_campi


class Salvataggio:

    def _costruisci_bottoni(self):
        # ── Bottoni finali ───────────────────────────────────────────────────
        btn_frame = tk.Frame(self.scroll_frame, bg=BG, padx=14, pady=10)

        btn_frame.pack(fill="x")

        tk.Button(btn_frame, text=("💾 Salva campionato" if self.is_campionato else "💾 Salva corsa a tappe"), font=("Helvetica", 10, "bold"),
                  bg="#059669", fg="white", padx=14, pady=8, relief="flat", bd=0,
                  cursor="hand2", command=self._save_all).pack(side="left", padx=(0, 8))

        tk.Button(btn_frame, text="Annulla", font=("Helvetica", 10),
                  bg="#d1d5db", fg=FG, padx=14, pady=8, relief="flat", bd=0,
                  cursor="hand2", command=lambda: chiudi_modulo(self.win)).pack(side="left")

        iniziale = self.stato()

        self.win.modificato = lambda: (self.stato() != iniziale or (
            self.selected_stage[0] is not None and stato_campi(self.detail_lf) != self.pannello_caricato[0]))

        self.win.protocol("WM_DELETE_WINDOW", lambda: chiudi_modulo(self.win))

    def _save_all(self):
        if not self._save_current_stage():  # assicura che l'ultima tappa sia salvata
            return

        titolo      = self.race_entries['titolo'].get().strip()
        race_series = self.race_entries['race_series'].get().strip()
        race_slug   = self.race_entries['slug'].get().strip()
        livello     = self.race_entries.get('livello').get() if self.is_campionato else None

        if not titolo:
            messagebox.showerror("Errore", "Titolo obbligatorio", parent=self.win); return
        if not race_slug:
            messagebox.showerror("Errore", "Slug obbligatorio", parent=self.win); return
        if not self.stages:
            messagebox.showerror("Errore", f"Aggiungi almeno una {'prova' if self.is_campionato else 'tappa'}", parent=self.win); return

        if self.is_campionato:
            for s in self.stages:
                if not s.get('data'):
                    messagebox.showerror("Errore", f"Prova {s['numero']} ({s.get('nome','')}): data obbligatoria", parent=self.win)
                    return
                if not s.get('categoria'):
                    messagebox.showerror("Errore", f"Prova {s['numero']} ({s.get('nome','')}): categoria obbligatoria", parent=self.win)
                    return
                # Il genere non è richiesto per le prove miste (es. Mixed Relay)
                if s.get('disciplina') != 'Mixed Relay' and not s.get('genere'):
                    messagebox.showerror(
                        "Errore",
                        f"Prova {s['numero']} ({s.get('nome','')}): genere obbligatorio (tranne per Mixed Relay)",
                        parent=self.win
                    )
                    return
        else:
            data_inizio = self.race_entries['data_inizio'].get().strip()
            data_fine   = self.race_entries['data_fine'].get().strip()
            cats        = [c for c in CATEGORIE if self.cat_vars[c].get()]
            if not data_inizio:
                messagebox.showerror("Errore", "Data inizio obbligatoria", parent=self.win); return
            if data_fine and data_fine < data_inizio:
                messagebox.showerror("Errore", "La data di fine non può essere precedente alla data di inizio", parent=self.win); return
            if not cats:
                messagebox.showerror("Errore", "Seleziona almeno una categoria", parent=self.win); return
            for s in self.stages:
                if not s.get('nome'):
                    messagebox.showerror("Errore", f"Tappa {s['numero']}: nome obbligatorio", parent=self.win)
                    return

        if self.is_new:
            self._auto_slug()            # l'anno del campionato viene dalle date delle prove
            self._refresh_stage_slugs()
            race_slug = self.race_entries['slug'].get().strip()

        date_inserite = [s['data'] for s in self.stages if s.get('data')]
        if not self.is_campionato:
            date_inserite += [v for v in (self.race_entries['data_inizio'].get().strip(),
                                          self.race_entries['data_fine'].get().strip()) if v]
        for testo in date_inserite:
            if not validate_date_string(testo):
                messagebox.showerror("Errore", f"Data non valida: {testo} (formato AAAA-MM-GG)", parent=self.win); return

        # Nessuno slug deve sovrascrivere una gara di qualcun altro
        prima = self.original_slug if not self.is_new else None
        proprie = set() if self.is_new else {t.get('slug') for t in self.data.get('tappe', [])}
        motivo = slug_occupato(race_slug, prima)
        visti = {race_slug}
        for s in self.stages:
            slug_t = s['slug_tappa']
            if motivo:
                break
            motivo = (f"Due {'prove' if self.is_campionato else 'tappe'} hanno lo slug '{slug_t}'"
                      if slug_t in visti else slug_occupato(slug_t, propri=proprie))
            visti.add(slug_t)
        if motivo:
            messagebox.showerror("Errore", motivo, parent=self.win); return

        if self.is_campionato:
            # Nessun range di date unico: la data "principale" (usata per
            # l'ordinamento cronologico nell'archivio) è la più vicina tra
            # quelle delle prove.
            date_prove = sorted(s.get('data') for s in self.stages if s.get('data'))
            paese_sel = self.race_entries['paese'].get()
            paese_codice = PAESI_BANDIERA.get(paese_sel)
            main = {
                'titolo':       titolo,
                'race_series':  race_series or slugify(titolo),
                'data':         date_prove[0] if date_prove else date.today().isoformat(),
                'genere':       None,
                'categoria':    [],
                'luogo':        self.race_entries['luogo'].get().strip() or None,
                'paese':        paese_codice,
            }
        else:
            data_inizio = self.race_entries['data_inizio'].get().strip()
            data_fine   = self.race_entries['data_fine'].get().strip()
            luogo       = self.race_entries['luogo'].get().strip()
            genere      = self.race_entries['genere'].get()
            cats        = [c for c in CATEGORIE if self.cat_vars[c].get()]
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
            if self.race_entries['wt'].get():
                main['wt'] = True

        save_stage_race(
            race_slug, main, self.stages,
            tipo='campionato' if self.is_campionato else 'corsa_a_tappe',
            livello=livello,
            originale=None if self.is_new else self.original_slug,
        )

        messagebox.showinfo("Salvato", "Corsa a tappe salvata con successo!", parent=self.win)
        self.win.destroy()
        self.app.refresh_list()

    def firma_tappa(self, s):
        def testo(v):
            if v is None or v == '':
                return ''
            return str(float(v)) if isinstance(v, (int, float)) else str(v)
        return (tuple(testo(s.get(k)) for k in (
                    'numero', 'nome', 'data', 'disciplina', 'distanza_km', 'dislivello_m',
                    'velocita_media_kmh', 'luogo', 'slug_tappa', 'genere', 'categoria', 'gpx_reference'))
                + (testo(s.get('giri') or 1), len(s.get('gpx_points') or []), bool(s.get('_gpx_rimosso'))))

    def stato(self):
        return stato_campi(self.win, salta=(self.detail_lf,)), tuple(self.firma_tappa(s) for s in self.stages)
