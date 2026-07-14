import os

from apps.ssvep_online import main


def test_windows_user_directory_fallback(monkeypatch):
    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\example")
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    main._ensure_windows_user_directories()
    assert os.environ["APPDATA"] == r"C:\Users\example\AppData\Roaming"
    assert os.environ["LOCALAPPDATA"] == r"C:\Users\example\AppData\Local"
