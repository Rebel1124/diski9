"""CP9.8 CI #246 correction: optional-SDK detection tells ABSENT from BROKEN.

An absent optional package skips its tests; an installed but broken one must fail loudly,
never be mistaken for an absent optional dependency."""

from __future__ import annotations

import sys

import pytest

from tests.optional_sdk import installed


def test_an_absent_package_and_an_absent_parent_are_not_installed():
    assert installed("diski9_no_such_pkg") is False
    assert installed("diski9_no_such_pkg.plugins.deepgram") is False  # parent absent: no raise
    assert installed("json") is True and installed("json.decoder") is True


def test_an_installed_but_broken_package_raises_instead_of_skipping(tmp_path, monkeypatch):
    pkg = tmp_path / "diski9_broken_sdk"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("raise ImportError('broken install')\n")
    (pkg / "plugins.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "diski9_broken_sdk", raising=False)
    assert installed("diski9_broken_sdk") is True  # present: its tests are not skipped
    with pytest.raises(ImportError, match="broken install"):
        installed("diski9_broken_sdk.plugins")  # importing the parent fails loudly
