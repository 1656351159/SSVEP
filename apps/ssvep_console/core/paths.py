"""Workspace paths shared by the desktop application and its services."""

from __future__ import annotations

import os
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = APP_ROOT.parents[1]
DATA_ROOT = Path(os.environ.get("SSVEP_DATA_ROOT", WORKSPACE_ROOT / "data")).resolve()
SESSIONS_DIR = DATA_ROOT / "sessions" / "ssvep_console"
CALIBRATIONS_DIR = DATA_ROOT / "calibrations"
LOGS_DIR = DATA_ROOT / "logs"
CONFIG_DIR = DATA_ROOT / "config"

