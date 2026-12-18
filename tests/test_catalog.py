"""Catalog & helper tests - plain Python, no QGIS needed: python -m pytest tests"""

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
    assert len(ids) == 37
    assert [cid for cid, _ in c.categories] == [
        "imagery", "streets", "canvas", "topographic", "thematic", "overlays"
    ]


def test_default_imagery_excludes_blue_marble_and_maptiler_satellite():
    c = cat.Catalog()
    assert c.get("nasa_blue_marble") is None
    assert c.get("maptiler_satellite") is None
    imagery_ids = [b.id for b in c.in_category("imagery")]
    assert imagery_ids == [
        "esri_imagery", "esri_imagery_hybrid", "esri_imagery_clarity", "eox_s2cloudless"
    ]


def test_every_basemap_has_attribution_and_https():
    for b in cat.Catalog().basemaps:
        assert b.attribution, b.id
        for layer in b.layers:
            target = layer.url or layer.style_url
            assert target.startswith("https://"), (b.id, layer.type)
            assert layer.attribution, (b.id, layer.title)


def test_keyed_entries_use_placeholder():
    c = cat.Catalog()
    for b in c.basemaps:
        has_placeholder = any(layer.needs_key() for layer in b.layers)
        assert bool(b.key) == has_placeholder, b.id
    assert set(c.key_providers()) == {"carto", "maptiler", "protomaps"}
    for prov_id in c.key_providers():
        assert c.providers[prov_id]["key_url"].startswith("https://"), prov_id
    thumb_dir = os.path.join(ROOT, "basemap", "data", "thumbnails")
    for b in c.basemaps:
        if b.key:
            assert os.path.exists(os.path.join(thumb_dir, b.id + ".png")), f"missing bundled preview for {b.id}"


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


def test_overlays_and_no_regional():
    c = cat.Catalog()
    overlays = c.in_category("overlays")
    assert len(overlays) == 5
    assert all(b.is_overlay for b in overlays)
    assert "regional" not in [cid for cid, _ in c.categories]


def test_versatiles_has_no_imagery():
    c = cat.Catalog()
    vt = [b for b in c.basemaps if b.provider_id == "versatiles"]
    assert {b.id for b in vt} == {"versatiles_colorful", "versatiles_gray"}
    assert all(b.category != "imagery" for b in vt)


def test_live_terrarium_dem_and_protomaps_present():
    c = cat.Catalog()
    hs = c.get("mapterhorn_hillshade")
    ct = c.get("mapterhorn_contours")
    assert hs is not None and hs.layers[0].interpretation == "terrariumterrain"
    assert ct is not None and ct.layers[0].interpretation == "terrariumterrain"
    for pid, cat_id in (
        ("protomaps_light", "streets"),
        ("protomaps_dark", "canvas"),
        ("protomaps_grayscale", "canvas"),
    ):
        bm = c.get(pid)
        assert bm is not None and bm.category == cat_id and bm.key == "protomaps"
        assert bm.layers[0].type == "vectortile"
        assert bm.layers[0].style_url.startswith("https://api.protomaps.com/styles/v5/")
    assert "*" in c.providers["protomaps"].get("key_hint", "")
    assert c.get("gem15_dtm") is None
    assert c.get("gem15_dsm") is None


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
