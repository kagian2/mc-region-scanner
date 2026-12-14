"""Double-click to open Region Scanner (no console window)."""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _main() -> None:
    try:
        from region_scanner.gui import launch
        launch()
    except Exception as exc:  # never die silently on a double-click
        log = os.path.join(HERE, "RegionScanner_error.log")
        try:
            with open(log, "w", encoding="utf-8") as fh:
                fh.write(traceback.format_exc())
        except OSError:
            log = "(could not be written)"
        try:
            import tkinter.messagebox as mb
            mb.showerror(
                "Region Scanner could not start",
                f"{exc}\n\n"
                "If a package is missing, double-click 'install.bat' once.\n\n"
                f"Full details were saved to:\n{log}",
            )
        except Exception:
            pass


if __name__ == "__main__":
    _main()
