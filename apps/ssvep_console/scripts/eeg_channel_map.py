"""Canonical SSVEP channel name mapping for the EE225 / eego cap.

This maps standard 10-20 occipital names to the EEG_01..EEG_64 indices
used by the eego SDK. Adjust if your cap layout differs.
"""
from __future__ import annotations

SSVEP_CHANNEL_MAP = {
    "PZ": "EEG_32",
    "PO5": "EEG_29",
    "PO3": "EEG_30",
    "POZ": "EEG_31",
    "PO4": "EEG_33",
    "PO6": "EEG_34",
    "O1": "EEG_27",
    "OZ": "EEG_28",
    "O2": "EEG_35",
}

EEG_CHANNEL_LIST = list(SSVEP_CHANNEL_MAP.values())
