"""Mutable spelling state shared between controller and session service."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List

from services.stimulus_pages import Action, PageEntry, PageId, get_page


@dataclass
class SpellingState:
    """Mutable state for free-spelling mode."""

    text: str = ""
    accepted_count: int = 0
    rejected_count: int = 0
    last_accepted_at: float = 0.0
    timeline: List[Dict[str, Any]] = field(default_factory=list)
    cooldown_seconds: float = 1.5
    confidence_threshold: float = 0.75
    current_page: PageId = PageId.EN1
    confirmed_text: str = ""

    def accept(self, symbol: str, confidence: float, decision_ms: float) -> None:
        now = time.time()
        if now - self.last_accepted_at < self.cooldown_seconds:
            return
        self.text += symbol
        self.accepted_count += 1
        self.last_accepted_at = now
        self.timeline.append(
            {
                "action": "accept",
                "symbol": symbol,
                "confidence": confidence,
                "decision_ms": decision_ms,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def reject(self, confidence: float, reason: str) -> None:
        self.rejected_count += 1
        self.timeline.append(
            {
                "action": "reject",
                "confidence": confidence,
                "reason": reason,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def backspace(self) -> None:
        if self.text:
            removed = self.text[-1]
            self.text = self.text[:-1]
            self.timeline.append(
                {
                    "action": "backspace",
                    "removed": removed,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )

    def space(self) -> None:
        self.text += " "
        self.timeline.append(
            {
                "action": "space",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def clear(self) -> None:
        self.text = ""
        self.timeline.append(
            {
                "action": "clear",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def apply_slot(self, slot_index: int) -> PageEntry:
        """Apply the command assigned to a fixed slot on the current page."""
        entry = get_page(self.current_page).entry(slot_index)
        old_page = self.current_page

        if entry.action == Action.INPUT:
            self.text += entry.value
        elif entry.action == Action.SPACE:
            self.space()
        elif entry.action == Action.DELETE:
            self.backspace()
        elif entry.action == Action.NEXT_PAGE:
            self.current_page = {
                PageId.EN1: PageId.EN2,
                PageId.EN2: PageId.EN3,
                PageId.EN3: PageId.EN1,
            }.get(self.current_page, PageId.EN1)
        elif entry.action == Action.PREV_PAGE:
            self.current_page = {
                PageId.EN3: PageId.EN2,
                PageId.EN2: PageId.EN1,
            }.get(self.current_page, PageId.EN1)
        elif entry.action == Action.OPEN_NUMBERS:
            self.current_page = PageId.NUM
        elif entry.action in {Action.OPEN_LETTERS, Action.HOME}:
            self.current_page = PageId.EN1
        elif entry.action == Action.CONFIRM:
            self.confirmed_text = self.text

        self.timeline.append(
            {
                "action": entry.action.value.lower(),
                "slot_index": slot_index,
                "label": entry.label,
                "page_before": old_page.value,
                "page_after": self.current_page.value,
                "text": self.text,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        return entry

    def reset(self) -> None:
        self.text = ""
        self.accepted_count = 0
        self.rejected_count = 0
        self.last_accepted_at = 0.0
        self.timeline = []
        self.current_page = PageId.EN1
        self.confirmed_text = ""
