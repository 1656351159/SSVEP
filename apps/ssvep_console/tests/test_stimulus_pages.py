from services.spelling_state import SpellingState
from services.stimulus_pages import Action, PageId, get_page, page_labels


def test_every_page_has_twelve_slots():
    for page_id in PageId:
        assert len(get_page(page_id).entries) == 12


def test_english_page_navigation_and_input():
    state = SpellingState(cooldown_seconds=0)
    state.apply_slot(0)  # A
    state.apply_slot(10)  # EN1 -> EN2
    state.apply_slot(0)  # K
    state.apply_slot(10)  # EN2 -> EN3
    state.apply_slot(0)  # U
    assert state.text == "AKU"
    assert state.current_page == PageId.EN3


def test_number_mode_delete_and_return_to_letters():
    state = SpellingState(cooldown_seconds=0)
    state.apply_slot(11)  # NUM
    assert state.current_page == PageId.NUM
    state.apply_slot(2)  # 2
    state.apply_slot(0)  # 0
    state.apply_slot(10)  # DEL
    state.apply_slot(11)  # ABC
    assert state.text == "2"
    assert state.current_page == PageId.EN1


def test_space_delete_confirm_and_labels():
    state = SpellingState(cooldown_seconds=0, current_page=PageId.EN3)
    assert page_labels(PageId.EN3)[6:12] == ["空格", "删除", "上一页", "确认", "首页", "数字"]
    state.text = "HI"
    state.apply_slot(6)
    state.apply_slot(9)
    assert state.text == "HI "
    assert state.confirmed_text == "HI "
    state.apply_slot(7)
    assert state.text == "HI"


def test_invalid_slot_is_rejected():
    state = SpellingState()
    try:
        state.apply_slot(12)
    except IndexError:
        pass
    else:
        raise AssertionError("invalid slot must raise IndexError")


def test_navigation_entries_are_not_appended_as_text():
    state = SpellingState()
    entry = state.apply_slot(10)
    assert entry.action == Action.NEXT_PAGE
    assert state.text == ""
