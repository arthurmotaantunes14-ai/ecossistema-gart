import json
import os
import uuid
from datetime import datetime, timedelta
from tkinter import END, BOTH, LEFT, RIGHT, X, Y, Button, Entry, Frame, Label, StringVar, Toplevel, messagebox
from tkinter import ttk


class GartCalendar:
    """Agenda local para o GART de computador. Lembretes aparecem enquanto o GART está aberto."""

    def __init__(self, root, base_dir):
        self.root = root
        self.path = os.path.join(base_dir, ".gart_agenda.json")
        self.events = self._load()
        self.window = None
        self.tree = None
        self._check_due()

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

    def open(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self.refresh()
            return

        self.window = Toplevel(self.root)
        self.window.title("Agenda do GART")
        self.window.geometry("600x500")
        self.window.configure(bg="#121214")
        Label(self.window, text="📅 Agenda do GART", bg="#121214", fg="#00e5ff", font=("Segoe UI", 17, "bold")).pack(pady=12)

        form = Frame(self.window, bg="#18181b", padx=10, pady=10)
        form.pack(fill=X, padx=12, pady=6)
        self.title_var = StringVar()
        self.date_var = StringVar(value=(datetime.now() + timedelta(hours=1)).strftime("%d/%m/%Y"))
        self.time_var = StringVar(value=(datetime.now() + timedelta(hours=1)).strftime("%H:%M"))
        self._field(form, "Lembrete", self.title_var, 0, 0, 24)
        self._field(form, "Data (dd/mm/aaaa)", self.date_var, 1, 0, 15)
        self._field(form, "Hora (hh:mm)", self.time_var, 1, 1, 10)
        Button(form, text="Adicionar lembrete", command=self.add, bg="#00d9f5", fg="#09090b", relief="flat").grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        self.tree = ttk.Treeview(self.window, columns=("when", "title"), show="headings", height=10)
        self.tree.heading("when", text="Data e hora")
        self.tree.heading("title", text="Lembrete")
        self.tree.column("when", width=155, anchor="center")
        self.tree.column("title", width=360)
        self.tree.pack(fill=BOTH, expand=True, padx=12, pady=8)
        Button(self.window, text="Excluir selecionado", command=self.delete_selected, bg="#7f1d1d", fg="white", relief="flat").pack(anchor="e", padx=12, pady=(0, 12))
        self.refresh()

    def _field(self, parent, caption, variable, row, column, width):
        Label(parent, text=caption, bg="#18181b", fg="#d4d4d8", font=("Segoe UI", 9)).grid(row=row, column=column, sticky="w", padx=4)
        Entry(parent, textvariable=variable, width=width, bg="#27272a", fg="white", insertbackground="white", relief="flat").grid(row=row + 1, column=column, sticky="ew", padx=4, pady=(2, 6), ipady=5)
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
        self.events.append({"id": str(uuid.uuid4()), "title": title, "when": when.isoformat(timespec="minutes"), "notified": False})
        self.events.sort(key=lambda item: item["when"])
        self._save()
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
        self.events = [event for event in self.events if event.get("id") not in selected]
        self._save()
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
