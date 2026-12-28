"""Colori e funzioni d'interfaccia usati da gestisci_gare.py e form_tappe/."""
import logging
import threading
import tkinter as tk
from tkinter import messagebox, ttk

logger = logging.getLogger(__name__)

BG = "#ede9e2"
ACCENT = "#fc5200"
FG = "#1a1a1a"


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
