"""Catalog tests - plain Python, no QGIS needed: python -m pytest tests"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "basemap"))

import catalog as cat  # noqa: E402  (imported as a plain module, no QGIS)


def test_bundled_catalog_is_valid():
    c = cat.Catalog()
    assert c.warnings == []
    ids = [b.id for b in c.basemaps]
    assert len(ids) == len(set(ids)), "duplicate ids"
    assert len(ids) >= 12


def test_default_imagery_excludes_blue_marble():
    c = cat.Catalog()
    assert c.get("nasa_blue_marble") is None
    assert [b.id for b in c.in_category("imagery")] == [
        "esri_imagery", "esri_imagery_hybrid", "esri_imagery_clarity", "eox_s2cloudless"
    ]


def test_every_basemap_has_attribution_and_https():
    for b in cat.Catalog().basemaps:
        assert b.attribution, b.id
        for layer in b.layers:
            target = layer.url or layer.style_url
            assert target.startswith("https://"), b.id
            assert layer.attribution, (b.id, layer.title)


def test_keyed_entries_use_placeholder():
    c = cat.Catalog()
    for b in c.basemaps:
        has_placeholder = any(layer.needs_key() for layer in b.layers)
        assert bool(b.key) == has_placeholder, b.id
    assert c.key_providers() == ["carto", "maptiler"]
    assert c.providers["carto"]["key_url"].startswith("https://")


def test_esri_entries_credit_esri():
    for b in cat.Catalog().basemaps:
        if b.provider_id == "esri":
            for layer in b.layers:
                assert layer.attribution.startswith("Powered by Esri"), b.id


def test_keyless_first_within_category():
    c = cat.Catalog()
    for cat_id, _ in c.categories:
        flags = [bool(b.key) for b in c.in_category(cat_id)]
        assert flags == sorted(flags), cat_id


def test_user_file_adds_overrides_and_hides(tmp_path):
    user = {
        "providers": {"company": {"name": "My Company"}},
        "categories": [{"id": "custom", "name": "Custom"}],
        "basemaps": [
            {"id": "osm_standard", "hidden": True},
            {"id": "esri_topo", "name": "Topo (renamed)", "category": "topographic",
             "provider": "esri",
             "layers": [{"type": "xyz", "url": "https://example.com/{z}/{x}/{y}.png",
                         "attribution": "x"}]},
            {"id": "company_ortho", "name": "Company Ortho", "category": "custom",
             "provider": "company",
             "layers": [{"type": "xyz", "url": "https://tiles.example.com/{z}/{x}/{y}.jpg",
                         "zmax": 21, "attribution": "Example Ltd."}]},
            {"id": "broken", "name": "Broken", "category": "nope", "provider": "esri",
             "layers": [{"type": "xyz", "url": "https://x"}]},
        ],
    }
    path = tmp_path / "user_basemaps.json"
    path.write_text(json.dumps(user), encoding="utf-8")
    c = cat.Catalog(user_path=str(path))
    assert c.get("osm_standard") is None
    assert c.get("esri_topo").name == "Topo (renamed)"
    ortho = c.get("company_ortho")
    assert ortho.provider_name == "My Company" and ortho.layers[0].zmax == 21
    assert ("custom", "Custom") in c.categories
    assert any(w.startswith("broken") for w in c.warnings)


def test_bad_user_file_is_a_warning_not_a_crash(tmp_path):
    path = tmp_path / "user_basemaps.json"
    path.write_text("{not json", encoding="utf-8")
    c = cat.Catalog(user_path=str(path))
    assert c.warnings and c.get("esri_imagery") is not None


def test_tooltip_escapes_html():
    b = cat.Catalog().get("esri_imagery")
    tip = b.tooltip()
    assert "<b>Imagery</b>" in tip and "Esri" in tip
