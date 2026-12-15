from pathlib import Path
html = (Path(__file__).parent / "static/index.html").read_text()
assert "⛅ ClearCast" in html
assert "btn-force-reload" not in html and "RELOAD" not in html
assert "loc-badge-text" not in html and "ALLENDALE, MI" not in html
assert "min-height: calc(var(--safe-top) + 72px)" in html
print("clearcast header tests pass")
