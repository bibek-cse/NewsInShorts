import yaml
from newsinshorts import ROOT, footage


def test_credited_local_archives():
    page = (ROOT / "web/site/index.html").read_text()
    for entry in yaml.safe_load((ROOT / "config/footage.yaml").read_text()):
        assert entry["file"] not in page and entry["url"] not in page
        assert (ROOT / "assets/archive" / entry["file"]).is_file()
        assert footage.match(dict(hook="", sources=[dict(title=entry["phrases"][0])])) == entry
        assert entry["credit"] and entry["terms"]


def test_bundled_wire_does_not_download(monkeypatch):
    def no_download(story):
        raise AssertionError(story)
    monkeypatch.setattr(footage, "discover", no_download)
    items = [dict(title=x) for x in ("ChatGPT", "Durga Puja", "Living root bridges", "Federal Reserve Board")]
    footage.enrich_wire(items, float("inf"))
    assert all("archive_clip" not in x for x in items)
