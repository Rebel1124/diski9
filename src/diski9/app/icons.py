"""Professional vector icons for the Dash app (no emojis anywhere in the UI).

The icons are from the **Lucide** icon set (ISC licence, https://lucide.dev): one
consistent family, 24 x 24 grid, 2 px round strokes. They are bundled locally
(no runtime download) and drawn as CSS masks, so each icon takes the text colour
of its context (``currentColor``) and scales with the font size.

``assets/icons.css`` is generated from :data:`ICONS` by ``python -m
diski9.app.icons`` (a test checks the two stay in sync). Use :func:`icon` in
layouts; icons are decorative (``aria-hidden``) and always sit next to a text
label, so meaning never depends on the icon or its colour alone.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from dash import html

ICONS: dict[str, str] = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "minus": '<path d="M5 12h14"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
    "arrow-down": '<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>',
    "equal": '<line x1="5" x2="19" y1="9" y2="9"/><line x1="5" x2="19" y1="15" y2="15"/>',
    "arrow-right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "swap": '<path d="M8 3 4 7l4 4"/><path d="M4 7h16"/><path d="m16 21 4-4-4-4"/>'
    '<path d="M20 17H4"/>',
    "ban": '<circle cx="12" cy="12" r="10"/><path d="m4.9 4.9 14.2 14.2"/>',
    "lock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/>'
    '<path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "alert": '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/>'
    '<line x1="12" x2="12.01" y1="16" y2="16"/>',
    "circle-check": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="m9 11 3 3L22 4"/>',
    "circle-x": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/>'
    '<circle cx="12" cy="12" r="2"/>',
    "trophy": '<path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/>'
    '<path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/>'
    '<path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/>'
    '<path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/>',
    "medal": '<path d="M7.21 15 2.66 7.14a2 2 0 0 1 .13-2.2L4.4 2.8A2 2 0 0 1 6 2h12a2 2 0 0 1 '
    '1.6.8l1.6 2.14a2 2 0 0 1 .14 2.2L16.79 15"/><path d="M11 12 5.12 2.2"/>'
    '<path d="m13 12 5.88-9.8"/><path d="M8 7h8"/><circle cx="12" cy="17" r="5"/>'
    '<path d="M12 18v-2h-.5"/>',
    "layers": '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 '
    '0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 '
    '17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
    "scale": '<path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 '
    '8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/>'
    '<path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 '
    "0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 "
    '1z"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "send": '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5 5.5 5.5 0 0 1-5.5 '
    '5.5H11"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/>'
    '<path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
    "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "circle-user": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="10" r="3"/>'
    '<path d="M7 20.662V19a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v1.662"/>',
    "calculator": '<rect width="16" height="20" x="4" y="2" rx="2"/>'
    '<line x1="8" x2="16" y1="6" y2="6"/><line x1="16" x2="16" y1="14" y2="18"/>'
    '<path d="M16 10h.01"/><path d="M12 10h.01"/><path d="M8 10h.01"/><path d="M12 14h.01"/>'
    '<path d="M8 14h.01"/><path d="M12 18h.01"/><path d="M8 18h.01"/>',
    # Phase 7 achievements: three level emblems and the six badges (Lucide)
    "sprout": '<path d="M7 20h10"/><path d="M10 20c5.5-2.5.8-6.4 3-10"/><path d="M9.5 9.4c1.1.8 '
    '1.8 2.2 2.3 3.7-2 .4-3.5.4-4.8-.3-1.2-.6-2.3-1.9-3-4.2 2.8-.5 4.4 0 5.5.8z"/><path '
    'd="M14.1 6a7 7 0 0 0-1.1 4c1.9-.1 3.3-.6 4.3-1.4 1-1 1.6-2.3 1.7-4.6-2.7.1-4 1-4.9 2z"/>',
    "award": '<path d="m15.477 12.89 1.515 8.526a.5.5 0 0 1-.81.47l-3.58-2.687a1 1 0 0 0-1.197 '
    '0l-3.586 2.686a.5.5 0 0 1-.81-.469l1.514-8.526"/><circle cx="12" cy="8" r="6"/>',
    "crown": '<path d="M11.562 3.266a.5.5 0 0 1 .876 0L15.39 8.87a1 1 0 0 0 1.516.294L21.183 '
    "5.5a.5.5 0 0 1 .798.519l-2.834 10.246a1 1 0 0 1-.956.734H5.81a1 1 0 0 1-.957-.734L2.02 "
    '6.02a.5.5 0 0 1 .798-.519l4.276 3.664a1 1 0 0 0 1.516-.294z"/><path d="M5 21h14"/>',
    "landmark": '<line x1="3" x2="21" y1="22" y2="22"/><line x1="6" x2="6" y1="18" y2="11"/>'
    '<line x1="10" x2="10" y1="18" y2="11"/><line x1="14" x2="14" y1="18" y2="11"/>'
    '<line x1="18" x2="18" y1="18" y2="11"/><polygon points="12 2 20 7 4 7"/>',
    "mountain": '<path d="m8 3 4 8 5-5 5 15H2L8 3z"/>',
    "goal": '<path d="M12 13V2l8 4-8 4"/><path d="M20.561 10.222a9 9 0 1 1-12.55-5.29"/>'
    '<path d="M8.002 9.997a5 5 0 1 0 8.9 2.02"/>',
    # Phase 8 R4-D: the Credit Recovery tracker (Lucide "recycle")
    "recycle": '<path d="M7 19H4.815a1.83 1.83 0 0 1-1.57-.881 1.785 1.785 0 0 1-.004-1.784'
    'L7.196 9.5"/><path d="M11 19h8.203a1.83 1.83 0 0 0 1.556-.89 1.784 1.784 0 0 0 0-1.775'
    'l-1.226-2.12"/><path d="m14 16-3 3 3 3"/><path d="M8.293 13.596 7.196 9.5 3.1 10.598"/>'
    '<path d="m9.344 5.811 1.093-1.892A1.83 1.83 0 0 1 11.985 3a1.784 1.784 0 0 1 1.546.888'
    'l3.943 6.843"/><path d="m13.378 9.633 4.096 1.098 1.097-4.096"/>',
    # page and navigation icons (Diski 9 drawings in the Lucide style; owner-approved)
    "tactics": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="m6.5 6.5 3 3"/>'
    '<path d="m9.5 6.5-3 3"/><circle cx="16.5" cy="16.5" r="1.5"/>'
    '<path d="M8 13c0 3 2.5 3.5 5.5 3.5"/><path d="m12 14.8 1.6 1.7-1.6 1.7"/>',
    "goal-net": '<path d="M3 20V6h18v14"/><path d="M7 10h10"/><path d="m3 6 4 4"/>'
    '<path d="m21 6-4 4"/><path d="M7 10v10"/><path d="M17 10v10"/><path d="M12 10v10"/>',
    "cone": '<path d="M10.2 3h3.6l4.7 16H5.5Z"/><path d="M8.7 9h6.6"/><path d="M7.3 14h9.4"/>'
    '<path d="M3 21h18"/>',
    # a football (Diski 9 drawing in the Lucide style: 24 px grid, 2 px round strokes)
    "football": '<circle cx="12" cy="12" r="10"/>'
    '<path d="m12 7.5 4.3 3.1-1.6 5h-5.4l-1.6-5Z"/>'
    '<path d="M12 7.5V2"/><path d="m16.3 10.6 5.2-1.7"/><path d="m14.7 15.6 3.2 4.4"/>'
    '<path d="m9.3 15.6-3.2 4.4"/><path d="M7.7 10.6 2.5 8.9"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
    '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    # CP9.6-B/C: Match Lab stage navigation (Lucide "search" and "sliders-horizontal")
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "sliders": '<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/>'
    '<line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/>'
    '<line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/>'
    '<line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/>'
    '<line x1="16" x2="16" y1="18" y2="22"/>',
    # CP9.6-D refinement: Lucy's Chat | Talk selector (Lucide "message-circle" and "mic")
    "message": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
    "mic": '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>'
    '<path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/>',
    # CP7.2: computer opponents (Lucide "bot")
    "robot": '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/>'
    '<path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>',
}

ASSET = Path(__file__).parent / "assets" / "icons.css"


def svg(name: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="black" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        f"{ICONS[name]}</svg>"
    )


def css() -> str:
    lines = [
        "/* Generated by `python -m diski9.app.icons` from diski9/app/icons.py.",
        "   Lucide icons (ISC licence, https://lucide.dev), drawn as masks in currentColor. */",
        ".ic { display: inline-block; flex: none; width: 1.05em; height: 1.05em; "
        "vertical-align: -0.16em; background-color: currentColor; -webkit-mask: var(--ic) "
        "center / contain no-repeat; mask: var(--ic) center / contain no-repeat; }",
        ".ic-sm { width: .9em; height: .9em; vertical-align: -0.1em; }",
        ".ic-lg { width: 1.35em; height: 1.35em; vertical-align: -0.28em; }",
    ]
    root = " ".join(f'--ic-{name}: url("data:image/svg+xml,{quote(svg(name))}");' for name in ICONS)
    lines.append(f":root {{ {root} }}")
    for name in ICONS:
        lines.append(f".ic-{name} {{ --ic: var(--ic-{name}); }}")
    return "\n".join(lines) + "\n"


def icon(name: str, extra: str = "") -> html.Span:
    """A decorative icon (``aria-hidden``); pair it with visible text."""
    if name not in ICONS:
        raise KeyError(f"unknown icon {name!r}")
    return html.Span(className=f"ic ic-{name} {extra}".strip(), **{"aria-hidden": "true"})


if __name__ == "__main__":  # pragma: no cover - regenerates the stylesheet
    ASSET.write_text(css())
    print(f"wrote {ASSET}")
