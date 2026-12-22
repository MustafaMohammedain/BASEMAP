<p align="center">
  <img src="docs/logo-animated.svg" width="112" alt="BASEMAP logo">
</p>

<h1 align="center">BASEMAP</h1>

<p align="center"><b>A simple basemap gallery for QGIS.</b><br>
One click. One basemap.</p>

<p align="center"><img src="docs/gallery.png" width="560" alt="BASEMAP basemap gallery"></p>

## Why BASEMAP?

A basemap is the first layer of almost every project, so adding one should take
a second and be simple. In QGIS it is not that user friendly:

| The pain | What BASEMAP does instead |
|---|---|
| **You have to know what to look for.** Search boxes and long service lists make you type a name, scroll results and guess which entry is the right one. | **You see it.** One button opens a visual basemap gallery. You pick the map that looks right. |
| **Busy interfaces.** Provider lists, tabs, import/export and editing buttons crowd out the one thing you came to do. | **Simple UI.** One clean 5-column visual gallery in six categories (Imagery, Streets, Canvas, Terrain & Relief, Land Cover & Ocean, Overlays) with instant search and pinned Favorites. |
| **Basemaps pile up.** Every new basemap is another layer on top of the last one. | **Click to replace.** Picking a basemap swaps out the current one, in the same place. Your own layers and stackable overlays are never touched. |
| **Setup before you start.** URLs, connections and API keys stand between you and the map. | **Nothing to set up.** 30 of 37 maps need no key entry. CARTO, MapTiler and Protomaps use your own key. |
| **Unclear terms.** It is often not obvious who provides a basemap or whether you may use it commercially. | **Licences in plain view.** Each basemap shows its provider and licence. Attribution goes into the layer metadata. Non-commercial sources carry an **NC** badge, live elevation layers carry **DEM**, and stackable overlays carry **OVL**. |

## Version 1.1.0

- **37 curated global maps & overlays** in a **5-column HiDPI gallery** ordered **Imagery → Streets → Canvas → Terrain & Relief → Land Cover & Ocean → Overlays**, plus an instant **Filter maps…** search box.
- **Favorites:** Click **`★`** on any tile to pin/unpin it in the top **★ Favorites** section and in **BASEMAP > Favorites** (saved per QGIS profile).
- **Stackable Overlays (`OVL`):** Toggle transparent reference overlays (**OpenSeaMap**, **OpenRailwayMap**, **Hiking Trails**, **EOX Labels**, **Esri Roads**) independently above your active basemap without replacing it.
- **Sharp 3× HiDPI Blend thumbnails:** Imagery uses a classic flattened world overview while Streets, Canvas, Terrain & Relief, Land Cover & Ocean, and composited Overlays render at localized 3× HiDPI (`354×222` @ 192 DPI) showcase extents. Keyed maps include clean 3× HiDPI localized previews (from open OSM/DEM data) that automatically upgrade to live provider renders once a key is saved.
- **New sources:** **Mapterhorn Live Hillshade & Live Contours (DEM)** (native QGIS Terrarium decoding + live hillshade/contour renderers + elevation enabled for 3D views), **VersaTiles** (*Colorful*, *Gray*), **OpenFreeMap** (*Bright*, *Fiord*), **Esri Hillshade Dark**, **Esri Ocean Reference labels**, **Esri / Impact Observatory 10m Land Cover**, **GEBCO Bathymetry**, **NASA Black Marble (Night)**, and **Protomaps v5 Hosted API** (*Light*, *Dark*, *Grayscale*; BYO key — include `*` in Allowed CORS Origins for desktop QGIS).
- **Polish & legal clarity:** Rebuilt `basemap.svg` / `logo.svg` without `<clipPath>` so the icon stays razor-sharp in Qt5 & Qt6 QGIS; paused background thumbnail rendering when the popup closes; added [DISCLAIMER.md](DISCLAIMER.md) and provider-responsibility notices.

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

- Toolbar **Basemap** button with a crisp 5-column HiDPI visual gallery, instant search, and pinned **★ Favorites**, plus a **BASEMAP** menu in the menu bar
- Basemap added as a normal layer at the bottom of the layer list; if you move it, the next one takes its place
- Stackable **Overlays** (`OVL`) that toggle independently right above the active basemap without replacing it
- Multi-layer basemaps (Imagery Hybrid, Ocean, gray canvases) kept together in one small group with a one-click **Labels** toggle
- Raster (XYZ), live Terrarium DEM elevation, vector-tile, WMS/WMTS, and ArcGIS ImageServer layers
- Works on QGIS 3.28+ and QGIS 4.x (Qt5 and Qt6)

## Basemaps

| Category | Basemap | Provider | Use |
|---|---|---|---|
| Imagery | Imagery, Imagery Hybrid, Imagery Clarity | Esri | Under Esri's terms (ArcGIS account), with Esri attribution |
| Imagery | Sentinel-2 Cloudless (2025) | EOX | **Non-commercial** (CC BY-NC-SA 4.0) |
| Streets | OpenStreetMap | OpenStreetMap | Light use with attribution; no bulk or offline download |
| Streets | Streets | Esri | As Esri above |
| Streets | Liberty, Bright (vector) | OpenFreeMap | Free, no key, commercial use allowed |
| Streets | VersaTiles Colorful (vector) | VersaTiles | Free, no key, commercial use allowed (CC0 / ODbL) |
| Streets | Protomaps Light (vector) | Protomaps | Personal API key (free non-commercial; Sponsor for commercial; set CORS `*`) |
| Streets | Voyager | CARTO | Your free CARTO key |
| Canvas | Light Gray Canvas, Dark Gray Canvas | Esri | As Esri above |
| Canvas | Light Canvas, Dark Canvas, Fiord (vector) | OpenFreeMap | Free, no key, commercial use allowed |
| Canvas | VersaTiles Gray (vector) | VersaTiles | Free, no key, commercial use allowed (CC0 / ODbL) |
| Canvas | Protomaps Dark, Protomaps Grayscale (vector) | Protomaps | Personal API key (as Protomaps above) |
| Canvas | Positron, Dark Matter | CARTO | Your free CARTO key |
| Terrain & Relief | Topographic, Hillshade, Hillshade Dark, Ocean | Esri | Esri account and attribution |
| Terrain & Relief | OpenTopoMap | OpenTopoMap | CC-BY-SA |
| Terrain & Relief | Live Hillshade (DEM), Live Contours (DEM) | Mapterhorn | Open global Terrarium DEM (Copernicus + open national LiDAR) |
| Terrain & Relief | Outdoor v4 | MapTiler | Personal key and provider attribution |
| Land Cover & Ocean | Land Cover (10m) | Esri / Impact Observatory | CC BY 4.0 (Sentinel-2 10m LULC) |
| Land Cover & Ocean | GEBCO Bathymetry | GEBCO | Public domain (credit GEBCO) |
| Land Cover & Ocean | Black Marble (Night) | NASA GIBS | NASA open data |
| Overlays | OpenSeaMap, OpenRailwayMap, Hiking Trails, EOX Labels, Esri Roads | OSM / EOX / Esri | Stackable transparent overlays under each provider's terms |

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

**API keys (CARTO, MapTiler, Protomaps):** click any locked basemap (lock icon in the gallery) or open **API keys…**, follow the link to get a key, and paste it once. For Protomaps, include `*` in **Allowed CORS Origins** so desktop QGIS can connect. Keys are stored in your QGIS profile and may be written into saved project files, so remove keyed layers before sharing a project.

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
│   ├── gallery_popup.py     # 5-column HiDPI thumbnail gallery, search, favorites
│   ├── thumbnails.py        # 3x HiDPI Blend preview rendering and cache
│   ├── favorites.py         # per-profile favorite basemap storage
│   ├── catalog.py           # bundled + user catalog
│   ├── layer_factory.py     # XYZ, Terrarium DEM, vector-tile, WMS/WMTS & ArcGIS layers
│   ├── basemap_manager.py   # one-basemap swap + stackable overlays logic
│   ├── keys.py              # API key storage and dialog
│   ├── compat.py            # QGIS 3 / 4 helpers
│   └── data/basemaps.json, data/thumbnails/, data/world/, icons/
├── tools/
│   ├── check_catalog.py     # run in the QGIS Python console: tests every basemap
│   ├── render_thumbnails.py # optional: bake thumbnails into the plugin
│   └── build_zip.py         # python tools/build_zip.py -> dist/basemap-<version>.zip
├── tests/                   # catalog tests plus standalone QGIS smoke tests
└── docs/                    # logo and screenshots
```

## Roadmap

- Catalog updates without a new plugin release
- More key-based providers through the same key dialog
- **Google GEM-15 (15 m global DTM/DSM)** *(To be investigated)* — Streaming 1° GeoTIFF cells directly over `/vsicurl/` creates per-cell HTTP overhead and slow cold pans in QGIS. Revisit once a pre-tiled Web Mercator Terrarium/RGB pyramid or native COG mosaic service becomes available.
- **Native PMTiles in QGIS core** *(To be investigated)* — Protomaps uses the official hosted `api.protomaps.com` Style JSON API today (zero local proxy). Revisit direct `.pmtiles` archive support once QGIS core `#68415` ships native PMTiles vector tiles.
- **Temporal / Historical Switcher** *(To be investigated)* — Switching historical imagery vintages (such as Esri World Imagery Wayback, annual Sentinel-2 Cloudless archives, or daily NASA GIBS dates) adds significant UX and maintenance drawbacks: extra date-picker chrome that fights BASEMAP's one-click simplicity, per-release metadata lookups, uneven regional/zoom coverage across dates, stale/broken links when archives rotate, and project-reproducibility edge cases.

## Disclaimer & Acceptable Use

BASEMAP is a client interface that connects QGIS to third-party map services.
The plugin and its authors **do not host, own, verify, or grant any licence or
rights** to any third-party map tiles, imagery, elevation data, or vector data.

By using BASEMAP, you acknowledge and agree that:

- **Provider terms are your responsibility.** Every bundled and user-added
  basemap is governed by its provider's own Terms of Service, licence, rate
  limits, and attribution requirements. You are solely responsible for checking
  whether your intended use (commercial, non-commercial, publication, print,
  broadcast, or derived work) is permitted.
- **No unauthorized exporting, scraping, or offline caching.** Many providers
  restrict or prohibit bulk downloading, tile scraping, offline caching,
  redistribution, or tracing/digitizing. Using QGIS export, print, or
  processing tools with any basemap layer is done entirely at your own
  responsibility.
- **User-defined sources (`user_basemaps.json`).** You are solely responsible
  for ensuring you have legal authorization to access and use any custom
  service URLs you configure.
- **API keys.** API keys you enter are stored in your local QGIS profile and
  may be written into saved QGIS project files (`.qgs`/`.qgz`). You are
  responsible for protecting your keys and removing keyed layers before
  sharing projects.
- **No warranty or liability.** This software is provided "as is", without
  warranty of any kind (see [LICENSE](LICENSE) and [DISCLAIMER.md](DISCLAIMER.md)).
  The authors and contributors accept no liability for any unlawful,
  unauthorized, or non-compliant use of this plugin or any third-party data
  accessed through it, nor for service outages, rate limits, or billing charges
  incurred with third-party providers.

## License

GPL-2.0-or-later. See [LICENSE](LICENSE) and [DISCLAIMER.md](DISCLAIMER.md).
Basemap tiles belong to their providers and are used under each provider's terms.
