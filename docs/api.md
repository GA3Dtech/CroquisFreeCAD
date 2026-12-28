# Croquis public API

`freecad.croquis.api` is the stable entry point for scripts, macros and
other addons
(`API_VERSION` follows semantic versioning; `api.describe()` returns the
full catalogue as JSON-ready data).

```python
from freecad.croquis import api
```

## Conventions

- **Documents**: a document object, its name or label, or `None` for the
  active document. **Sheets**: a sheet object, its `Name` or `Label`, or the
  name of its image plane (pass `doc=` when using names).
- **Units**: millimetres on the sheet, origin at the top left corner, y
  pointing down (like an image). Colours are `"#rrggbb"`.
- **Results** are plain dicts, lists, strings, numbers and booleans:
  `json.dumps()` works on every result.
- **Undo**: every call that changes a document is one FreeCAD transaction.
- **Headless**: everything works in `freecadcmd` (an offscreen
  `QGuiApplication` is created for rendering when needed). Functions that
  need the GUI are flagged `"gui": true` in `describe()` and raise
  `GuiRequiredError` in `freecadcmd`.
- **Errors** (`freecad.croquis.errors`), all subclasses of `CroquisError`:
  `NoDocumentError`, `SheetNotFoundError`, `InvalidStrokeError`,
  `InvalidArgumentError` (also a `ValueError`), `GuiRequiredError`,
  `ModuleUnavailableError` (a FreeCAD module the call needs, such as
  TechDraw, is missing).
- **Notebooks**: a notebook object, or its `Name` or `Label`.

## Functions

| Function | Returns |
|---|---|
| `list_sheets(doc=None)` | list of sheet metadata |
| `create_sheet(doc=None, format="A4L", dpi=150, paper="transparent", plane="XZ", placement=None, label=None, width_mm=None, height_mm=None)` | metadata of the new sheet (`format="custom"` with `width_mm`, `height_mm`) |
| `create_sheet_on_face(obj, face, point=None, up=None, dpi=150, label=None, doc=None)` | metadata of a new transparent sheet laid on a face of the model (`face` "Face3" or a full sub-name through containers), framed on it, facing out, a hair above it, at the face's real size; `point` [x, y, z] sets the tangent plane of a curved face, `up` [x, y, z] what reads as up on the sheet (default global Z) |
| `create_sheet_from_line(start, end, direction, depth_mm=None, dpi=150, paper="transparent", label=None, doc=None)` | metadata of a new flat sheet standing on the line from `start` to `end` ([x, y, z], global mm): its plane holds the line and `direction` (the viewing direction for a line drawn on the screen); `depth_mm`: size along the direction (A4 proportions by default) |
| `create_sheet_on_plane(origin, normal, up=None, width_mm=297.0, height_mm=210.0, dpi=150, paper="transparent", label=None, doc=None)` | metadata of a new flat sheet centred on `origin`, facing `normal`, `up` (default global Z) reading as up; real size in space |
| `create_sheet_on_cylinder(centre, axis, radius_mm, height_mm, toward=(1, -1, 1), dpi=150, paper="transparent", label=None, doc=None)` | metadata of a new curved sheet all around a cylinder, read from outside, its middle looking `toward` |
| `create_sketch_on_sheet(sheet, body=None, label=None, doc=None)` | `{"object", "body"}` — an empty Sketcher sketch in the plane of a flat sheet, in a PartDesign Body if given |
| `create_curved_sheet(curve_a, curve_b=None, depth_mm=None, direction=None, dpi=150, paper="transparent", label=None, doc=None)` | metadata of a new sheet lying on a curved surface: `curve_b` slides along `curve_a` (they must cross, or nearly); without `curve_b`, `curve_a` is extruded on both sides along `direction` (default: across its plane) over `depth_mm`. See *Curved sheets* |
| `strokes_to_curves(sheet, strokes=None, label=None, doc=None)` | `{"object", "strokes", "edges"}` — a `Part::Feature` with the centre lines of the strokes as real 3D curves, on a flat or curved sheet (default: every line, spline, arrow and vector shape; freehand strokes given by index are smoothed) |
| `sheet_to_surface(sheet, label=None, doc=None)` | `{"object", "area_mm2"}` — the surface of a curved sheet as a real face |
| `set_surface_visible(sheet, visible, doc=None)` | metadata — shows or hides the tint and grid of a curved sheet, its drawing stays; always shown while drawing on it in the 3D view |
| `get_sheet(sheet, doc=None)` | metadata: name, label, format, size in mm, dpi, paper, plane, image plane name, stroke counts, layers, `curved`, `surface_visible` (`None` on a flat sheet), `notebook` (name or `None`), `techdraw_views` |
| `list_strokes(sheet, layer=None, doc=None)` | strokes in drawing order (stroke format + `index`, `kind`) |
| `add_strokes(sheet, strokes, doc=None)` | `{"indices": [...], "sheet": metadata}` — all strokes are validated before anything changes |
| `add_arrow(sheet, points, curved=False, head_start=False, head_end=True, style="open", width_mm=0.8, color="#1b1b1d", layer="lines", head_size_mm=0.0, opacity=1.0, doc=None)` | like `add_strokes` — tail at `points[0]`, tip at `points[-1]`; straight with 2 points, a smooth curve through all points when `curved` |
| `delete_strokes(sheet, indices, doc=None)` | metadata |
| `set_layer(sheet, layer, visible=None, opacity=None, doc=None)` | metadata |
| `set_paper(sheet, paper, doc=None)` | metadata |
| `regenerate(sheet, doc=None)` | metadata (re-renders the image plane) |
| `add_image(sheet, path, x_mm=None, y_mm=None, width_mm=None, layer="images", include_in_render=True, opacity=1.0, rotation=0.0, keep_original=False, doc=None)` | the image element (`id`, `x`, `y`, `w`, `h` in mm, `rotation`, `opacity`, `layer`, `render`, `locked`, `source_px`) — fitted in the sheet by default, picture reduced to the useful resolution unless `keep_original` |
| `new_sheet_from_image(doc, path, plane="XY", dpi=150, paper="white", long_side_mm=297.0, label=None)` | `{"sheet": metadata, "image": element}` — sheet shaped like the picture |
| `list_images(sheet, doc=None)` | image elements, bottom to top |
| `update_image_element(sheet, image_id, doc=None, **changes)` | the element (fields `x y w h rotation opacity render locked layer`) |
| `delete_image_element(sheet, image_id, doc=None)` | metadata |
| `export_pdf(sheets, path, dpi=300, doc=None)` | path — one sheet or a list, a page per sheet; vector strokes and texts as vectors, the rest as pictures at `dpi`; the guide is never exported |
| `sheets_visible(doc=None)` / `set_sheets_visible(doc=None, visible=None)` | `True` / `False` / `None` (mixed) / number of sheets changed (`None` toggles); notebook pages stay hidden and do not count |
| `capture_3d_view(doc=None, width_px=None, height_px=None, background="current", hide_sheets=True, target_sheet=None, factor=1.0, align="camera", fill=False)` | **GUI.** `{"sheet", "image", "camera"}` — picture of the document's 3D view on a new sheet (or `target_sheet`), camera kept; `fill`: it fills the target sheet as its background picture |
| `restore_image_view(sheet, image_id, doc=None)` | **GUI.** the camera; puts the 3D view back where the picture was captured |
| `add_text(sheet, text, x_mm, y_mm, width_mm=None, size_mm=5.0, color="#1b1b1d", font="Sans Serif", bold=False, italic=False, align="left", frame=False, background=False, leader_to=None, layer="lines", doc=None)` | the text element (`h` computed); `leader_to` [x, y] adds a callout arrow |
| `list_texts(sheet, doc=None)` / `edit_text(sheet, text_id, doc=None, **changes)` / `delete_text(sheet, text_id, doc=None)` | elements / element / metadata |
| `set_scale(sheet, scale=None, segment=None, length_mm=None, doc=None)` | metadata — 3D size of the sheet, from a value or a segment of known real length |
| `resize_sheet(sheet, left=0.0, right=0.0, top=0.0, bottom=0.0, doc=None)` | metadata — grows the sheet on its sides (mm, negative shrinks); the content keeps its place on the paper and in 3D, a guide is captured again (GUI) or removed |
| `capture_underlay(sheet, mode="plane", style="edges", opacity=0.4, hide_sheets=True, doc=None)` | **GUI.** metadata — 3D view guide along the sheet's normal, true size, never exported (`style`: edges, wireframe, shaded) |
| `refresh_underlay(sheet, doc=None)` | **GUI.** metadata — captured again with the stored settings |
| `clear_underlay(sheet, doc=None)` | metadata |
| `set_background(sheet, background, hide_sheets=True, doc=None)` | metadata — background changed afterwards, as in the New sheet dialog: `guide_edges`, `guide_wireframe`, `guide_shaded` (3D guide, **GUI**), `picture` (capture of the 3D view filling the sheet, **GUI**) or `none`; the former guide and background picture go, the rest stays |
| `fill_area(sheet, x_mm, y_mm, color=None, opacity=None, tolerance=0.1, gap_mm=1.5, boundaries="all", doc=None)` | the fill stroke (stroke format), or `None` — paint bucket: fills the area around the point, closed by what the sheet shows (`boundaries="drawing"`: strokes and texts only), colours within `tolerance` (0..1), openings smaller than `gap_mm` closed; on the marker layer |
| `add_table(sheet, spreadsheet, cell_range=None, x_mm=None, y_mm=None, width_mm=None, grid=True, layer="lines", doc=None)` | the table element (`id`, `source`, `label`, `range`, `x y w h` mm, `rotation`, `opacity`, `layer`, `render`, `locked`, `cols` / `rows` natural sizes in mm, `cells`, `grid`, `error`) — a spreadsheet range (`None`: every filled cell) drawn as a table: shown values with units, bold / italic / underline, colours, alignment, column widths and row heights (96 px per inch); natural size reduced to fit unless `width_mm`, centred unless `x_mm`, `y_mm`. `cells` are rows of `{"t": text, "b", "i", "u", "fg", "bg", "a"}` |
| `list_tables(sheet, doc=None)` | table elements |
| `update_table(sheet, table_id, doc=None, **changes)` | the element — fields `x y w range grid opacity rotation layer render locked` (height follows the width) |
| `delete_table(sheet, table_id, doc=None)` | metadata |
| `refresh_tables(sheet, doc=None)` | number of tables whose content changed — read again from their spreadsheets (automatic on every write of the sheet and when its board opens) |
| `render_png(sheet, path=None, include_underlay=False, dpi=None, doc=None)` | path of the PNG (temporary file when `path` is `None`); the document is not changed |
| `export_png(sheet, path, dpi=None, doc=None)` | path |
| `create_notebook(doc=None, label=None)` | notebook metadata (`name`, `label`, `document`, `pages`: name, label, size in mm, in order) — a plain group of pages kept off the 3D scene |
| `list_notebooks(doc=None)` / `get_notebook(notebook, doc=None)` | notebook metadata |
| `add_notebook_page(notebook, format="A4P", dpi=150, paper="white", label=None, index=None, width_mm=None, height_mm=None, doc=None)` | sheet metadata — a new page at `index` (`None`: last); an ordinary sheet whose image plane is hidden |
| `add_notebook_page_from_image(notebook, path, dpi=150, paper="white", long_side_mm=None, label=None, index=None, doc=None)` | `{"sheet": metadata, "image": element}` — a page shaped like the picture, filling it; `long_side_mm=None`: natural size of a screen picture (96 px per inch), 50 to 297 mm |
| `move_to_notebook(sheet, notebook, index=None, doc=None)` | sheet metadata — a sheet becomes a page (image plane hidden); also reorders a page |
| `remove_from_notebook(sheet, doc=None)` | sheet metadata — back to a sheet of the 3D scene, image plane shown |
| `export_notebook_pdf(notebook, path, dpi=300, doc=None)` | path — every page in order, as `export_pdf` |
| `send_to_techdraw(sheet, page=None, scale=None, x_mm=None, y_mm=None, template=None, label=None, doc=None)` | view metadata (`view`, `label`, `page`, `sheet`, `scale`, `x_mm`, `y_mm`, `width_mm`, `height_mm`) — the sheet on a TechDraw page (`page`: an existing one, else a new page with `template` or the default A4 landscape one), `scale` mm on the page per mm of the sheet (`None`: fitted, at most 1), centred at `x_mm`, `y_mm` from the page's bottom left corner (default: page centre); kept up to date each time the sheet is written |
| `list_techdraw_views(sheet, doc=None)` | view metadata of every TechDraw view of the sheet |
| `update_techdraw_views(sheet, doc=None)` | number of views — gives them the current image (automatic on every write) |
| `describe()` | API version, functions, tools, layers, formats, papers, planes |

Formats: `A5L A5P A4L A4P A3L A3P SQ`, `custom` (with `width_mm`,
`height_mm`) and `view` (GUI: proportions of the 3D view). Planes: also
`camera` (GUI). Papers: `transparent white layout
grey kraft`. Planes: `XY XZ YZ`. Layers (bottom to top): `underlay
construction marker lines highlights`; strokes go on `construction`,
`marker`, `lines` or `highlights`.

## Stroke format

```json
{"tool": "pencil | grease | marker | highlight | eraser | line | spline | arrow | fill",
 "points": [[x, y, pressure], ...],
 "bezier": [[x, y], ...],
 "color": "#rrggbb", "size": 1.2, "opacity": 0.9, "layer": "lines",
 "profile": {"peak": 0.45, "tin": 1.0, "tout": 1.0},
 "heads": {"start": false, "end": true, "style": "open | filled | dot", "size": 0},
 "rings": [[[x, y], ...], ...]}
```

`heads` is for arrows only (`size` in mm, 0 = from the width).

- Raster tools and the eraser: `points` in mm, pressure 0..1 (optional,
  default 1). The eraser's `layer` is `"*"` (all layers, default) or one
  layer.
- `line` / `spline`: either `points` (the curve goes through them; exactly
  2 for a line) or `bezier` (a chain `P0 C1 C2 P1 ...` of 3n + 1 points).
  `size` is the maximum width; `profile` sets where the stroke is widest
  (`peak`) and how pointed its start (`tin`) and end (`tout`) are
  (0 blunt, 1 pointed).
- `fill`: `rings` only, the outlines of the filled area in mm (at least 3
  points each), filled with the even-odd rule (an inner ring is a hole);
  `fill_area` computes them.
- `color` may carry a transparency, `#rrggbbaa`: the alpha multiplies
  `opacity` (stored as `#rrggbb` + opacity). `fill_area` accepts it too.
- Missing optional fields take the tool defaults (`describe()["tools"]`).
- Unknown fields, out-of-range values, wrong point counts or wrong layers
  raise `InvalidStrokeError` (the message names the stroke and the field).

## Examples

Draw on a sheet of the open document (macro or Python console):

```python
from freecad.croquis import api
doc = App.ActiveDocument
s = api.list_sheets(doc)[0] if api.list_sheets(doc) else api.create_sheet(doc, "A4L")
api.add_strokes(s["name"], [
    {"tool": "marker", "points": [[40, 120], [250, 110]], "size": 10},
    {"tool": "spline", "points": [[30, 150], [120, 60], [260, 140]], "size": 1.5},
    {"tool": "line", "points": [[30, 180], [270, 180]], "profile": {"tin": 0}},
], doc=doc)
print(api.render_png(s["name"], doc=doc))
```

Capture the 3D view and annotate it (GUI):

```python
from freecad.croquis import api
res = api.capture_3d_view(App.ActiveDocument, background="white")
api.add_strokes(res["sheet"]["name"], [
    {"tool": "line", "points": [[40, 40], [120, 90]], "size": 1.2},
], doc=App.ActiveDocument)
```

Build a file without any GUI (`freecadcmd` script):

```python
import FreeCAD as App
from freecad.croquis import api
doc = App.newDocument("Sketch")
s = api.create_sheet(doc, format="A5L", dpi=150, paper="white", plane="XY")
api.add_strokes(s["name"], [{"tool": "spline", "points": [[20, 100], [100, 30], [190, 90]]}],
                doc=doc)
api.export_png(s["name"], "/tmp/sketch.png", doc=doc)
doc.saveAs("/tmp/sketch.FCStd")
```

Keep catalogue pages and notes in a notebook, then show one on a
TechDraw page next to a spreadsheet:

```python
from freecad.croquis import api
doc = App.ActiveDocument
nb = api.create_notebook(doc, label="Suppliers")
page = api.add_notebook_page(nb["name"], doc=doc)
api.add_image(page["name"], "/path/to/catalogue_scan.png", doc=doc)
api.add_table(page["name"], "Parts", "A1:D12", doc=doc)   # a spreadsheet range
api.send_to_techdraw(page["name"], doc=doc)      # a new page, fitted
api.export_notebook_pdf(nb["name"], "/tmp/suppliers.pdf", doc=doc)
```

The TechDraw view is a plain `TechDraw::DrawViewImage` holding a copy of
the render in the document (`ImageIncluded`): the page shows it in a
FreeCAD without Croquis, and after the file is moved. A table follows its
spreadsheet: it is read again each time the sheet is written; merged
cells show as separate cells (not readable from Python).

## Curved sheets

A curve is given as:

- a list of points it goes through, `[[x, y, z], ...]` (global mm);
- `{"object": name, "sub": "Edge1"}`, or an object made of one open curve;
- `{"sheet": name, "stroke": index}`: a stroke of another sheet (the last
  one by default).

The curves are read once: changing them later does not move the sheet.

```python
from freecad.croquis import api
doc = App.ActiveDocument
s = api.create_curved_sheet([[-150, 40, 0], [0, -50, 0], [160, 30, 0]],
                            [[0, -10, -70], [0, -50, 0], [0, -20, 80]], doc=doc)
api.add_strokes(s["name"], [{"tool": "spline", "points": [[20, 95], [150, 30], [280, 90]]}],
                doc=doc)
api.strokes_to_curves(s["name"], doc=doc)        # a Part::Feature to model with
```

A curved sheet is an ordinary sheet (strokes in mm on its flat paper,
pictures, texts, exports). Its long side is 297 mm and its `scale` gives
the real size. The drawing is not stretched along the two curves; away
from them it is, a little, when both are curved. `resize_sheet`,
`set_scale` and the 3D guides raise `InvalidArgumentError` on it. In a
FreeCAD without Croquis, its render stays in its (hidden) flat image plane.

## Scope

Croquis is a passive workbench: importing it starts nothing, it opens no
network connection and embeds no server, bridge or AI client. This API is
plain Python; any script, macro or third-party addon may call it
(including an MCP addon, for those who want one).
