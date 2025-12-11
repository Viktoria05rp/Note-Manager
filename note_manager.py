import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional
from abc import ABC, abstractmethod

import tkinter as tk
from tkinter import ttk, messagebox


# ============================================================
# DATA MODEL
# ============================================================


@dataclass
class Note:
    id: int
    title: str
    content: str
    category: str


class NotesModel:
    """Model: зберігає нотатки, завантажує / зберігає у файл JSON."""

    def __init__(self, storage_path: str = "notes.json") -> None:
        self.storage_path = Path(storage_path)
        self._notes: List[Note] = []
        self._next_id: int = 1
        self.load()

    # ---------- persistence ----------

    def load(self) -> None:
        if not self.storage_path.exists():
            self._notes = []
            self._next_id = 1
            return

        try:
            raw = self.storage_path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except Exception:
            data = []

        self._notes = []
        max_id = 0
        for item in data:
            try:
                note = Note(
                    id=int(item.get("id", 0)),
                    title=item.get("title", ""),
                    content=item.get("content", ""),
                    category=item.get("category", ""),
                )
                self._notes.append(note)
                max_id = max(max_id, note.id)
            except Exception:
                continue

        self._next_id = max_id + 1 if max_id > 0 else 1

    def save(self) -> None:
        data = [asdict(n) for n in self._notes]
        self.storage_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ---------- CRUD ----------

    def get_all(self) -> List[Note]:
        return list(self._notes)

    def add_note(self, title: str, content: str, category: str) -> Note:
        note = Note(self._next_id, title, content, category)
        self._next_id += 1
        self._notes.append(note)
        self.save()
        return note

    def update_note(
        self, note_id: int, title: str, content: str, category: str
    ) -> Optional[Note]:
        for n in self._notes:
            if n.id == note_id:
                n.title = title
                n.content = content
                n.category = category
                self.save()
                return n
        return None

    def delete_note(self, note_id: int) -> Optional[Note]:
        for idx, n in enumerate(self._notes):
            if n.id == note_id:
                removed = self._notes.pop(idx)
                self.save()
                return removed
        return None

    def find_by_id(self, note_id: int) -> Optional[Note]:
        for n in self._notes:
            if n.id == note_id:
                return n
        return None


# ============================================================
# COMMAND PATTERN
# ============================================================


class Command(ABC):
    """Абстрактна команда."""

    @abstractmethod
    def execute(self):
        ...

    @abstractmethod
    def undo(self):
        ...


class AddNoteCommand(Command):
    def __init__(self, model: NotesModel, title: str, content: str, category: str):
        self.model = model
        self.title = title
        self.content = content
        self.category = category
        self.note: Optional[Note] = None

    def execute(self) -> Note:
        self.note = self.model.add_note(self.title, self.content, self.category)
        return self.note

    def undo(self):
        if self.note is not None:
            self.model.delete_note(self.note.id)


class EditNoteCommand(Command):
    def __init__(
        self,
        model: NotesModel,
        note_id: int,
        new_title: str,
        new_content: str,
        new_category: str,
    ):
        self.model = model
        self.note_id = note_id
        self.new_title = new_title
        self.new_content = new_content
        self.new_category = new_category
        self._before: Optional[Note] = None

    def execute(self) -> Optional[Note]:
        original = self.model.find_by_id(self.note_id)
        if original is None:
            return None

        # копія старих даних для undo
        self._before = Note(
            id=original.id,
            title=original.title,
            content=original.content,
            category=original.category,
        )

        return self.model.update_note(
            self.note_id, self.new_title, self.new_content, self.new_category
        )

    def undo(self):
        if self._before is not None:
            self.model.update_note(
                self._before.id,
                self._before.title,
                self._before.content,
                self._before.category,
            )


class DeleteNoteCommand(Command):
    def __init__(self, model: NotesModel, note_id: int):
        self.model = model
        self.note_id = note_id
        self._deleted: Optional[Note] = None

    def execute(self) -> Optional[Note]:
        self._deleted = self.model.delete_note(self.note_id)
        return self._deleted

    def undo(self):
        if self._deleted is not None:
            # повертаємо нотатку назад з тим самим id
            note = self._deleted
            restored = Note(
                id=note.id,
                title=note.title,
                content=note.content,
                category=note.category,
            )
            self.model._notes.append(restored)
            # підтримуємо _next_id
            self.model._next_id = max(self.model._next_id, restored.id + 1)
            self.model.save()


class Invoker:
    """Invoker: виконує команди і зберігає історію для Undo."""

    def __init__(self):
        self._history: List[Command] = []

    def execute(self, command: Command):
        result = command.execute()
        self._history.append(command)
        return result

    def undo(self):
        if not self._history:
            return
        cmd = self._history.pop()
        cmd.undo()


# ============================================================
# CONTROLLER
# ============================================================


class NotesController:
    """Controller: посередник між View та Model/Command."""

    def __init__(self, model: NotesModel, invoker: Invoker):
        self.model = model
        self.invoker = invoker

    def get_notes(self) -> List[Note]:
        return self.model.get_all()

    def add_note(self, title: str, content: str, category: str) -> Optional[Note]:
        cmd = AddNoteCommand(self.model, title, content, category)
        return self.invoker.execute(cmd)

    def edit_note(
        self, note_id: int, title: str, content: str, category: str
    ) -> Optional[Note]:
        cmd = EditNoteCommand(self.model, note_id, title, content, category)
        return self.invoker.execute(cmd)

    def delete_note(self, note_id: int) -> Optional[Note]:
        cmd = DeleteNoteCommand(self.model, note_id)
        return self.invoker.execute(cmd)

    def undo(self):
        self.invoker.undo()
        # після undo зміни вже в моделі; збережемо файл
        self.model.save()


# ============================================================
# VIEW (TKINTER GUI)
# ============================================================


class NoteManagerApp(tk.Tk):
    """Головне вікно програми (View)."""

    def __init__(self, controller: NotesController, model: NotesModel):
        super().__init__()

        self.controller = controller
        self.model = model

        self.title("Note Manager")
        self.geometry("900x600")
        self.minsize(800, 500)

        # стан для фільтрації/сортування
        self.sort_column = "id"
        self.sort_ascending = True

        # список віджетів, яким міняємо кольори при зміні теми
        self._themed_widgets: List[tk.Widget] = []

        self._build_ui()
        self._apply_light_theme()  # стартова тема
        self._refresh()

    # ---------- UI побудова ----------

    def _register_themed(self, widget: tk.Widget):
        """Додаємо віджет у список для стилізації темою."""
        self._themed_widgets.append(widget)

    def _build_ui(self):
        # верхня рамка для полів вводу
        frm_top = tk.Frame(self)
        frm_top.pack(fill="x", padx=10, pady=5)
        self._register_themed(frm_top)

        # тема
        lbl_title = tk.Label(frm_top, text="Тема:")
        lbl_title.grid(row=0, column=0, sticky="w", pady=2)
        self._register_themed(lbl_title)

        self.ent_title = tk.Entry(frm_top)
        self.ent_title.grid(row=0, column=1, sticky="ew", pady=2, padx=(5, 5))
        self._register_themed(self.ent_title)

        # категорія
        lbl_category = tk.Label(frm_top, text="Категорія:")
        lbl_category.grid(row=1, column=0, sticky="w", pady=2)
        self._register_themed(lbl_category)

        self.ent_category = tk.Entry(frm_top)
        self.ent_category.grid(row=1, column=1, sticky="ew", pady=2, padx=(5, 5))
        self._register_themed(self.ent_category)

        # перемикач теми
        self.var_dark = tk.BooleanVar(value=False)
        chk_theme = tk.Checkbutton(
            frm_top,
            text="Темна тема",
            variable=self.var_dark,
            command=self._on_theme_toggle,
        )
        chk_theme.grid(row=0, column=2, padx=(10, 0), sticky="e")
        self._register_themed(chk_theme)

        # вміст
        lbl_content = tk.Label(frm_top, text="Зміст:")
        lbl_content.grid(row=2, column=0, sticky="nw", pady=2)
        self._register_themed(lbl_content)

        self.txt_content = tk.Text(frm_top, height=6)
        self.txt_content.grid(row=2, column=1, columnspan=2, sticky="nsew", pady=2)
        self._register_themed(self.txt_content)

        frm_top.columnconfigure(1, weight=1)
        frm_top.rowconfigure(2, weight=1)

        # блок кнопок
        frm_buttons = tk.Frame(self)
        frm_buttons.pack(fill="x", padx=10, pady=(0, 5))
        self._register_themed(frm_buttons)

        btn_add = tk.Button(frm_buttons, text="Додати", command=self._on_add)
        btn_add.grid(row=0, column=0, padx=2)
        self._register_themed(btn_add)

        btn_update = tk.Button(frm_buttons, text="Оновити", command=self._on_update)
        btn_update.grid(row=0, column=1, padx=2)
        self._register_themed(btn_update)

        btn_delete = tk.Button(frm_buttons, text="Видалити", command=self._on_delete)
        btn_delete.grid(row=0, column=2, padx=2)
        self._register_themed(btn_delete)

        btn_clear = tk.Button(frm_buttons, text="Очистити поля", command=self._clear_fields)
        btn_clear.grid(row=0, column=3, padx=2)
        self._register_themed(btn_clear)

        btn_undo = tk.Button(frm_buttons, text="Скасувати (Undo)", command=self._on_undo)
        btn_undo.grid(row=0, column=4, padx=2)
        self._register_themed(btn_undo)

        # блок фільтра + пошуку
        frm_filter = tk.Frame(self)
        frm_filter.pack(fill="x", padx=10, pady=(0, 5))
        self._register_themed(frm_filter)

        lbl_filter = tk.Label(frm_filter, text="Фільтр за категорією:")
        lbl_filter.grid(row=0, column=0, sticky="w")
        self._register_themed(lbl_filter)

        self.cmb_filter = ttk.Combobox(frm_filter, state="readonly", width=20)
        self.cmb_filter.grid(row=0, column=1, padx=(5, 5))
        self.cmb_filter.bind("<<ComboboxSelected>>", lambda e: self._refresh())

        btn_apply_filter = tk.Button(frm_filter, text="Скинути фільтр", command=self._reset_filter)
        btn_apply_filter.grid(row=0, column=2, padx=5)
        self._register_themed(btn_apply_filter)

        # пошук
        lbl_search = tk.Label(frm_filter, text="Пошук за темою:")
        lbl_search.grid(row=0, column=3, padx=(20, 0))
        self._register_themed(lbl_search)

        self.ent_search = tk.Entry(frm_filter, width=25)
        self.ent_search.grid(row=0, column=4, padx=5)
        self._register_themed(self.ent_search)

        btn_search = tk.Button(frm_filter, text="Пошук", command=self._refresh)
        btn_search.grid(row=0, column=5, padx=2)
        self._register_themed(btn_search)

        frm_filter.columnconfigure(4, weight=1)

        # таблиця
        frm_table = tk.Frame(self)
        frm_table.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._register_themed(frm_table)

        columns = ("id", "title", "category")
        self.tree = ttk.Treeview(
            frm_table,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        self.tree.heading("id", text="ID", command=lambda c="id": self._on_column_click(c))
        self.tree.heading(
            "title", text="Тема", command=lambda c="title": self._on_column_click(c)
        )
        self.tree.heading(
            "category",
            text="Категорія",
            command=lambda c="category": self._on_column_click(c),
        )

        self.tree.column("id", width=60, anchor="center")
        self.tree.column("title", width=300, anchor="w")
        self.tree.column("category", width=150, anchor="w")

        self.tree.pack(fill="both", expand=True, side="left")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        scrollbar = ttk.Scrollbar(
            frm_table, orient="vertical", command=self.tree.yview
        )
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)

        # стилі ttk (обережно, без .configure(background=...) на самому Treeview)
        self.style = ttk.Style(self)
        # використаємо поточну тему, просто підкрутимо кольори трохи під світлу/темну схему
        self._apply_light_theme_to_ttk()

        # при закритті – зберегти
        self.protocol("WM_DELETE_WINDOW", self._on_closing)

    # ---------- теми ----------

    def _apply_light_theme_to_ttk(self):
        """Легка підстройка кольорів ttk під світлу тему."""
        self.style.configure("Treeview", rowheight=22)

    def _apply_dark_theme_to_ttk(self):
        """Легка підстройка кольорів ttk під темну тему (минимально, щоб не ламати Tk)."""
        # тільки висота, колір не чіпаємо, щоб не ловити проблем на різних версіях Tcl/Tk
        self.style.configure("Treeview", rowheight=22)

    def _apply_light_theme(self):
        bg = "#f5f5f5"
        fg = "#000000"
        text_bg = "#ffffff"

        self.configure(bg=bg)

        for w in self._themed_widgets:
            if isinstance(w, (tk.Frame, tk.LabelFrame)):
                w.configure(bg=bg)
            elif isinstance(w, tk.Label):
                w.configure(bg=bg, fg=fg)
            elif isinstance(w, tk.Button):
                w.configure(
                    bg="#e0e0e0",
                    fg=fg,
                    activebackground="#d0d0d0",
                    activeforeground=fg,
                    relief="raised",
                )
            elif isinstance(w, tk.Entry):
                w.configure(bg=text_bg, fg=fg, insertbackground=fg)
            elif isinstance(w, tk.Text):
                w.configure(bg=text_bg, fg=fg, insertbackground=fg)
            elif isinstance(w, tk.Checkbutton):
                w.configure(bg=bg, fg=fg, activebackground=bg, activeforeground=fg)

        self._apply_light_theme_to_ttk()

    def _apply_dark_theme(self):
        # варіант C — як VS Code
        bg = "#3c3f41"
        panel_bg = "#2b2b2b"
        fg = "#ffffff"
        text_bg = "#2b2b2b"

        self.configure(bg=panel_bg)

        for w in self._themed_widgets:
            if isinstance(w, (tk.Frame, tk.LabelFrame)):
                # верхні панелі трохи світліші за фон
                w.configure(bg=panel_bg)
            elif isinstance(w, tk.Label):
                w.configure(bg=panel_bg, fg=fg)
            elif isinstance(w, tk.Button):
                w.configure(
                    bg="#555555",
                    fg=fg,
                    activebackground="#666666",
                    activeforeground=fg,
                    relief="raised",
                )
            elif isinstance(w, tk.Entry):
                w.configure(bg=text_bg, fg=fg, insertbackground=fg)
            elif isinstance(w, tk.Text):
                w.configure(bg=text_bg, fg=fg, insertbackground=fg)
            elif isinstance(w, tk.Checkbutton):
                w.configure(
                    bg=panel_bg,
                    fg=fg,
                    activebackground=panel_bg,
                    activeforeground=fg,
                    selectcolor=panel_bg,
                )

        self._apply_dark_theme_to_ttk()

    def _on_theme_toggle(self):
        if self.var_dark.get():
            self._apply_dark_theme()
        else:
            self._apply_light_theme()

    # ---------- допоміжні методи ----------

    def _clear_fields(self):
        self.ent_title.delete(0, "end")
        self.ent_category.delete(0, "end")
        self.txt_content.delete("1.0", "end")
        self.tree.selection_remove(self.tree.selection())

    def _get_selected_id(self) -> Optional[int]:
        selection = self.tree.selection()
        if not selection:
            return None
        item_id = selection[0]
        values = self.tree.item(item_id, "values")
        if not values:
            return None
        return int(values[0])

    def _reset_filter(self):
        self.cmb_filter.set("")
        self.ent_search.delete(0, "end")
        self._refresh()

    def _update_filter_categories(self):
        notes = self.controller.get_notes()
        categories = sorted({n.category for n in notes if n.category})
        values = ["Усі"] + categories if categories else ["Усі"]
        current = self.cmb_filter.get()
        self.cmb_filter["values"] = values
        if current not in values:
            self.cmb_filter.set("Усі")

    def _get_filtered_notes(self) -> List[Note]:
        notes = self.controller.get_notes()

        # фільтр за категорією
        cat = self.cmb_filter.get()
        if cat and cat != "Усі":
            notes = [n for n in notes if n.category == cat]

        # пошук за темою
        query = self.ent_search.get().strip().lower()
        if query:
            notes = [n for n in notes if query in n.title.lower()]

        # сортування
        def key_id(n: Note):
            return n.id

        def key_title(n: Note):
            return n.title.lower()

        def key_category(n: Note):
            return n.category.lower()

        key_func = {
            "id": key_id,
            "title": key_title,
            "category": key_category,
        }.get(self.sort_column, key_id)

        notes = sorted(notes, key=key_func, reverse=not self.sort_ascending)
        return notes

    def _refresh(self):
        """Оновити таблицю згідно з фільтром / пошуком / сортуванням."""
        self.tree.delete(*self.tree.get_children())
        self._update_filter_categories()

        for note in self._get_filtered_notes():
            self.tree.insert("", "end", values=(note.id, note.title, note.category))

    # ---------- обробники подій ----------

    def _on_add(self):
        title = self.ent_title.get().strip()
        category = self.ent_category.get().strip()
        content = self.txt_content.get("1.0", "end").strip()

        if not title:
            messagebox.showwarning("Попередження", "Тема не може бути порожньою.")
            return

        self.controller.add_note(title, content, category)
        self._clear_fields()
        self._refresh()

    def _on_update(self):
        note_id = self._get_selected_id()
        if note_id is None:
            messagebox.showinfo("Інформація", "Оберіть нотатку для оновлення.")
            return

        title = self.ent_title.get().strip()
        category = self.ent_category.get().strip()
        content = self.txt_content.get("1.0", "end").strip()

        if not title:
            messagebox.showwarning("Попередження", "Тема не може бути порожньою.")
            return

        self.controller.edit_note(note_id, title, content, category)
        self._refresh()

    def _on_delete(self):
        note_id = self._get_selected_id()
        if note_id is None:
            messagebox.showinfo("Інформація", "Оберіть нотатку для видалення.")
            return

        if not messagebox.askyesno("Підтвердження", "Видалити вибрану нотатку?"):
            return

        self.controller.delete_note(note_id)
        self._clear_fields()
        self._refresh()

    def _on_undo(self):
        self.controller.undo()
        self._clear_fields()
        self._refresh()

    def _on_tree_select(self, event=None):
        note_id = self._get_selected_id()
        if note_id is None:
            return

        note = self.model.find_by_id(note_id)
        if note is None:
            return

        # заповнити поля
        self.ent_title.delete(0, "end")
        self.ent_title.insert(0, note.title)

        self.ent_category.delete(0, "end")
        self.ent_category.insert(0, note.category)

        self.txt_content.delete("1.0", "end")
        self.txt_content.insert("1.0", note.content)

    def _on_column_click(self, column: str):
        if self.sort_column == column:
            # змінюємо напрям
            self.sort_ascending = not self.sort_ascending
        else:
            self.sort_column = column
            self.sort_ascending = True
        self._refresh()

    def _on_closing(self):
        # модель й так зберігає файл після змін, але на всяк випадок
        self.model.save()
        self.destroy()


# ============================================================
# ENTRY POINT
# ============================================================


def main():
    model = NotesModel()
    invoker = Invoker()
    controller = NotesController(model, invoker)
    app = NoteManagerApp(controller, model)
    app.mainloop()


if __name__ == "__main__":
    main()
