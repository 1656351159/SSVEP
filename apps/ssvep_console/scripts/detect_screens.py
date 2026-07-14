"""Detect how PsychoPy sees connected monitors."""
from __future__ import annotations

from psychopy import visual, monitors

print(f"PsychoPy reports {monitors.getAllMonitors()} monitors")
for i, name in enumerate(monitors.getAllMonitors()):
    mon = monitors.Monitor(name)
    size = mon.getSizePix()
    print(f"  screen={i}, name={name}, size={size}")

for i in range(4):
    try:
        win = visual.Window(fullscr=False, screen=i, size=(320, 200), color="gray", allowGUI=True)
        print(f"  Opened screen={i}, win.size={win.size}, pos={win.pos}")
        win.close()
    except Exception as e:
        print(f"  screen={i} failed: {e}")
