"""A tkinter/ttk graphical interface for the region scanner.

The window has two tabs:

* **Scan** -- pick a folder, enter/choose items, set workers and matching mode,
  run the scan with a live progress bar, and browse a sortable results table
  with copyable ``/tp`` commands and CSV export.
* **Settings** -- edit every persisted option and manage named item presets.

All options live in the same JSON config the CLI uses (see
:mod:`region_scanner.config`). The window remembers its size and the last
folder between runs. The scan runs on a background thread so the UI stays
responsive; progress and results are handed back to the Tk main loop through a
thread-safe queue polled with ``after``.
"""

from __future__ import annotations

import csv
import queue
import re
import threading
import tkinter as tk
from multiprocessing import cpu_count
from tkinter import filedialog, messagebox, ttk
from typing import Any

from region_scanner import config
from region_scanner.models import Match
from region_scanner.region import find_region_files
from region_scanner.scanner import scan_regions
from region_scanner.theming import ThemeManager, enable_hidpi

_SPLIT = re.compile(r"[\s,]+")

#: A few common targets offered as one-click presets in the GUI.
PRESET_ITEMS = [
    "totem_of_undying",
    "mace",
    "enchanted_golden_apple",
    "trial_key",
    "netherite_ingot",
    "elytra",
]


def parse_items(text: str) -> list[str]:
    """Split a free-form items string into a de-duplicated list.

    Args:
        text: Comma- or whitespace-separated item names.

    Returns:
        Item names in first-seen order with duplicates removed.
    """
    seen: list[str] = []
    for token in _SPLIT.split(text.strip()):
        if token and token not in seen:
            seen.append(token)
    return seen


class ScannerGUI:
    """The main application window."""

    COLUMNS = ("x", "y", "z", "container", "items", "region")
    HEADINGS = {
        "x": "X",
        "y": "Y",
        "z": "Z",
        "container": "Container",
        "items": "Items",
        "region": "Region",
    }

    def __init__(self, root: tk.Tk) -> None:
        """Build the window.

        Args:
            root: The Tk root this UI is mounted on.
        """
        self.root = root
        self.settings: dict[str, Any] = config.load_settings()
        config.ensure_user_config()

        self.root.title("Minecraft Region Scanner")
        window = self.settings.get("window") or {}
        width = int(window.get("width", 940))
        height = int(window.get("height", 640))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(760, 520)

        self.queue: queue.Queue[tuple] = queue.Queue()
        self.matches: list[Match] = []
        self._sort_reverse: dict[str, bool] = {}
        self._worker: threading.Thread | None = None

        self._apply_theme()
        self._build_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # -- Styling ---------------------------------------------------------
    def _apply_theme(self) -> None:
        self.theme = ThemeManager(
            self.root, initial=self.settings.get("theme", "Light")
        )

    def _on_theme_change(self, _event: object = None) -> None:
        """Apply and persist the chosen colour theme."""
        name = self.theme_var.get()
        self.theme.apply(name)
        self.settings["theme"] = name
        config.save_settings(self.settings)

    # -- UI construction -------------------------------------------------
    def _build_widgets(self) -> None:
        header = ttk.Frame(self.root, padding=(8, 8, 8, 0))
        header.pack(fill="x")
        ttk.Label(header, text="Minecraft Region Scanner",
                  style="Heading.TLabel").pack(side="left")
        ttk.Label(header, text="Theme:").pack(side="left", padx=(16, 4))
        self.theme_var = tk.StringVar(value=self.theme.current)
        theme_box = ttk.Combobox(header, textvariable=self.theme_var, state="readonly",
                                 width=14, values=self.theme.names())
        theme_box.pack(side="left")
        theme_box.bind("<<ComboboxSelected>>", self._on_theme_change)

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.scan_tab = ttk.Frame(notebook)
        self.settings_tab = ttk.Frame(notebook)
        notebook.add(self.scan_tab, text="  Scan  ")
        notebook.add(self.settings_tab, text="  Settings  ")
        self._build_scan_tab(self.scan_tab)
        self._build_settings_tab(self.settings_tab)
        # Re-apply so plain tk widgets (e.g. the preset Listbox) get themed.
        self.theme.apply(self.theme.current)

    def _build_scan_tab(self, parent: ttk.Frame) -> None:
        pad = {"padx": 6, "pady": 4}
        form = ttk.Frame(parent)
        form.pack(fill="x", **pad)
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="Region folder:").grid(row=0, column=0, sticky="w")
        self.folder_var = tk.StringVar(
            value=self.settings.get("last_folder") or self.settings.get("region_dir") or ""
        )
        ttk.Entry(form, textvariable=self.folder_var).grid(row=0, column=1, sticky="ew")
        ttk.Button(form, text="Browse...", command=self._pick_folder).grid(
            row=0, column=2, sticky="e"
        )

        ttk.Label(form, text="Target items:").grid(row=1, column=0, sticky="w")
        self.items_var = tk.StringVar(value=" ".join(self.settings.get("items", [])))
        ttk.Entry(form, textvariable=self.items_var).grid(row=1, column=1, sticky="ew")
        self.preset_box = ttk.Combobox(form, state="readonly", width=22)
        self.preset_box.grid(row=1, column=2, sticky="e")
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self._load_preset_into_scan())
        self._refresh_preset_box()

        quick = ttk.Frame(form)
        quick.grid(row=2, column=1, columnspan=2, sticky="w")
        ttk.Label(quick, text="Quick add:").pack(side="left")
        for item in PRESET_ITEMS:
            ttk.Button(
                quick, text=item, width=max(6, len(item)), command=lambda i=item: self._add_item(i)
            ).pack(side="left", padx=1)

        opts = ttk.Frame(form)
        opts.grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(opts, text="Workers:").pack(side="left")
        default_workers = self.settings.get("workers") or cpu_count()
        self.workers_var = tk.IntVar(value=int(default_workers))
        ttk.Spinbox(
            opts, from_=1, to=max(1, cpu_count()), textvariable=self.workers_var, width=5
        ).pack(side="left", padx=(2, 12))
        self.loose_var = tk.BooleanVar(value=bool(self.settings.get("loose", False)))
        ttk.Checkbutton(opts, text="Loose match", variable=self.loose_var).pack(side="left")

        bar = ttk.Frame(parent)
        bar.pack(fill="x", **pad)
        self.scan_button = ttk.Button(
            bar, text="Scan", style="Accent.TButton", command=self._start_scan
        )
        self.scan_button.pack(side="left")
        ttk.Button(bar, text="Copy /tp", command=self._copy_selected).pack(side="left", padx=6)
        ttk.Button(bar, text="Export CSV...", command=self._export_csv).pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True, padx=6)
        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(bar, textvariable=self.status_var, width=24, anchor="e").pack(side="right")

        table = ttk.Frame(parent)
        table.pack(fill="both", expand=True, **pad)
        self.tree = ttk.Treeview(
            table, columns=self.COLUMNS, show="headings", selectmode="extended"
        )
        for col in self.COLUMNS:
            self.tree.heading(col, text=self.HEADINGS[col], command=lambda c=col: self._sort_by(c))
            self.tree.column(col, width=80 if col in ("x", "y", "z") else 200, anchor="w")
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self._copy_selected())

    def _build_settings_tab(self, parent: ttk.Frame) -> None:
        pad = {"padx": 8, "pady": 4}

        general = ttk.LabelFrame(parent, text="Defaults")
        general.pack(fill="x", **pad)
        general.columnconfigure(1, weight=1)

        self.set_region_dir = tk.StringVar(value=self.settings.get("region_dir") or "")
        self.set_tp_selector = tk.StringVar(value=self.settings.get("tp_selector") or "@s")
        self.set_output = tk.StringVar(value=self.settings.get("output") or "table")
        self.set_output_file = tk.StringVar(value=self.settings.get("output_file") or "")
        self.set_exclude_containers = tk.StringVar(
            value=", ".join(self.settings.get("exclude_containers", []))
        )
        self.set_exclude_items = tk.StringVar(
            value=", ".join(self.settings.get("exclude_items", []))
        )
        self.set_workers = tk.StringVar(
            value=str(self.settings.get("workers") or "")
        )
        self.set_loose = tk.BooleanVar(value=bool(self.settings.get("loose", False)))
        self.set_progress = tk.BooleanVar(value=bool(self.settings.get("progress", True)))

        rows = [
            ("Default region folder:", self.set_region_dir, "folder"),
            ("Default workers (blank = all cores):", self.set_workers, "entry"),
            ("/tp selector:", self.set_tp_selector, "entry"),
            ("Output file (blank = screen):", self.set_output_file, "entry"),
            ("Exclude containers (comma sep):", self.set_exclude_containers, "entry"),
            ("Exclude items (comma sep):", self.set_exclude_items, "entry"),
        ]
        for r, (label, var, kind) in enumerate(rows):
            ttk.Label(general, text=label).grid(row=r, column=0, sticky="w", padx=4, pady=3)
            ttk.Entry(general, textvariable=var).grid(row=r, column=1, sticky="ew", padx=4)
            if kind == "folder":
                ttk.Button(
                    general,
                    text="Browse...",
                    command=lambda v=var: self._browse_into(v),
                ).grid(row=r, column=2, padx=4)

        line = ttk.Frame(general)
        line.grid(row=len(rows), column=0, columnspan=3, sticky="w", padx=4, pady=3)
        ttk.Label(line, text="Output format:").pack(side="left")
        ttk.Combobox(
            line,
            textvariable=self.set_output,
            values=("table", "csv", "json"),
            state="readonly",
            width=8,
        ).pack(side="left", padx=(4, 16))
        ttk.Checkbutton(line, text="Loose match", variable=self.set_loose).pack(side="left", padx=4)
        ttk.Checkbutton(line, text="Show progress", variable=self.set_progress).pack(
            side="left", padx=4
        )

        presets = ttk.LabelFrame(parent, text="Item presets")
        presets.pack(fill="both", expand=True, **pad)
        presets.columnconfigure(0, weight=1)
        presets.rowconfigure(0, weight=1)

        self.preset_list = tk.Listbox(presets, height=6)
        self.preset_list.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self.preset_list.bind("<<ListboxSelect>>", lambda e: self._show_selected_preset())
        psb = ttk.Scrollbar(presets, orient="vertical", command=self.preset_list.yview)
        self.preset_list.configure(yscrollcommand=psb.set)
        psb.grid(row=0, column=1, sticky="ns")

        editor = ttk.Frame(presets)
        editor.grid(row=1, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        editor.columnconfigure(1, weight=1)
        ttk.Label(editor, text="Name:").grid(row=0, column=0, sticky="w")
        self.preset_name_var = tk.StringVar()
        ttk.Entry(editor, textvariable=self.preset_name_var).grid(
            row=0, column=1, sticky="ew", padx=4
        )
        ttk.Label(editor, text="Items:").grid(row=1, column=0, sticky="w")
        self.preset_items_var = tk.StringVar()
        ttk.Entry(editor, textvariable=self.preset_items_var).grid(
            row=1, column=1, sticky="ew", padx=4
        )

        buttons = ttk.Frame(presets)
        buttons.grid(row=2, column=0, columnspan=2, sticky="w", padx=4, pady=4)
        ttk.Button(buttons, text="Save preset", command=self._save_preset).pack(side="left")
        ttk.Button(buttons, text="Delete preset", command=self._delete_preset).pack(
            side="left", padx=6
        )
        ttk.Button(buttons, text="Use in scan", command=self._use_preset_in_scan).pack(side="left")
        ttk.Button(buttons, text="From scan items", command=self._preset_from_scan).pack(
            side="left", padx=6
        )

        footer = ttk.Frame(parent)
        footer.pack(fill="x", **pad)
        ttk.Button(
            footer, text="Save settings", style="Accent.TButton", command=self._save_settings
        ).pack(side="left")
        ttk.Button(footer, text="Reload", command=self._reload_settings).pack(side="left", padx=6)
        self.settings_status = tk.StringVar(value=f"Config: {config.user_config_path()}")
        ttk.Label(footer, textvariable=self.settings_status, anchor="e").pack(
            side="right", fill="x", expand=True
        )

        self._refresh_preset_list()

    # -- Preset helpers --------------------------------------------------
    def _presets(self) -> dict[str, list[str]]:
        return self.settings.setdefault("presets", {})

    def _refresh_preset_box(self) -> None:
        names = sorted(self._presets())
        self.preset_box["values"] = ["load preset...", *names]
        self.preset_box.set("load preset...")

    def _refresh_preset_list(self) -> None:
        self.preset_list.delete(0, tk.END)
        for name in sorted(self._presets()):
            self.preset_list.insert(tk.END, name)
        self._refresh_preset_box()

    def _selected_preset_name(self) -> str | None:
        selection = self.preset_list.curselection()
        if not selection:
            return None
        return self.preset_list.get(selection[0])

    def _show_selected_preset(self) -> None:
        name = self._selected_preset_name()
        if name is None:
            return
        self.preset_name_var.set(name)
        self.preset_items_var.set(" ".join(self._presets().get(name, [])))

    def _save_preset(self) -> None:
        name = self.preset_name_var.get().strip()
        if not name:
            messagebox.showerror("Missing name", "Enter a preset name.")
            return
        items = parse_items(self.preset_items_var.get())
        if not items:
            messagebox.showerror("Missing items", "Enter at least one item.")
            return
        self._presets()[name] = items
        config.save_settings(self.settings)
        self._refresh_preset_list()
        self.settings_status.set(f"Saved preset '{name}'.")

    def _delete_preset(self) -> None:
        name = self.preset_name_var.get().strip() or self._selected_preset_name()
        if not name or name not in self._presets():
            return
        del self._presets()[name]
        config.save_settings(self.settings)
        self._refresh_preset_list()
        self.settings_status.set(f"Deleted preset '{name}'.")

    def _use_preset_in_scan(self) -> None:
        name = self.preset_name_var.get().strip() or self._selected_preset_name()
        if name and name in self._presets():
            self.items_var.set(" ".join(self._presets()[name]))

    def _preset_from_scan(self) -> None:
        self.preset_items_var.set(" ".join(parse_items(self.items_var.get())))

    def _load_preset_into_scan(self) -> None:
        name = self.preset_box.get()
        if name and name != "load preset..." and name in self._presets():
            self.items_var.set(" ".join(self._presets()[name]))
        self.preset_box.set("load preset...")

    # -- Settings persistence -------------------------------------------
    def _collect_settings(self) -> dict[str, Any]:
        workers_text = self.set_workers.get().strip()
        workers = int(workers_text) if workers_text.isdigit() else None
        self.settings["region_dir"] = self.set_region_dir.get().strip() or None
        self.settings["workers"] = workers
        self.settings["loose"] = bool(self.set_loose.get())
        self.settings["progress"] = bool(self.set_progress.get())
        self.settings["output"] = self.set_output.get()
        self.settings["output_file"] = self.set_output_file.get().strip() or None
        self.settings["tp_selector"] = self.set_tp_selector.get().strip() or "@s"
        self.settings["exclude_containers"] = parse_items(self.set_exclude_containers.get())
        self.settings["exclude_items"] = parse_items(self.set_exclude_items.get())
        self.settings["items"] = parse_items(self.items_var.get())
        return self.settings

    def _save_settings(self) -> None:
        path = config.save_settings(self._collect_settings())
        self.settings_status.set(f"Saved to {path}")

    def _reload_settings(self) -> None:
        self.settings = config.load_settings()
        self.set_region_dir.set(self.settings.get("region_dir") or "")
        self.set_workers.set(str(self.settings.get("workers") or ""))
        self.set_loose.set(bool(self.settings.get("loose", False)))
        self.set_progress.set(bool(self.settings.get("progress", True)))
        self.set_output.set(self.settings.get("output") or "table")
        self.set_output_file.set(self.settings.get("output_file") or "")
        self.set_tp_selector.set(self.settings.get("tp_selector") or "@s")
        self.set_exclude_containers.set(", ".join(self.settings.get("exclude_containers", [])))
        self.set_exclude_items.set(", ".join(self.settings.get("exclude_items", [])))
        self._refresh_preset_list()
        self.settings_status.set("Reloaded from disk.")

    # -- Event handlers --------------------------------------------------
    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select the world's region folder")
        if folder:
            self.folder_var.set(folder)

    def _browse_into(self, var: tk.StringVar) -> None:
        folder = filedialog.askdirectory(title="Select a folder")
        if folder:
            var.set(folder)

    def _add_item(self, item: str) -> None:
        items = parse_items(self.items_var.get())
        if item not in items:
            items.append(item)
        self.items_var.set(" ".join(items))

    def _start_scan(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        folder = self.folder_var.get().strip()
        items = parse_items(self.items_var.get())
        if not folder:
            messagebox.showerror("Missing folder", "Please choose a region folder.")
            return
        if not items:
            messagebox.showerror("Missing items", "Please enter at least one item.")
            return
        try:
            region_files = find_region_files(folder)
        except NotADirectoryError as exc:
            messagebox.showerror("Invalid folder", str(exc))
            return
        if not region_files:
            messagebox.showerror("No regions", "No .mca files found in that folder.")
            return

        self.tree.delete(*self.tree.get_children())
        self.matches = []
        self.progress.configure(maximum=len(region_files), value=0)
        self.status_var.set(f"0/{len(region_files)}")
        self.scan_button.configure(state="disabled")

        self._worker = threading.Thread(
            target=self._run_scan,
            args=(region_files, items, int(self.workers_var.get()), self.loose_var.get()),
            daemon=True,
        )
        self._worker.start()
        self.root.after(100, self._poll_queue)

    def _run_scan(
        self, region_files: list[str], items: list[str], workers: int, loose: bool
    ) -> None:
        """Background-thread body: run the scan and push updates to the queue."""
        try:
            matches = scan_regions(
                region_files,
                items,
                workers=workers,
                loose=loose,
                exclude_containers=self.settings.get("exclude_containers", []),
                exclude_items=self.settings.get("exclude_items", []),
                progress=lambda done, total, path: self.queue.put(("progress", done, total)),
            )
            self.queue.put(("done", matches))
        except Exception as exc:  # pragma: no cover - surfaced in the UI
            self.queue.put(("error", str(exc)))

    def _poll_queue(self) -> None:
        try:
            while True:
                message = self.queue.get_nowait()
                kind = message[0]
                if kind == "progress":
                    _, done, total = message
                    self.progress.configure(value=done)
                    self.status_var.set(f"{done}/{total}")
                elif kind == "done":
                    self._finish(message[1])
                    return
                elif kind == "error":
                    self.scan_button.configure(state="normal")
                    self.status_var.set("Error.")
                    messagebox.showerror("Scan failed", message[1])
                    return
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _finish(self, matches: list[Match]) -> None:
        matches.sort(key=lambda m: (m.region_file, m.x, m.y, m.z))
        self.matches = matches
        self._populate_tree()
        self.scan_button.configure(state="normal")
        self.status_var.set(f"Found {len(matches)}")

    def _populate_tree(self) -> None:
        """Repopulate the tree from ``self.matches`` without re-sorting."""
        for match in self.matches:
            self.tree.insert(
                "",
                "end",
                values=(
                    match.x,
                    match.y,
                    match.z,
                    match.container_id,
                    ", ".join(match.items),
                    match.region_file,
                ),
            )

    def _selected_matches(self) -> list[Match]:
        rows = self.tree.get_children()
        index_by_item = {item: i for i, item in enumerate(rows)}
        return [self.matches[index_by_item[item]] for item in self.tree.selection()]

    def _copy_selected(self) -> None:
        selected = self._selected_matches() or self.matches
        if not selected:
            return
        selector = self.settings.get("tp_selector") or "@s"
        text = "\n".join(m.tp_command(selector) for m in selected)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set(f"Copied {len(selected)} /tp")

    def _export_csv(self) -> None:
        if not self.matches:
            messagebox.showinfo("Nothing to export", "Run a scan first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        selector = self.settings.get("tp_selector") or "@s"
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["x", "y", "z", "container_id", "items", "region_file", "tp_command"])
            for match in self.matches:
                writer.writerow(
                    [
                        match.x,
                        match.y,
                        match.z,
                        match.container_id,
                        ", ".join(match.items),
                        match.region_file,
                        match.tp_command(selector),
                    ]
                )
        self.status_var.set(f"Exported {len(self.matches)}")

    def _sort_by(self, column: str) -> None:
        reverse = not self._sort_reverse.get(column, False)
        self._sort_reverse[column] = reverse

        def key(match: Match):
            if column in ("x", "y", "z"):
                return getattr(match, column)
            if column == "container":
                return match.container_id
            if column == "region":
                return match.region_file
            if column == "items":
                return ", ".join(match.items)
            return getattr(match, column)

        self.matches.sort(key=key, reverse=reverse)
        self.tree.delete(*self.tree.get_children())
        self._populate_tree()

    def _on_close(self) -> None:
        """Persist window size and last folder, then close."""
        try:
            self.settings["window"] = {
                "width": self.root.winfo_width(),
                "height": self.root.winfo_height(),
            }
            self.settings["last_folder"] = self.folder_var.get().strip() or None
            config.save_settings(self.settings)
        except Exception:  # pragma: no cover - never block closing on save
            pass
        self.root.destroy()


def launch() -> None:
    """Create the Tk root and run the GUI event loop."""
    enable_hidpi()
    root = tk.Tk()
    ScannerGUI(root)
    root.mainloop()


if __name__ == "__main__":  # pragma: no cover
    launch()
