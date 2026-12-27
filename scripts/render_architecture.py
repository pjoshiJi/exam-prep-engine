"""Render assets/architecture.html -> assets/architecture.svg (standalone) + assets/architecture.png."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright  # noqa: E402
from src.charts import launch_browser  # noqa: E402

A = Path(__file__).resolve().parents[1] / "assets"
src = (A / "architecture.html").read_text()
css = re.search(r"<style>(.*?)</style>", src, re.S).group(1)
svg = re.search(r"<svg.*?</svg>", src, re.S).group(0)
svg_css = "\n".join(l for l in css.splitlines() if l.strip().startswith(".") and not l.strip().startswith((".frame", ".scroll")))
(A / "architecture.svg").write_text(svg.replace("<defs>", f"<style>{svg_css}</style><defs>", 1).replace(
    'xmlns="http://www.w3.org/2000/svg"', 'xmlns="http://www.w3.org/2000/svg" width="960" height="272"', 1))
scale = float(sys.argv[1]) if len(sys.argv) > 1 else 2
with sync_playwright() as p:
    b = launch_browser(p)
    pg = b.new_page(device_scale_factor=scale, viewport={"width": 1040, "height": 500})
    pg.goto((A / "architecture.html").as_uri())
    pg.wait_for_timeout(300)
    pg.locator("main").screenshot(path=str(A / "architecture.png"))
    b.close()
print("ok")
