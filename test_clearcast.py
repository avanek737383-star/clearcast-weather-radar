from pathlib import Path
html = (Path(__file__).parent / "static/index.html").read_text()
# No in-app service-name header (shell window title names it)
assert 'id="header"' not in html and "⛅ ClearCast" not in html and "brand-title" not in html
assert "btn-force-reload" not in html and "RELOAD" not in html
assert "loc-badge-text" not in html and "ALLENDALE, MI" not in html
# Edge-to-edge: no centered fixed-width column
assert "max-width: 680px" not in html
assert "grid-template-areas" in html and "@media (min-width: 900px)" in html
assert "radar-card" in html and "hourly-card" in html and "outlook-card" in html
# Broken-window fix: map re-syncs to its container on any resize
assert "ResizeObserver" in html and "invalidateSize" in html
assert "orientationchange" in html and "visualViewport" in html
# Radar height follows the viewport/card, not a fixed 260px box
assert "overflow: hidden; height: 260px" not in html and "44dvh" in html
print("clearcast redesign tests pass")
