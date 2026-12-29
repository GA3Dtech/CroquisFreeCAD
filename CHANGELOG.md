# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Added
- *See what is below* (`X`): on the board, the sketches and the model lying
  under the sheet show through it, whatever its paper; on by default, never
  stored nor exported. Sketcher sketches show as clear lines, even through the
  model; the button's menu sets the strength, and shows what is in front of
  the sheet too.
- Preferences: scrolling the page no longer changes the values under the
  pointer.
- *Sheet on the 3D grid*: a box or cylinder grid around the model, there only
  while placing a sheet; click the plane or the cylinder, then draw on it in
  the 3D view and add the next one from the drawing bar. Shape, step and size
  in the grid's bar and in the preferences.
- Toolbar: *New Part*, *New Body* (FreeCAD's) and *New sketch on the selection*,
  which also puts a Sketcher sketch in the plane of a Croquis sheet.
- *Move or rotate*: FreeCAD's Transform tool on the selected sheet, without
  looking for its image in the tree, or on a body, a part, any object; also in
  the bar while drawing in the 3D view, which goes on afterwards.
- API 1.14.0: `create_sheet_on_plane`, `create_sheet_on_cylinder`,
  `create_sketch_on_sheet`.
- *Sheet from a line*: drag a line in the 3D view, a flat sheet stands on
  it, perpendicular to the screen, at the depth of the model.
- *Curved sheet*: a sheet lying on the surface of a curve sliding along
  another (edges, or the last strokes of two sheets), or of one extruded
  curve. The drawing follows the surface live.
- *Draw in the 3D view*: draw on a flat or curved sheet directly in the 3D
  view, with the tools, pen pressure and undo of the board. The sheet is
  clicked in the view, and another one at any time (`Tab`: sheets one over
  the other), the tool and colour following. *Edit vector strokes* moves and
  reshapes strokes there, and the bar offers every shape.
- *Strokes to 3D curves* and *Curved sheet to surface*: real Part curves
  and faces, to model from the sketch.
- *Sheet from a line*, *Curved sheet* and the conversions to curves and
  surfaces are experimental and off by default: *Drawing in space
  (experimental)* in the preferences shows them, without a restart.
- *Show the surface when not drawing* (right click on a curved sheet in the
  tree): off, only the drawing remains; the surface comes back while drawing
  on it in the 3D view.
- API 1.13.0: `create_sheet_from_line`, `create_curved_sheet`,
  `strokes_to_curves`, `sheet_to_surface`, `set_surface_visible`; sheet
  metadata gives `curved` and `surface_visible`.

### Changed
- Toolbar and menu grouped by step: model structure, sheets and drawing,
  notes, 3D view, output, experimental commands last.
- CI: FreeCAD 26.3 (final) instead of 26.3rc3.

## [0.5.0] - 2026-11-30

### Added
- Notebook: pages kept off the 3D scene (catalogue scans, formula pages,
  notes), in a plain group under *Croquis*; each page is an ordinary sheet
  whose image plane exists, hidden, so files open without the addon.
  Commands *New notebook page*, *Move to notebook*, *Show in 3D*; *New
  sheet from clipboard* with a notebook selected adds a page; *Export
  sheets as PDF* takes every page of a selected notebook. *Show / hide the
  sketches* leaves pages hidden.
- *Send to TechDraw*: a sheet or notebook page on a TechDraw page (the
  selected one or a new A4 page), fitted on it, as a plain image view
  holding a copy of the render: it opens without the addon and after the
  file is moved, and follows the sheet each time it is written.
- *Screen capture*: freeze the screen, drag a rectangle over anything (a
  TechDraw view, a web page, a PDF, another application); the picture
  goes onto the open board at its size on screen, else onto a new
  notebook page. FreeCAD's window only where the system refuses a full
  capture (Wayland). Preference: hide FreeCAD during the capture.
- Tables: *Insert table…* puts a range of a spreadsheet on a sheet or a
  notebook page (values with units, styles, colours, alignment, column
  widths, row heights), read again each time the sheet is written; moved,
  resized and rotated with the edit tool, vector in the PDF.
- API 1.12.0: `create_notebook`, `list_notebooks`, `get_notebook`,
  `add_notebook_page`, `add_notebook_page_from_image`,
  `move_to_notebook`, `remove_from_notebook`, `export_notebook_pdf`,
  `send_to_techdraw`, `list_techdraw_views`, `update_techdraw_views`,
  `add_table`, `list_tables`, `update_table`, `delete_table`,
  `refresh_tables`; sheet metadata gives `notebook` and
  `techdraw_views`; new error `ModuleUnavailableError`.

### Fixed
- The switches of the picture panel (*Show in the 3D image*, *Locked*)
  showed as off and did not toggle (the panel gave QML a number instead of
  a boolean): clicking *Locked* locked the picture with no way back.
  *Unlock all* in the board's toolbar frees every locked picture, table
  and text.

## [0.4.2] - 2026-11-28

### Added
- Illustrated documentation: screenshots and animations in the README, a
  step-by-step [user guide](docs/user_guide.md), installation from the
  Addon Manager with a custom repository, link to the presentation video
  (in French, auto-translated subtitles on YouTube).

### Fixed
- *Hand-drawn look* now also applies to the selected shape with the edit
  tool (one undo step); before, a shape kept the look it was drawn with.

## [0.4.1] - 2026-11-28

### Added
- Fill tool (`B`): a paint bucket. Click inside an area closed by the
  drawing and it is filled under the lines, multiplied like a marker. The
  area is found on what the board shows (the 3D guide too: fill a face of
  the model) or on the drawing alone, with a colour tolerance and small
  gaps closed. The fill is stored as outlines in mm, so it stays sharp at
  any resolution and in the PDF, and the erasers work on it. API 1.11.0:
  `fill_area`, and `"fill"` strokes with `"rings"`.
- *Background…* on the board (formerly *3D guide…*) changes the paper and
  the background afterwards, with the choices of the New sheet dialog: 3D
  guide (edges, wireframe, shaded), capture of the 3D view, or none. The
  previous background picture or guide is replaced. API: `set_background`.
- Transparent colours: the board's colour dialog has an alpha channel, which
  sets the opacity of the tool (or of the selected stroke, one undo step);
  the colour button shows it over a checkerboard. Fills, markers, lines...
  can be see-through. The API accepts `#rrggbbaa` colours for strokes and
  fills.

### Changed
- CI: FreeCAD 26.3rc3 and the weekly 2026.11.25 development build.

## [0.4.0] - 2026-11-28

### Added
- New sheet: "Custom size" format with width and height in mm (remembered),
  and the 3D guide background in three styles: black edges on white,
  wireframe, shaded.
- The radius of an arc can be changed with the edit tool: drag the handle
  at its top (also to the other side); its ends stay in place.
- *Sheet size…* on the board enlarges (or trims) the sheet on any side
  afterwards; strokes, pictures and texts keep their place on the paper and
  in 3D, and a 3D guide is captured again. API 1.9.0: `resize_sheet`.
- *Sketch on a face*: click a face of the model (or select it first) and a
  transparent sheet is laid on it, framed on the face, facing out, up as
  seen on screen, board open: annotate anything in a click. A curved face
  gets the tangent plane at the click. API 1.10.0: `create_sheet_on_face`.
  It comes with a shaded 3D guide of the face under the strokes
  (preference: shaded, wireframe, edges or none).
- Live 3D: the image plane follows the board a moment after each change
  (strokes, undo, paper, layers), without an undo step per stroke; the
  document is still written when the board closes, on *Update 3D*, and now
  also when the document is saved (Save As included). Preference to turn
  it off.

### Fixed
- A text box being typed stays open when another window, tab or menu takes
  the focus, and is no longer lost or validated half-way; closing the
  board, *Update 3D* or saving the document validates it.
- Sheets with a scale other than 1 (camera orientation, A3 and other
  formats, scale tool) got a 3D guide framed on the unscaled sheet: what was
  traced over it came out too big in the 3D view (about x2 for an A3 on the
  camera plane). The guide now frames the image plane as it is in 3D.
- The board opened with the sheet fitted to a transient size: the sheet now
  stays fitted to the window (opening, tab resized) until you zoom or pan.

## [0.3.0] - 2026-11-24

### Fixed
- A shape drawn right after the arrow tool came out with arrow heads: with
  the arrow as last drawing tool, shapes are plain vector lines.

### Added
- Shapes can be reshaped with the edit tool (V): drag a corner of the box,
  the ends of an arc, or the whole shape; the shape is redrawn with its
  brush and hand-drawn look (raster and vector shapes alike).
- PDF export (board button, "Export sheets as PDF" for the selection, API
  `export_pdf`): a page per sheet at its size in mm; line, spline and arrow
  strokes and texts are vector graphics, pencil / marker layers, pictures
  and paper are high resolution pictures; the 3D guide is never exported.
- Styled shapes (key O): one drop-down button for circle, ellipse,
  rectangle (Shift: square) and arc, remembering the last one; drawn with
  the last drawing tool (pencil, marker, spline...) with a slight
  hand-drawn look (option); ordinary strokes (undo, erasers, exports).
- "Show / hide the sketches" (shortcut C, V): one checkable button shows or
  hides every sketch of the document; it stays pressed while they are
  shown. API 1.7: `sheets_visible`, `set_sheets_visible`.

### Changed
- One way to create sheets: "New sketch sheet" defaults to the size of the
  3D view, in the camera plane at scale, on transparent paper, with a 3D
  wireframe guide as background (shown on the board, never exported); the
  background can also be a capture of the 3D view or nothing. "Capture 3D
  view" opens the same dialog with the capture preselected (with a board
  open it still puts the capture on that board).
- "Camera orientation" is a plane choice everywhere (New sheet, preferences,
  API `plane="camera"`, sheets from the clipboard); API `format="view"`.
- Croquis is a passive workbench: documentation and docstrings describe a
  generic Python API for scripts, macros and addons; no agent / MCP
  positioning. README mentions that an AI coding agent writes the code.

### Added
- Development tooling: `pyproject.toml` (ruff, pytest markers),
  `.pre-commit-config.yaml`, `.gitattributes`.
- Frozen v0.2.0 fixture documents (`tests/fixtures/legacy/v0.2.0`).
- Unit tests (model, geometry, translations, package metadata) and
  offscreen rendering tests with reference images (`--update-golden`).
- FreeCAD integration tests run inside `freecadcmd` (`tests/run_in_freecad.py`,
  `tests/run_all.sh`): sheet creation, PNG inside the `.FCStd`, save / reopen,
  undo steps, export, legacy v0.2.0 files.
- Vanilla tests: every file written by the addon (and every legacy file)
  opens in a FreeCAD without the addon, with its image plane intact.
- `model.migrate()`: format migrations, applied when a sheet is read.

### Fixed
- Unknown fields, layers and tools written by a newer version of the addon
  are kept (and written back) instead of being dropped or drawn as pencil.

- GitHub Actions CI: lint, unit tests (Python 3.10 / 3.12), rendering
  tests, then FreeCAD 1.0.2 and 26.3rc2 (pinned official AppImages,
  extracted, cached): integration, vanilla and GUI smoke tests, JUnit
  checks and artifacts.
- GUI smoke tests (workbench, commands, board tools through synthetic
  events, undo keys, keyboard guards) and GUI vanilla tests (image plane
  displayed and visible in a 3D view capture without the addon).
- Ctrl+C on the board copies the rendered sheet to the clipboard.
- Panels built from a single model (`panel_model.py`) shown in QML with an
  automatic widget fallback (`bridge.py`, `qml_host.py`,
  `resources/qml/`); preference "Use QML panels". The New sheet dialog and
  the board's tool options use it.
- Custom QML paper / layers palette on the board (widget fallback kept).
- Pictures on sheets: paste with Ctrl+V (clipboard picture or copied image
  files), drag and drop, "Insert image…", "New sheet from clipboard";
  edit tool moves, resizes and rotates them, image panel (opacity, shown in
  the 3D image or not, lock, stacking, delete). Pictures are stored in the
  `.FCStd` (one file property per picture, reduced to the useful resolution
  by default) and drawn in the image plane under the strokes.
- "Capture 3D view" (workbench and board): picture of the document's 3D
  view, never the board, with the sheets hidden, onto a new sheet shaped
  like the view or onto the open board; the camera is kept with the picture
  ("Back to this view"). Shared capture code in `capture.py`.
- 3D view guide (underlay) aligned on the sheet plane: orthographic view
  along the sheet's normal, framed exactly on the sheet in true size, styles
  edges / wireframe / shaded; stored apart from the strokes in the
  `.FCStd`, shown on the board, never in the image plane nor the exports;
  "3D guide…" on the board. The navigation cube is no longer drawn into
  captures.
- API 1.4: `capture_underlay` (mode "plane"), `refresh_underlay`,
  `clear_underlay`; `render_png(include_underlay=True)`.
- Arrow tool (`A`): straight or curved vector arrows, heads at the start
  and / or end (open, filled, dot, size), editable with the edit tool.
- API 1.3: `add_arrow`; strokes accept `"heads"` for arrows.
- Text tool (`T`): text boxes with font, size (mm), bold, italic, colour,
  alignment, wrap width, frame, white background and callout arrow (its tip
  stays put when the box moves); typing keeps every key (no tool change, no
  FreeCAD shortcut); texts stay above strokes and erasers. API 1.6:
  `add_text`, `list_texts`, `edit_text`, `delete_text`.
- Scale tool (`K`) on the board: drag over something of known size, type
  its real length, and the sheet takes the right size in 3D; the scale is
  shown in the status line. API 1.5: `set_scale` (value or segment +
  length); `get_sheet` reports `scale`.
- A sheet created from a 3D view capture is placed in the camera plane, at
  the focal distance, scaled so it lies exactly on the captured view
  (orthographic and perspective); `capture_3d_view(align="camera")` by
  default, `"plane"` for the former XZ placement.
- API 1.2: `capture_3d_view`, `restore_image_view` (GUI only).
- API 1.1: `add_image`, `new_sheet_from_image`, `list_images`,
  `update_image_element`, `delete_image_element`; `create_sheet` accepts
  `format="custom"` with `width_mm` / `height_mm`.
- Public API `freecad.croquis.api` (sheets, strokes, layers, paper,
  PNG rendering, `describe()`) with typed errors (`errors.py`), documented
  in `docs/api.md`, for scripts, macros and other addons.

### Changed
- Supported FreeCAD versions: 1.1.x, 26.3 and 27.1 (development); 1.0 is
  dropped (`freecadmin` 1.1.0). The CI tests 1.1.4, 26.3rc2 and a 27.1
  weekly build.
- Known limitation: a file saved WITHOUT the GUI (API in `freecadcmd`)
  has no GUI data; FreeCAD 1.1 then opens its image
  plane hidden when the addon is absent (26.3 and later show it). Files
  saved from the GUI are not affected.
- New sheets go into one "Croquis" group of the document instead of
  piling up at the root of the tree.
- Sheet format version 2 (migration from v1 on read): new `images` layer
  and `elements` list. Croquis 0.2.0 drops the `elements` of a v2 sheet when
  it saves it (it does not keep unknown fields); later versions keep them.
- The version is read from `package.xml` only.
- The "New sketch sheet" and "Export sheet as PNG" commands go through
  the public API.

### Fixed
- Cool, warm and neutral greys were hard to tell apart: cool greys now lean
  clearly to blue and warm greys to yellow / brown; the palette selector
  shows a colour strip and a tooltip for each family.
- The "edges" and "wireframe" guide styles really switch shapes to
  wireframe (the display modes were queried with the wrong method, so
  faces stayed shaded).
- The board's side panel could be dragged to zero width and looked lost:
  it can no longer collapse, a "Panel" button shows / hides it, the menu
  has "Show the Croquis panel", and editing a sheet again shows it.
- Headless use (API in `freecadcmd`) on a
  machine without display no longer aborts with FreeCAD 1.1: Qt is forced
  to its offscreen platform there (the 1.1 AppImage launcher imposes xcb).
- "Back to this view", captures and the 3D guide stop a running camera
  animation first (with a real display the animation overwrote the camera).
- Updating a sketch no longer resets the size of its image plane: a sheet
  has a `Scale` property (3D mm per sheet mm), and scaling the image plane
  by hand updates it instead of being undone (in the GUI, the image plane
  resized itself when its picture changed).
- Ctrl+C / Ctrl+V on the drawing board no longer reach FreeCAD's copy /
  paste of document objects.

## [0.2.0] - 2026-11-22

### Added
- Grease pencil, white highlight, straight line, tapered spline stroke
  (freehand fitted or control points), soft and whole-stroke erasers,
  vector stroke editing.
- Paper and layer panel on the drawing board.

### Changed
- Leaving the Croquis workbench saves and closes the drawing boards.

## [0.1.0] - 2026-11-22

### Added
- Drawing board with mechanical pencil and alcohol marker, tablet pressure,
  undo / redo.
- Sheet object stored in the document with a linked image plane, PNG export.
