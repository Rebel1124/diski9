"""Page and navigation icons (owner-approved after CP3B): one decorative icon per main
page, beside the navigation label and the page title."""

from __future__ import annotations

from pathlib import Path

from diski9.app import icons
from diski9.app.challenge import callbacks as cb

CSS = (Path(icons.__file__).parent / "assets" / "style.css").read_text()
EXPECTED = {"/": "shield", "/lab": "tactics", "/challenge/me": "goal-net",
            "/learn": "cone", "/leaderboards": "trophy"}  # fmt: skip


def test_each_main_page_has_its_icon_from_the_bundled_set():
    assert {href: cb.NAV_ICON[href] for href, _ in cb.NAV} == EXPECTED
    assert set(EXPECTED.values()) <= set(icons.ICONS)
    assert icons.ASSET.read_text() == icons.css()  # the generated stylesheet is current


def test_navigation_links_keep_labels_destinations_and_active_state():
    for path in ("/", "/lab", "/challenge/me", "/learn", "/leaderboards"):
        links = cb.nav_links(path)
        assert [(link.href, link.children[1]) for link in links] == list(cb.NAV)
        assert [link.className for link in links if link.className.endswith(" on")] == [
            "nav-link on"]  # fmt: skip
        for link in links:
            ic = link.children[0]
            assert ic.className == f"ic ic-{EXPECTED[link.href]} nav-ic"
            assert getattr(ic, "aria-hidden") == "true"  # decorative: the label is read


def test_icon_sizes_colours_and_tablet_rule():
    assert ".nav-link .nav-ic { width: 16px; height: 16px;" in CSS
    assert "gap: 6px" in CSS.split(".nav-link { display: inline-flex")[1].split("}")[0]
    assert ".page-head .ch-h1 .page-ic { width: 26px; height: 26px; color: var(--brand);" in CSS
    tablet = CSS.split("@media (min-width: 481px) and (max-width: 1023px) {\n  .nav-link .nav-ic")
    assert len(tablet) == 2 and tablet[1].lstrip().startswith("{ display: none; }")
