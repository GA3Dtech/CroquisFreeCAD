# Croquis

*Designer-style sketching for FreeCAD: pencil, marker and tapered spline
strokes, rendered as translucent image planes.*

![A Croquis sheet in the 3D scene: the designer sketch completes the partial model, and stays editable](docs/media/g01_overpaint_orbit.gif)

*A Croquis sheet in the 3D scene: the sketch completes the partial model,
and stays editable.*

Product designers usually sketch elsewhere (paper, tablet, Photoshop,
Sketchbook) and then import the result as an image plane to model over it.
**Croquis** lets you draw those sketches directly in FreeCAD. The result is
the very same object as an imported picture (an `Image::ImagePlane` placed
in the scene), but it stays **editable**: the strokes are stored in the
document, and double-clicking the sheet reopens the drawing board.

Two main uses:

1. **Intent sketch before modelling**: draw a side view or a perspective,
   place it on a plane, model over it.
2. **Overpaint**: capture the 3D view, put it under the
   sheet at low opacity, and explore variants with markers on top.

A step-by-step, illustrated walkthrough is in the
[user guide](docs/user_guide.md). A video and an article (both in French)
present the workbench:

- Video: [Croquis for FreeCAD, presentation](https://youtu.be/Lvr3ZJKL0-Y)

  > **Note:** the original video is in French. On YouTube, turn on
  > subtitles and choose *Settings > Subtitles > Auto-translate* to read
  > them in your language.
- Article: [CroquisFreeCAD, a sketching workbench](https://memovideo.ga3d.tech/blog/articles/croquisfreecad-atelier-croquis-ga3d/)

Screenshots show the French interface; the workbench follows the FreeCAD
language (English, French, German, Italian, Spanish).

## Status

Version 0.5.0 (0.6 in development: curved sheets, drawing in the 3D view).

| Feature | State |
|---|---|
| Drawing board in a FreeCAD tab (zoom, pan, fit), closed when leaving the workbench | done |
| Mechanical pencil, grease pencil (pressure fills the grain), white highlight | done |
| Alcohol marker (multiply, no self-darkening within a stroke) | done |
| Straight line and tapered spline stroke (freehand fitted, or control points), editable | done |
| Eraser: soft (pixels) or whole strokes, on all layers or one | done |
| Paper (transparent, white, layout pad, tinted grey, kraft) and layer visibility / opacity | done |
| Tablet pressure, pressure simulated from mouse speed, undo / redo | done |
| Sheet stored in the document, linked image plane on XY / XZ / YZ, PNG export | done |
| Pictures pasted (Ctrl+V), dropped or inserted, new sheet from the clipboard; move, resize, rotate, opacity, stacking | done |
| Manual 3D view capture onto a new sheet or the open board, camera kept ("Back to this view") | done |
| Arrows: straight or curved, heads at the start / end, open / filled / dot | done |
| 3D view guide under the strokes, aligned on the sheet plane in true size, never exported | done |
| Text boxes and callouts: font, size, bold, italic, colour, alignment, wrapping, frame, background | done |
| Scale tool (real length of a segment), sheets from a 3D view placed on the view at scale | done |
| Sketch on a face: transparent sheet laid on a picked face | done |
| Fill tool (paint bucket), background changed afterwards | done |
| Colour palettes (cool, warm and neutral greys, accents), transparent colours | done |
| Camera-aligned guide for an existing sheet | next |
| Sheet from a line: draw a line in the 3D view, get a sheet standing on it, perpendicular to the screen | experimental (0.6) |
| Light table: sketches and model under the sheet seen through it on the board | done (0.6) |
| Sheet on a 3D grid (box or cylinder) shown while placing it | done (0.6) |
| Body and Sketcher sketch from the Croquis toolbar, in the plane of a sheet | done (0.6) |
| Curved sheets: a curve sliding along another, or extruded | experimental (0.6) |
| Drawing directly in the 3D view, on flat and curved sheets | experimental (0.6) |
| Strokes turned into real 3D curves, curved sheets into surfaces | experimental (0.6) |
| Notebook: pages kept off the 3D scene, grouped in the tree, exported as one PDF | done |
| Sheets and notebook pages on TechDraw pages, kept up to date | done |
| Screen capture of a region (any application, or FreeCAD's window) into the board or a notebook page | done |
| Spreadsheet ranges as tables on sheets and notebook pages, following the spreadsheet | done |
| Styled shapes (circle, ellipse, rectangle, arc) | done |
| SVG export, chisel tip, custom palettes | later |

The full design (in French) is in [docs/specification_fr.md](docs/specification_fr.md).

### Files open without Croquis

Every file written by Croquis opens in a plain FreeCAD, without the addon:
the sketches are ordinary image planes holding their last render (strokes,
pictures, texts), exactly like imported pictures. Only editing needs
Croquis.

![A sheet is a plain Image::ImagePlane in the document](docs/images/09_annotation_in_3d_view.png)

*An annotation is a plain `Image::ImagePlane` in the tree and the 3D view.*
 This is checked by the test suite (`tests/vanilla`) on every
change, on FreeCAD 1.1, 26.3 and 27.1.

## Installation

**From the Addon Manager**: in *Edit > Preferences > Addon Manager*, add a
custom repository with the URL `https://github.com/GA3Dtech/CroquisFreeCAD`
and the branch `main`. Then open the Addon Manager, search for "Croquis",
install it and restart FreeCAD.

<p>
<img src="docs/images/02_install_custom_repository.png" width="49%" alt="Adding Croquis as a custom repository in the Addon Manager preferences">
<img src="docs/images/03_addon_manager_croquis.png" width="49%" alt="Croquis found in the Addon Manager">
</p>

**By hand**: clone the repository into the `Mod` folder of your FreeCAD
user data directory (here FreeCAD 1.1 on Linux), then restart FreeCAD:

```
git clone https://github.com/GA3Dtech/CroquisFreeCAD ~/.local/share/FreeCAD/v1-1/Mod/CroquisFreeCAD
```

Requires FreeCAD 1.1 or newer (tested on 1.1.x, 26.3 and the 27.1 development builds).

## Usage

![The Croquis workbench toolbar](docs/images/23_workbench_toolbar.png)

| Command | What it does |
|---|---|
| **New sketch sheet** | Choose a format, resolution, paper and plane; creates a `Croquis` sheet and its image plane, and opens the drawing board. |
| **Edit sketch sheet** | Reopens the drawing board of the selected sheet (or double-click the sheet in the tree, from any workbench). |
| **New sheet from clipboard** | Creates a sheet shaped like the picture in the clipboard (screenshot, copied image), with the picture on it, and opens the board. With a notebook (or one of its pages) selected, the sheet is a new page of it. |
| **New notebook page** | Adds a page (A4 portrait, white) to the selected notebook, else to the document's first one, else to a new notebook, and opens the board. |
| **Screen capture** | Freezes the screen; drag a rectangle over anything (a TechDraw view, a web page, a PDF, another application; `Esc` or right click cancels). The picture goes onto the open board at its size on screen, else onto a new notebook page shaped like it. Where the system refuses a full screen capture (Wayland), FreeCAD's own window is offered. |
| **Sketch on a face** | Click a face of the model (or select it first): a transparent sheet is laid on it, framed on the face, facing out, up as seen on screen, with a shaded 3D guide of the face under the strokes, and the board opens. Ideal to annotate a part; on a curved face the sheet takes the tangent plane at the click. |
| **Sheet on the 3D grid** | Shows a grid (box or cylinder) around the model, only until you click: a line gives the plane through it, a cell the plane along that wall, a circle the cylinder of that radius. The new sheet covers that surface, and you draw on it at once in the 3D view; the same button in the drawing bar adds the next one. |
| **Sheet from a line** | (Experimental, see [Drawing in space](#drawing-in-space-experimental).) Drag a line in the 3D view (`Shift`: 15° steps): a flat sheet stands on it, perpendicular to the screen, at the depth of the model under the line. The view turns to it and the board opens. |
| **Curved sheet** | (Experimental.) Select two crossing curves (edges, or sheets: their last stroke is used): one slides along the other and makes the surface of a new sheet. With one curve, it is extruded on both sides. Then draw on it in the 3D view. |
| **Draw in the 3D view** | Click a sheet in the 3D view, flat or curved, and draw on it there. Click another one to go on with it; `Tab` chooses among sheets one over the other; `Esc`: finish. The bar has the board's drawing tools, the shapes (circle, ellipse, rectangle, arc) and *Edit vector strokes*, to move and reshape lines, splines and shapes. |
| **Strokes to 3D curves** | (Experimental.) Turns the lines, splines, arrows and shapes of the selected sheets into real curves, to model with them. |
| **Insert image…** | Puts a picture file on the selected sheet. |
| **Insert table…** | Puts cells of a spreadsheet of the document on the selected sheet (or its open board) as a table that follows the spreadsheet. |
| **Capture 3D view** | Takes a picture of the document's 3D view (resolution, background, sheets hidden) onto a new sheet or the open board, to draw, arrow and write on it; the picture remembers the camera ("Back to this view" in its panel). |
| **Export sheets as PDF** | Saves the selected sheets (or every page of a selected notebook) as one PDF, a page per sheet; lines, splines, arrows and texts stay vector graphics. |
| **Export sheet as PNG** | Saves the selected sheet as a PNG (transparent where the paper is transparent). |
| **Send to TechDraw** | Puts the selected sheet or page on the selected TechDraw page, else on a new A4 page, fitted on it, and opens the page. The view follows the sheet each time it is written. |
| **Show / hide the sketches** | Shows or hides every sketch sheet of the document at once (`C`, `V`); notebook pages stay hidden. |
| **Curved sheet to surface** | (Experimental. Menu and tree context menu.) Turns the surface of a curved sheet into a real face. |
| **New Part** / **New Body** / **New sketch on the selection** | FreeCAD's own *New Part* and *New Body*, and a Sketcher sketch on the selected face or plane, or in the plane of the selected Croquis sheet, to trace the drawing with constraints. |
| **Move or rotate** | FreeCAD's *Transform* tool on the selected sheet (no need to find its image in the tree), body, part or object. Nothing selected: the only sheet, or the one you click. Also in the bar while drawing in the 3D view: the drawing goes on once it is moved. |
| **Move to notebook** / **Show in 3D** | (Menu and tree context menu.) Makes the selected sheets pages of the notebook, off the 3D view, or takes pages out of it, back in the scene. |

![New sheet dialog](docs/images/05_new_sheet_dialog_qml.png)

*New sheet: format, resolution, paper, image plane (camera or main
planes) and background.*

**Sketch on a face**: click a face, draw, and the note lands on the part.

![Sketch on a face](docs/media/g07_sketch_on_face.gif)

**New sheet from clipboard**: copy a picture (here from a web page), make
a sheet of it, give it its real size with the Scale tool (`K`), then place
it in 3D with *Transform*.

![Sheet from the clipboard, scaled and placed in 3D](docs/media/g08_sheet_from_clipboard_scale.gif)

### Sheet on the 3D grid

![Picking a plane of the box grid, and a cylinder](docs/images/31_sheet_on_grid.png)

No offsets from the origin to type: hover the grid, the surface lights up
with its position, click. `Up` / `Down` or `Shift` + wheel step through the
parallel planes, the camera turns as usual. The bar at the top sets the shape
(box, cylinder along X, Y or Z), the step and the size, both automatic by
default; the lines sit on round coordinates, the orange ones pass through the
origin. With a round face selected first, the cylinder takes its axis and
radius.

### See what is below

![The same sheet without and with the light table](docs/images/32_see_below.png)

The board works like a light table: the sketches lying on or behind the
sheet, and the model, show through it in true size, even through an opaque
paper. It is on by default; the button beside the tools, or `X`, switches it,
and its menu chooses *Sketches below* (Croquis and Sketcher ones), *Model
below*, *In front of the sheet too*, and how strongly it all shows. Only a help
for drawing: never stored, never exported.

### Drawing in space (experimental)

Off by default: tick *Drawing in space (experimental)* in *Edit >
Preferences > Croquis* to get these commands, at the right end of the
toolbar (*Draw in the 3D view* is always there). They are still being tested
and may change.

![Drawing on a curved sheet in the 3D view](docs/images/30_draw_in_3d.png)

*A curved sheet, drawn on directly in the 3D view: marker, splines, arrow
and text follow the surface.*

1. **Sheet from a line**: drag a line where a plane is needed, draw a
   spline on it. Do it again across the first sheet.
2. **Curved sheet** with both sheets selected: the two splines make a
   surface, one sliding along the other.
3. **Draw in the 3D view**: the pen lands on the sheet, with the tools,
   pressure, colours and undo of the board, from the small bar at the top
   of the view. Away from the sheet, and with the other mouse buttons, the
   view turns as usual.
4. **Strokes to 3D curves**: the splines become real curves on that
   surface, ready for Part, Curves or PartDesign.

A transparent curved sheet shows a light tint and a grid. To keep only the
drawing once it is done, right-click the sheet in the tree and untick *Show
the surface when not drawing*: the surface comes back by itself each time
you draw on it in the 3D view. Its size comes from its curves: *Sheet
size…*, the scale tool and the 3D guide are for flat sheets. The source
curves are read once.

### Notebook

A notebook keeps pages in the document without putting them in the 3D
scene: catalogue scans, formula pages, freehand notes kept at hand during
the design. It is a plain group under *Croquis* in the tree; its pages are
ordinary sheets (strokes, pictures pasted with `Ctrl+V`, texts, arrows)
whose image plane exists but is hidden, so the file opens in any FreeCAD
with every page's picture kept. Pages keep their order (the tree order;
`api.move_to_notebook` with an index reorders them); *Export sheets as
PDF* with the notebook selected writes them all, in order.

![A notebook in the tree: its pages stay off the 3D view, next to an ordinary sheet](docs/images/25_notebook_in_tree.png)

*Notebook "Carnet" with its pages under Croquis; only the ordinary sheet
(the "weak point" note) shows in the 3D view.*

*Screen capture* fills a notebook quickly: a TechDraw view, a supplier's
web page, a datasheet in a PDF reader, each becomes a page (or lands on
the open board). It is a picture: capture it again when the source
changes.

![A notebook page with screen captures of the model, arrows and a sketch](docs/images/27_notebook_page_captures.png)

*A "To do" page: a capture of the annotated 3D view, details captured on
the fly, arrows and a sketch.*

**Tables**: *Insert table…* (board toolbar, or the command with a sheet
selected) puts a range of a spreadsheet on the sheet: values with their
units, bold / italic / underline, colours, alignment, column widths and
row heights. It follows the spreadsheet: read again each time the sheet
is written (board closed, *Update 3D*, save) and when the board opens.
With the edit tool (`V`), move, resize and rotate it like a picture; its
panel changes the cells and the grid. It is vector in the PDF. Merged
cells show as separate cells.

![A notebook page with a table from the spreadsheet, a capture and a picture](docs/images/26_notebook_page_table.png)

*A page with a title, a table of the document's spreadsheet (selected:
its panel sets the cells and the grid) and pictures of the model.*

### TechDraw

*Send to TechDraw* shows a sheet or a notebook page on a TechDraw page,
next to a spreadsheet (`DrawViewSpreadsheet`), views of the model and the
title block, ready to print. The view is a plain TechDraw image view
(`DrawViewImage`) holding a copy of the render in the document, at the
sheet's size in mm times its scale (fitted on the page by default, at most
1:1): it opens without Croquis, even after the file is moved, and it is
updated each time the sheet is written (board closed, *Update 3D*, save).

![A notebook page on a TechDraw page, next to a spreadsheet view and a dimensioned view](docs/images/29_techdraw_page.png)

*A notebook sketch on a TechDraw page, with a dimensioned view of the
model and a TechDraw spreadsheet view.*

The drawing board belongs to the Croquis workbench: switching to another
workbench writes the strokes into the document and closes it. The sheet then
stays in the scene as a plain image plane, to be used like any imported
picture.

### Tools

![The drawing board toolbar](docs/images/24_board_toolbar.png)

| Key | Tool | Layer | Notes |
|---|---|---|---|
| `P` | Mechanical pencil | Construction | Pressure drives the opacity, light graphite grain. |
| `G` | Grease pencil | Lines | Pressure drives width and density; a light touch shows the paper grain. |
| `M` | Alcohol marker | Marker | Multiply: overlapping strokes darken, a stroke never darkens itself. |
| `W` | White highlight | Highlights | For reflections, best on tinted paper. |
| `L` | Straight line | Lines | Tapered vector line, drag from end to end; `Shift` snaps to 15°. |
| `S` | Spline stroke | Lines | Thin, wide in the middle, pointed. *Freehand* is smoothed into Bezier curves; *Control points*: click the points, click the last one again (or double-click, `Enter`, right-click) to finish, `Backspace` removes the last point, `Esc` cancels. |
| `A` | Arrow | Lines | Straight (drag tail to tip, `Shift` 15°) or curved (freehand or control points); heads at the end and / or start, open, filled or dot; editable with `V`. |
| `O` | Shapes | (of the drawing tool) | Circle, ellipse, rectangle or arc from one drop-down button (the last shape is kept): drag to draw, `Shift` for circle / square / half circle, `Esc` cancels; drawn with the last drawing tool, slightly hand-drawn; reshape it with `V` (corners, arc ends and radius, move). |
| `T` | Text box | Lines | Click to write (Escape or a click elsewhere validates, double-click to edit); font, size, bold, italic, colour, alignment, wrap width, frame, white background and callout arrow in the text panel; with `V`, drag the box, its width handle or the callout tip. |
| `K` | Scale | – | Drag over something of known size and type its real length: the sheet takes the right size in 3D (shown as "3D scale 1:n"). |
| `B` | Fill | Marker | Click inside an area closed by the drawing: it is filled under the lines, multiplied like a marker; pick a see-through colour (alpha in the colour dialog, or the opacity box) for a light wash. Colour tolerance, closing of small gaps, and boundaries (everything shown, 3D guide included, or the drawing only) in the tool options. Undo and erasers work on it. |
| `E` | Eraser | All or one | *Soft* removes pixels; *Whole strokes* deletes every stroke it touches. |
| `V` | Edit vector strokes | – | Click a line or spline: drag its anchors, handles or the whole stroke; colour, size, opacity and width profile apply to it; `Delete` removes it. |

![An arrow and a bold text box: a "weak point" callout in a few seconds](docs/media/g02_arrow_and_text.gif)

*Arrow and text box: a callout in a few seconds.*

<p>
<img src="docs/images/10_board_pencil_marker_lines.png" width="49%" alt="Raster tools: pencil, grease pencil, alcohol marker, white highlight, and tapered straight lines">
<img src="docs/images/11_spline_control_points.png" width="49%" alt="Spline stroke from control points, reshaped with the edit tool">
</p>

*Left: pencil, grease pencil, marker, white highlight and straight lines.
Right: a spline from control points, reshaped with the edit tool.*

![Fill tool: a see-through wash inside a circle](docs/media/g06_fill_tool.gif)

*Fill tool: a see-through wash inside a circle, like a highlighter.*

**Colours**: the colour button opens a dialog with an alpha channel; the
palette drop-down next to it holds the built-in palettes (cool, warm and
neutral greys, accents), one click per swatch.

**Pictures**: `Ctrl+V` pastes the clipboard picture (or image files copied
in a file manager), image files can be dropped on the board, and
*Insert image…* opens a file. A picture fits the sheet without distortion;
with the edit tool (`V`) drag it, resize it by a corner (`Shift`: free
proportions), rotate it with the round handle; its panel sets opacity,
whether it shows in the 3D image, lock, stacking. Erasers never touch
pictures. `Ctrl+C` copies the rendered sheet.

**Background**: *Background…* on the board changes the paper and the
background at any time, with the choices of the New sheet dialog: a 3D
guide (below), a capture of the 3D view filling the sheet, or none.

**3D guide**: the *Background…* dialog captures the model seen along the
sheet's normal, framed on the sheet in true size (edges, wireframe or
shaded), and shows it under the strokes: a stroke drawn on an edge falls on
it in 3D. The guide never goes into the image plane nor the exports; its
opacity is in the layer panel.

With the raster tools, `Shift` at the press draws a straight line. Line and
spline strokes have a width profile: position of the widest point, start
taper and end taper (0 % blunt, 100 % pointed).

| Input | Action |
|---|---|
| `[` / `]` | Smaller / larger tool |
| `Ctrl+Z`, `Ctrl+Shift+Z` / `Ctrl+Y` | Undo / redo |
| Mouse wheel | Zoom around the cursor |
| Middle button drag, or `Space` + drag | Pan |
| `X` | See what is below: the sketches and the model under the sheet, through its paper |
| `F` | Fit the sheet in the window |

*Sheet size…* on the board adds room on any side of the sheet afterwards
(in mm, negative values trim it): the drawing stays where it is on the
paper and in 3D.

The side panel sets the paper and the visibility and opacity of each layer
(Highlights, Lines, Marker, Construction, Images, Underlay, top to bottom).

The 3D view follows the board live: a moment after each change the image
plane shows the drawing (display only, no undo step per stroke). Closing
the board, *Update 3D* or saving the document writes the strokes into the
document and regenerates the image plane, as one undo step in FreeCAD.
Live update can be turned off in *Edit > Preferences > Croquis*.

### Preferences

*Edit > Preferences > Croquis* sets the language (same as FreeCAD, or
forced), QML or classic widget panels, the defaults of new sheets, live 3D
update, the guide of *Sketch on a face*, whether FreeCAD hides during a
*Screen capture*, the 3D grid, what is seen below the sheet, the experimental *Drawing in space* commands, and the
pen input (pressure curve, pressure from mouse
speed, smoothing).

![Croquis preferences](docs/images/04_preferences_croquis.png)

## Tests

```
tests/run_all.sh            # lint, translations, unit, render, FreeCAD, vanilla, GUI
tests/run_all.sh unit       # or render / freecad / vanilla / gui
```

Unit and rendering tests run on plain Python (pytest, PySide6, numpy); the
other levels run inside a FreeCAD AppImage (`FREECAD_APPIMAGE`). The CI runs
them all on FreeCAD 1.1.4, 26.3 and a 27.1 development build, including a check that every file
written by Croquis opens in a FreeCAD **without the addon**, its image plane
intact.

## Python API

`freecad.croquis.api` is a stable, documented Python API for scripts,
macros and other addons (millimetres, `#rrggbb` colours, plain Python
results, typed errors, one undo step per call). It works in the GUI and in
`freecadcmd`. Full reference: [docs/api.md](docs/api.md).

```python
from freecad.croquis import api
doc = App.ActiveDocument
s = api.create_sheet(doc, format="A4L", plane="XZ")
api.add_strokes(s["name"], [{"tool": "spline", "points": [[30, 150], [120, 60], [260, 140]]}],
                doc=doc)
api.export_png(s["name"], "/tmp/sketch.png", doc=doc)
```

Croquis is a passive workbench: it runs nothing at startup, opens no
network connection and contains no server or AI client.

## Translations

User-facing texts are English in the code and translated through
`freecad/croquis/translations/<code>.json` (French, German, Italian,
Spanish). `python3 tools/i18n.py check` lists missing entries, `update` adds
them. The language follows FreeCAD or can be forced in
*Edit > Preferences > Croquis*.

## Development

An AI coding agent is used to write this workbench. Every change goes
through the test suite and the CI described above.

## License

LGPL-2.1-or-later, see [LICENSE](LICENSE).
