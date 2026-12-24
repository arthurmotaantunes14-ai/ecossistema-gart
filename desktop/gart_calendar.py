import json
import os
import uuid
from datetime import datetime, timedelta
from tkinter import END, BOTH, X, Button, Entry, Frame, Label, StringVar, Toplevel, messagebox
from tkinter import ttk


class GartCalendar:
    """Agenda local do GART Desktop com suporte a tema claro/escuro e sync Firebase."""

    def __init__(self, root, base_dir, palette=None, on_change=None):
        self.root = root
        self.path = os.path.join(base_dir, ".gart_agenda.json")
        self.palette = palette or {
            "bg": "#0F172A", "card": "#1E293B", "input_bg": "#334155",
            "primary": "#6366F1", "text": "#F8FAFC", "muted": "#94A3B8", "danger_bg": "#7F1D1D",
        }
        self.on_change = on_change
        self.events = self._load()
        self.window = None
        self.tree = None
        self._check_due()

    def set_palette(self, palette):
        self.palette = palette

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                items = json.load(handle)
            return items if isinstance(items, list) else []
        except (OSError, ValueError):
            return []

    def _save(self):
        temp_path = self.path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self.events, handle, ensure_ascii=False, indent=2)
        os.replace(temp_path, self.path)

    def all_events(self):
        return list(self.events)

    def replace_from_cloud(self, remote_events):
        old_notified = {e.get("id"): bool(e.get("notified")) for e in self.events}
        merged = []
        for ev in remote_events:
            ev_id = ev.get("id")
            if not ev_id:
                continue
            item = dict(ev)
            item["notified"] = old_notified.get(ev_id, False)
            merged.append(item)
        self.events = sorted(merged, key=lambda item: item.get("when", ""))
        self._save()
        self.root.after(0, self.refresh)

    def open(self):
        p = self.palette
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self.refresh()
            return

        self.window = Toplevel(self.root)
        self.window.title("Agenda do GART")
        self.window.geometry("620x510")
        self.window.configure(bg=p["bg"])
        Label(self.window, text="Agenda do GART", bg=p["bg"], fg=p["text"], font=("Segoe UI", 17, "bold")).pack(pady=12)

        form = Frame(self.window, bg=p["card"], padx=12, pady=12)
        form.pack(fill=X, padx=14, pady=6)
        self.title_var = StringVar()
        self.date_var = StringVar(value=(datetime.now() + timedelta(hours=1)).strftime("%d/%m/%Y"))
        self.time_var = StringVar(value=(datetime.now() + timedelta(hours=1)).strftime("%H:%M"))
        self._field(form, "Lembrete", self.title_var, 0, 0, 24)
        self._field(form, "Data (dd/mm/aaaa)", self.date_var, 2, 0, 15)
        self._field(form, "Hora (hh:mm)", self.time_var, 2, 1, 10)
        Button(
            form, text="Adicionar lembrete", command=self.add,
            bg=p["primary"], fg="#FFFFFF", relief="flat", pady=6, cursor="hand2", font=("Segoe UI", 9, "bold")
        ).grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        self.tree = ttk.Treeview(self.window, columns=("when", "title"), show="headings", height=10)
        self.tree.heading("when", text="Data e hora")
        self.tree.heading("title", text="Lembrete")
        self.tree.column("when", width=155, anchor="center")
        self.tree.column("title", width=380)
        self.tree.pack(fill=BOTH, expand=True, padx=14, pady=8)
        Button(
            self.window, text="Excluir selecionado", command=self.delete_selected,
            bg=p["danger_bg"], fg="#FFFFFF", relief="flat", padx=12, pady=5, cursor="hand2"
        ).pack(anchor="e", padx=14, pady=(0, 12))
        self.refresh()

    def _field(self, parent, caption, variable, row, column, width):
        p = self.palette
        Label(parent, text=caption, bg=p["card"], fg=p["muted"], font=("Segoe UI", 9, "bold")).grid(
            row=row, column=column, sticky="w", padx=4
        )
        Entry(
            parent, textvariable=variable, width=width, bg=p["input_bg"],
            fg=p["text"], insertbackground=p["text"], relief="flat"
        ).grid(row=row + 1, column=column, sticky="ew", padx=4, pady=(2, 6), ipady=5)
        parent.grid_columnconfigure(column, weight=1)

    def add(self):
        title = self.title_var.get().strip()
        try:
            when = datetime.strptime(f"{self.date_var.get().strip()} {self.time_var.get().strip()}", "%d/%m/%Y %H:%M")
        except ValueError:
            messagebox.showerror("Data inválida", "Use data dd/mm/aaaa e hora hh:mm.", parent=self.window)
            return
        if not title:
            messagebox.showerror("Lembrete vazio", "Digite um nome para o lembrete.", parent=self.window)
            return
        if when <= datetime.now():
            messagebox.showerror("Horário passado", "Escolha um horário futuro.", parent=self.window)
            return
        ev = {
            "id": str(uuid.uuid4()),
            "title": title[:120],
            "when": when.isoformat(timespec="minutes"),
            "time": int(when.timestamp() * 1000),
            "notified": False,
        }
        self.events.append(ev)
        self.events.sort(key=lambda item: item["when"])
        self._save()
        if self.on_change:
            self.on_change(ev, False)
        self.title_var.set("")
        self.refresh()

    def refresh(self):
        if not self.tree or not self.tree.winfo_exists():
            return
        self.tree.delete(*self.tree.get_children())
        for event in sorted(self.events, key=lambda item: item.get("when", "")):
            try:
                when = datetime.fromisoformat(event["when"]).strftime("%d/%m/%Y %H:%M")
            except (ValueError, KeyError):
                when = "Data inválida"
            self.tree.insert("", END, iid=event.get("id", str(uuid.uuid4())), values=(when, event.get("title", "")))

    def delete_selected(self):
        if not self.tree:
            return
        selected = set(self.tree.selection())
        if not selected:
            return
        removed = [event for event in self.events if event.get("id") in selected]
        self.events = [event for event in self.events if event.get("id") not in selected]
        self._save()
        if self.on_change:
            for ev in removed:
                self.on_change(ev, True)
        self.refresh()

    def _check_due(self):
        now = datetime.now()
        due = []
        for event in self.events:
            if event.get("notified"):
                continue
            try:
                if datetime.fromisoformat(event["when"]) <= now:
                    due.append(event)
            except (ValueError, KeyError):
                continue
        if due:
            for event in due:
                event["notified"] = True
            self._save()
            names = "\n".join(f"• {event.get('title', 'Lembrete')}" for event in due)
            messagebox.showinfo("Lembrete do GART", names, parent=self.root)
            self.refresh()
        self.root.after(30000, self._check_due)
