"""The web UI is plain static files; make sure index.html only references files that exist."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "frontend_web"


def test_index_references_exist():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    refs = re.findall(r'(?:src|href)="(/[^"]+)"', html)
    local = [r for r in refs if not r.startswith("//")]
    assert local, "index.html should reference local assets"
    for ref in local:
        assert (WEB / ref.lstrip("/")).is_file(), f"missing asset: {ref}"


def test_every_page_module_is_loaded_and_registered():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for js in (WEB / "js").glob("p_*.js"):
        assert f"/js/{js.name}" in html, f"{js.name} is not loaded by index.html"
        name = js.stem[2:]
        assert f"FS.pages.{name}" in js.read_text(encoding="utf-8")


def test_logo_is_valid_svg():
    svg = (WEB / "assets" / "logo.svg").read_text(encoding="utf-8")
    assert svg.lstrip().startswith("<svg") and svg.rstrip().endswith("</svg>")
