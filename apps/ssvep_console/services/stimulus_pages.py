"""Page definitions for the 12-slot positive-image SSVEP speller.

Frequencies, phases, images and screen positions belong to slots.  Pages only
change the static label/action assigned to each slot.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Tuple


class PageId(str, Enum):
    EN1 = "EN1"
    EN2 = "EN2"
    EN3 = "EN3"
    NUM = "NUM"


class Action(str, Enum):
    INPUT = "INPUT"
    NEXT_PAGE = "NEXT_PAGE"
    PREV_PAGE = "PREV_PAGE"
    OPEN_NUMBERS = "OPEN_NUMBERS"
    OPEN_LETTERS = "OPEN_LETTERS"
    HOME = "HOME"
    SPACE = "SPACE"
    DELETE = "DELETE"
    CONFIRM = "CONFIRM"


@dataclass(frozen=True)
class PageEntry:
    """Meaning of one fixed stimulus slot on one page."""

    label: str
    action: Action = Action.INPUT
    value: str = ""


@dataclass(frozen=True)
class StimulusPage:
    page_id: PageId
    title: str
    entries: Tuple[PageEntry, ...]

    def __post_init__(self) -> None:
        if len(self.entries) != 12:
            raise ValueError(f"{self.page_id} must define exactly 12 slots")

    def entry(self, slot_index: int) -> PageEntry:
        if not 0 <= slot_index < 12:
            raise IndexError("slot_index must be between 0 and 11")
        return self.entries[slot_index]


def _char(value: str) -> PageEntry:
    return PageEntry(label=value, action=Action.INPUT, value=value)


PAGES: Dict[PageId, StimulusPage] = {
    PageId.EN1: StimulusPage(
        PageId.EN1,
        "英文 1/3",
        tuple(_char(c) for c in "ABCDEFGHIJ")
        + (
            PageEntry("下一页", Action.NEXT_PAGE),
            PageEntry("数字", Action.OPEN_NUMBERS),
        ),
    ),
    PageId.EN2: StimulusPage(
        PageId.EN2,
        "英文 2/3",
        tuple(_char(c) for c in "KLMNOPQRST")
        + (
            PageEntry("下一页", Action.NEXT_PAGE),
            PageEntry("数字", Action.OPEN_NUMBERS),
        ),
    ),
    PageId.EN3: StimulusPage(
        PageId.EN3,
        "英文 3/3",
        tuple(_char(c) for c in "UVWXYZ")
        + (
            PageEntry("空格", Action.SPACE),
            PageEntry("删除", Action.DELETE),
            PageEntry("上一页", Action.PREV_PAGE),
            PageEntry("确认", Action.CONFIRM),
            PageEntry("首页", Action.HOME),
            PageEntry("数字", Action.OPEN_NUMBERS),
        ),
    ),
    PageId.NUM: StimulusPage(
        PageId.NUM,
        "数字",
        tuple(_char(c) for c in "0123456789")
        + (
            PageEntry("删除", Action.DELETE),
            PageEntry("英文", Action.OPEN_LETTERS),
        ),
    ),
}


def get_page(page_id: PageId | str) -> StimulusPage:
    return PAGES[PageId(page_id)]


def page_labels(page_id: PageId | str) -> list[str]:
    return [entry.label for entry in get_page(page_id).entries]

