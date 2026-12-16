<p align="center">
  <img src="docs/logo.png" width="112" alt="BASEMAP logo">
</p>

<h1 align="center">BASEMAP</h1>

<p align="center"><b>A simple basemap gallery for QGIS.</b><br>
One click. One basemap.</p>

<p align="center"><img src="docs/gallery.png" width="420" alt="BASEMAP basemap gallery"></p>

## Why BASEMAP?

A basemap is the first layer of almost every project, so adding one should take
a second and be simple. In QGIS it is not that user friendly:

| The pain | What BASEMAP does instead |
|---|---|
| **You have to know what to look for.** Search boxes and long service lists make you type a name, scroll results and guess which entry is the right one. | **You see it.** One button opens a visual basemap gallery. You pick the map that looks right. |
| **Busy interfaces.** Provider lists, tabs, import/export and editing buttons crowd out the one thing you came to do. | **Simple UI.** One clean basemap gallery in four categories (Imagery, Streets, Terrain & Relief, Canvas). No tabs, no import/export, no management screens. |
| **Basemaps pile up.** Every new basemap is another layer on top of the last one. | **Click to replace.** Picking a basemap swaps out the current one, in the same place. Your own layers are never touched. |
| **Setup before you start.** URLs, connections and API keys stand between you and the map. | **Nothing to set up.** Most maps need no key entry. CARTO and MapTiler require keys. |
| **Unclear terms.** It is often not obvious who provides a basemap or whether you may use it commercially. | **Licences in plain view.** Each basemap shows its provider and licence. Attribution goes into the layer metadata. Non-commercial sources carry an **NC** badge. |

## Version 1.0.1

The gallery shows a world overview while a thumbnail is missing. Voyager, Positron, Dark Matter and Outdoor have separate colour schemes. These overviews use country outlines from the QGIS world map (Natural Earth) and approximate each style. A successful provider render replaces the overview. Access keys are still required for keyed maps.

## Version 1.0.0

- **Terrain & Relief** adds Esri Hillshade, Esri Ocean Base and MapTiler Outdoor v4. The category ID stays `topographic`.
- The gallery reuses world thumbnails from the QGIS profile. Missing previews render in the background when you open the gallery. Keyed maps require a configured key. The selected layer uses the provider service. Open **Provider info** for credits and use conditions.
- **Opacity** adjusts all parts of the current basemap. **Labels** toggles separate reference layers on Imagery Hybrid and both Esri gray canvases. Labels baked into other maps cannot be hidden separately.
- **Max zoom** sets a ceiling on the active XYZ base layer. Choose a smaller value for providers returning a blank picture at high zoom. Auto uses the catalog ceiling and lets QGIS enlarge the last available level.
- **BASEMAP > Automatic zoom fallback** responds to HTTP 404 and 410 for the centre tile by reducing the base layer ceiling across the view, up to six levels. Missing tiles are remembered for five minutes. The ceiling resets when the centre leaves the affected area. Errors at the edges, blank successful responses and missing reference layers are outside this check. Enlarging a tile adds no spatial detail.
- Selecting an already loaded, complete keyless map reuses it. Public vector source lookup runs asynchronously. QGIS can still spend time loading the style and rendering tiles.
- MapTiler requires a personal key from [MapTiler Cloud](https://cloud.maptiler.com/account/keys/). Keep provider attribution visible and check usage limits. API keys can appear in saved project layers. Remove keyed layers before sharing projects.

## Features

- Toolbar **Basemap** button with a visual basemap gallery, plus a **BASEMAP** menu in the menu bar
- Basemap added as a normal layer at the bottom of the layer list; if you move it, the next one takes its place
- Multi-layer basemaps (Imagery Hybrid, gray canvases) kept together in one small group
- Raster (XYZ) and vector-tile basemaps
- Works on QGIS 3.28+ and QGIS 4.x (Qt5 and Qt6)

## Basemaps

| Category | Basemap | Provider | Use |
|---|---|---|---|
| Imagery | Imagery, Imagery Hybrid, Imagery Clarity | Esri | Under Esri's terms (ArcGIS account), with Esri attribution |
| Imagery | Sentinel-2 Cloudless (2025) | EOX | **Non-commercial** (CC BY-NC-SA 4.0) |
| Streets | OpenStreetMap | OpenStreetMap | Light use with attribution; no bulk or offline download |
| Streets | Streets | Esri | As Esri above |
| Streets | Liberty (vector) | OpenFreeMap | Free, no key, commercial use allowed |
| Streets | Voyager | CARTO | Your free CARTO key |
| Terrain & Relief | Topographic | Esri | As Esri above |
| Terrain & Relief | OpenTopoMap | OpenTopoMap | CC-BY-SA |
| Terrain & Relief | Hillshade, Ocean | Esri | Esri account and attribution |
| Terrain & Relief | Outdoor v4 | MapTiler | Personal key and provider attribution |
| Canvas | Light Gray Canvas, Dark Gray Canvas | Esri | As Esri above |
| Canvas | Light Canvas, Dark Canvas (vector) | OpenFreeMap | Free, no key, commercial use allowed |
| Canvas | Positron, Dark Matter | CARTO | Your free CARTO key |

Google and Bing are not included: their terms do not allow loading their
tiles directly in other applications.

## Install

- **From QGIS:** *Plugins > Manage and Install Plugins*, search for **BASEMAP**.
- **From a zip:** download the release zip, then *Plugins > Manage and Install
  Plugins > Install from ZIP*.

## Use

Open the visual gallery from **Basemap** on the toolbar or **BASEMAP > Open gallery…** in the menu bar. Click a thumbnail to switch maps.

For a compact list, open **BASEMAP** and choose a category. For example, choose **Canvas > Dark Canvas**. A checkmark identifies the active map when you reopen its category. Delete its layer to remove it from the project.

Choose **BASEMAP > Toolbar layout** to switch between **Wider gap** (the
default, with the name beside the icon) and **Label below**. QGIS remembers
your choice in the current profile. The second layout can make the toolbar taller.

NASA Blue Marble is hidden by default. Existing projects keep their layers.

**CARTO key:** click a CARTO basemap (lock icon in the gallery), follow the link to get a free
key, paste it once. The key is stored in your QGIS profile; QGIS also saves it in
the layer source of projects that use a CARTO basemap, so remove that basemap
before sharing a project file.

## Add your own basemaps

Create `<QGIS profile>/basemap/user_basemaps.json` with the same structure as
`basemap/data/basemaps.json`. New `id`s are added, existing `id`s are replaced,
and `"hidden": true` hides a bundled basemap.

```json
{
  "providers": {"company": {"name": "My Company"}},
  "basemaps": [
    {"id": "osm_standard", "hidden": true},
    {
      "id": "company_ortho", "name": "Company Ortho", "category": "imagery",
      "provider": "company",
      "layers": [{"type": "xyz", "url": "https://tiles.example.com/{z}/{x}/{y}.jpg",
                  "zmax": 21, "attribution": "Example Ltd."}]
    }
  ]
}
```

## Development

```
BASEMAP/
├── basemap/                 # the plugin package (this is what gets zipped)
│   ├── plugin.py            # toolbar button and menu
│   ├── gallery_popup.py     # thumbnail gallery
│   ├── thumbnails.py        # world preview rendering and cache
│   ├── catalog.py           # bundled + user catalog
│   ├── layer_factory.py     # XYZ and vector-tile layers
│   ├── basemap_manager.py   # one-basemap swap logic
│   ├── keys.py              # API key storage and dialog
│   ├── compat.py            # QGIS 3 / 4 helpers
│   └── data/basemaps.json, icons/
├── tools/
│   ├── check_catalog.py     # run in the QGIS Python console: tests every basemap
│   ├── render_thumbnails.py # optional: bake thumbnails into the plugin
│   └── build_zip.py         # python tools/build_zip.py -> dist/basemap-<version>.zip
├── tests/                   # catalog tests plus standalone QGIS smoke tests
└── docs/                    # logo and screenshots
```

## Roadmap

- Catalog updates without a new plugin release
- "Add as overlay" for reference layers
- More key-based providers through the same key dialog

## License

GPL-2.0-or-later. See [LICENSE](LICENSE).
Basemap tiles belong to their providers and are used under each provider's terms.
