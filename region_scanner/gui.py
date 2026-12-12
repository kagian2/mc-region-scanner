"""A tkinter/ttk graphical interface for the region scanner.

The scan runs on a background thread so the UI stays responsive; progress and
results are handed back to the Tk main loop through a thread-safe queue polled
with ``after``. Results land in a sortable table from which ``/tp`` commands
can be copied, and can be exported to CSV.
"""

from __future__ import annotations

import csv
import queue
import re
import threading
import tkinter as tk
from multiprocessing import cpu_count
from tkinter import filedialog, messagebox, ttk

from region_scanner.models import Match
from region_scanner.region import find_region_files
from region_scanner.scanner import scan_regions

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

    def __init__(self, root: tk.Tk) -> None:
        """Build the window.

        Args:
            root: The Tk root this UI is mounted on.
        """
        self.root = root
        self.root.title("Minecraft Region Scanner")
        self.root.geometry("920x620")

        self.queue: queue.Queue[tuple] = queue.Queue()
        self.matches: list[Match] = []
        self._sort_reverse: dict[str, bool] = {}
        self._worker: threading.Thread | None = None

        self._build_widgets()

    # -- UI construction -------------------------------------------------
    def _build_widgets(self) -> None:
        pad = {"padx": 6, "pady": 4}
        form = ttk.Frame(self.root)
        form.pack(fill="x", **pad)
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="Region folder:").grid(row=0, column=0, sticky="w")
        self.folder_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.folder_var).grid(row=0, column=1, sticky="ew")
        ttk.Button(form, text="Browse...", command=self._pick_folder).grid(
            row=0, column=2, sticky="e"
        )

        ttk.Label(form, text="Target items:").grid(row=1, column=0, sticky="w")
        self.items_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.items_var).grid(row=1, column=1, sticky="ew")
        preset = ttk.Combobox(form, values=PRESET_ITEMS, state="readonly", width=22)
        preset.set("add preset...")
        preset.grid(row=1, column=2, sticky="e")
        preset.bind("<<ComboboxSelected>>", lambda e: self._add_preset(preset))

        opts = ttk.Frame(form)
        opts.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(opts, text="Workers:").pack(side="left")
        self.workers_var = tk.IntVar(value=cpu_count())
        ttk.Spinbox(
            opts, from_=1, to=max(1, cpu_count()), textvariable=self.workers_var, width=5
        ).pack(side="left", padx=(2, 12))
        self.loose_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Loose match", variable=self.loose_var).pack(side="left")

        bar = ttk.Frame(self.root)
        bar.pack(fill="x", **pad)
        self.scan_button = ttk.Button(bar, text="Scan", command=self._start_scan)
        self.scan_button.pack(side="left")
        ttk.Button(bar, text="Copy /tp", command=self._copy_selected).pack(
            side="left", padx=6
        )
        ttk.Button(bar, text="Export CSV...", command=self._export_csv).pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True, padx=6)
        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(bar, textvariable=self.status_var, width=24, anchor="e").pack(
            side="right"
        )

        table = ttk.Frame(self.root)
        table.pack(fill="both", expand=True, **pad)
        headings = {
            "x": "X",
            "y": "Y",
            "z": "Z",
            "container": "Container",
            "items": "Items",
            "region": "Region",
        }
        self.tree = ttk.Treeview(table, columns=self.COLUMNS, show="headings")
        for col in self.COLUMNS:
            self.tree.heading(
                col, text=headings[col], command=lambda c=col: self._sort_by(c)
            )
            self.tree.column(col, width=90 if col in ("x", "y", "z") else 200, anchor="w")
        vsb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self._copy_selected())

    # -- Event handlers --------------------------------------------------
    def _pick_folder(self) -> None:
        folder = filedialog.askdirectory(title="Select the world's region folder")
        if folder:
            self.folder_var.set(folder)

    def _add_preset(self, combo: ttk.Combobox) -> None:
        value = combo.get()
        if value and value != "add preset...":
            items = parse_items(self.items_var.get())
            if value not in items:
                items.append(value)
            self.items_var.set(" ".join(items))
        combo.set("add preset...")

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

    def _selected_matches(self) -> list[Match]:
        rows = self.tree.get_children()
        index_by_item = {item: i for i, item in enumerate(rows)}
        return [self.matches[index_by_item[item]] for item in self.tree.selection()]

    def _copy_selected(self) -> None:
        selected = self._selected_matches()
        if not selected:
            return
        text = "\n".join(m.tp_command() for m in selected)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set(f"Copied {len(selected)} /tp")

    def _export_csv(self) -> None:
        if not self.matches:
            messagebox.showinfo("Nothing to export", "Run a scan first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return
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
                        match.tp_command(),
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


def launch() -> None:
    """Create the Tk root and run the GUI event loop."""
    root = tk.Tk()
    ScannerGUI(root)
    root.mainloop()


if __name__ == "__main__":  # pragma: no cover
    launch()
