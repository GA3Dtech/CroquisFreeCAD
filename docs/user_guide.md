# Croquis user guide

A walkthrough of the Croquis workbench, from installation to export, with
screenshots of each step. The reference tables (every command, tool and
shortcut) are in the [README](../README.md); scripting is in the
[Python API](api.md). The whole tour is also shown in a
[presentation video](https://youtu.be/Lvr3ZJKL0-Y). The original video is
in French: on YouTube, turn on subtitles and choose *Settings > Subtitles >
Auto-translate* to read them in your language.

The screenshots show the French interface. Croquis follows the FreeCAD
language (English, French, German, Italian, Spanish), so the labels below
are given in English.

- [Installation](#installation)
- [The workbench](#the-workbench)
- [A new sheet](#a-new-sheet)
- [Drawing](#drawing)
- [Arrows, texts and shapes](#arrows-texts-and-shapes)
- [Colours and fills](#colours-and-fills)
- [Sketch on a face](#sketch-on-a-face)
- [A sheet from the clipboard, at scale](#a-sheet-from-the-clipboard-at-scale)
- [Capturing the 3D view](#capturing-the-3d-view)
- [Back in 3D](#back-in-3d)
- [Sheet on the 3D grid](#sheet-on-the-3d-grid)
- [See what is below](#see-what-is-below)
- [Drawing in space](#drawing-in-space)
- [From the sketch to the model](#from-the-sketch-to-the-model)
- [Notebook](#notebook)
- [TechDraw](#techdraw)
- [Exports](#exports)
- [Preferences](#preferences)

## Installation

Open *Edit > Preferences > Addon Manager* and add a custom repository:
URL `https://github.com/GA3Dtech/CroquisFreeCAD`, branch `main`.

![Adding Croquis as a custom repository in the Addon Manager preferences](images/02_install_custom_repository.png)

Open the Addon Manager (*Tools > Addon Manager*), search for "Croquis",
install it, then restart FreeCAD.

![Croquis found in the Addon Manager](images/03_addon_manager_croquis.png)

Croquis needs FreeCAD 1.1 or newer.

## The workbench

Select the *Croquis* workbench. Its toolbar holds, from left to right:

![The Croquis workbench toolbar](images/23_workbench_toolbar.png)

1. **New sketch sheet**
2. **Edit sketch sheet** (or double-click a sheet in the tree)
3. **New sheet from clipboard**
4. **Capture 3D view**
5. **Sketch on a face**
6. **Insert image…**
7. **Export sheets as PDF**
8. **Export sheet as PNG**
9. **Show / hide the sketches** (`C`, `V`)

## A new sheet

**New sketch sheet** asks for:

- **Format**: the proportions of the 3D view, A5 to A3 portrait or
  landscape, a 200 mm square, or a custom size in mm.
- **Resolution**: 72 to 300 dpi.
- **Paper**: transparent, white, layout pad, tinted grey or kraft.
- **Image plane**: facing the camera, or on XY (top), XZ (front) or YZ
  (side).
- **Background**: a 3D guide of the model under the strokes (black edges
  on white, wireframe or shaded), a capture of the 3D view, or none.

![New sheet dialog, QML panel](images/05_new_sheet_dialog_qml.png)

The same dialog exists as classic widgets, for systems where Qt Quick is
missing or draws badly (*Use QML panels* in the preferences):

![New sheet dialog, classic widget panel](images/06_new_sheet_dialog_widgets.png)

The 3D guide is framed on the sheet in true size, so a stroke drawn on an
edge falls on it in 3D. It never goes into the image plane or the exports.
*Background…* on the board changes the paper and the background later.

## Drawing

The board opens in a FreeCAD tab. Its toolbar holds the tools, the colour,
the palette, the size and the opacity:

![The drawing board toolbar](images/24_board_toolbar.png)

The raster tools work like their paper counterparts: the mechanical pencil
(`P`) for construction lines, the grease pencil (`G`), the alcohol marker
(`M`, overlapping strokes darken but a stroke never darkens itself) and the
white highlight (`W`). The straight line (`L`) draws a tapered vector line.
With a tablet, pressure drives the width and density; with a mouse,
pressure is simulated from the speed.

![Raster tools: pencil, grease pencil, alcohol marker, white highlight, and tapered straight lines](images/10_board_pencil_marker_lines.png)

The spline stroke (`S`) is thin, wide in the middle and pointed. Draw it
freehand (smoothed into Bezier curves) or click control points. The edit
tool (`V`) then moves its anchors and handles, and sets its width profile.

![Spline stroke from control points, reshaped with the edit tool](images/11_spline_control_points.png)

The side panel sets the paper and, for each layer, its visibility and
opacity: Highlights, Lines, Marker, Construction, Images, Underlay (the 3D
guide).

## Arrows, texts and shapes

An arrow (`A`) and a text box (`T`) make a callout in a few seconds. Arrows
are straight or curved, with open, filled or dot heads at either end.
Texts have a font, size, bold, italic, colour, alignment, wrap width, frame,
white background and an optional callout arrow.

![An arrow and a bold text box: a "weak point" callout](images/07_board_arrow_and_text.png)

The Shapes button (`O`) draws a circle, an ellipse, a rectangle or an arc
with the last drawing tool, slightly hand-drawn (*Hand-drawn look* in the
tool options; with the edit tool it also applies to the selected shape).
`Shift` gives a circle, a square or a half circle.

![A red circle drawn with the Shapes tool](images/08_board_circle.png)

Shapes stay editable with `V`: corners, arc ends and radius, position.

![An arc from the Shapes drop-down, editable afterwards](images/14_shapes_arc.png)

## Colours and fills

The colour button opens a colour dialog with an **alpha channel**: a
see-through colour sets the opacity of the tool, or of the selected
stroke. The palette drop-down next to it holds the built-in palettes (cool,
warm and neutral greys, accents).

![Colour dialog with the alpha channel, and the palettes in the toolbar](images/12_colour_palettes.png)

The fill tool (`B`) fills an area closed by the drawing, under the lines,
multiplied like a marker. Its options set the colour tolerance, the gaps
closed in the line work, and the boundaries: everything shown (the 3D
guide too, to fill a face of the model) or the drawing only.

![Fill tool: a see-through wash inside the circle](images/13a_fill_tool_board.png)

The fill is stored as outlines, so it stays sharp in 3D and in the PDF:

![The fill seen in the 3D view](images/13b_fill_result_in_3d.png)

## Sketch on a face

**Sketch on a face**: click a face of the model (or select it first). A
transparent sheet is laid on it, framed on the face, with a shaded guide of
the face under the strokes, and the board opens.

![A transparent sheet laid on a face, with the guide of the face](images/15_sketch_on_face_board.png)

Close the board: the annotation lands exactly on the part.

![The annotation on the part in 3D](images/16_sketch_on_face_3d.png)

## A sheet from the clipboard, at scale

Copy a picture (a screenshot, an image from a web page), then **New sheet
from clipboard**: the sheet takes the shape of the picture.

![A picture from the clipboard on a new sheet](images/17_clipboard_picture_on_board.png)

The Scale tool (`K`) gives the sheet its real size: drag over something of
known size and type its length.

![The Scale tool: typing the real length of a segment](images/18_scale_tool_dialog.png)

The sheet now has the right size in 3D; place it with *Transform*:

![The sheet placed at scale in the 3D scene](images/19_clipboard_sheet_placed_in_3d.png)

## Capturing the 3D view

**Capture 3D view** takes a picture of the 3D view: resolution, background
(as in the view, white or transparent), sheets hidden or not, on a new
sheet or on the open board.

![The Capture 3D view dialog](images/21_capture_3d_view_dialog.png)

Then draw, arrow and write over it. The picture remembers the camera:
*Back to this view* in its panel restores it.

![A capture of the 3D view on the board](images/22_capture_on_board.png)

## Back in 3D

Closing the board, *Update 3D* or saving the document writes the strokes
into the document. The 3D view follows the board live while drawing. The
sheet is a plain image plane in the scene, which any FreeCAD opens, even
without Croquis:

![An annotation as a plain image plane in the tree and the 3D view](images/09_annotation_in_3d_view.png)

Sketches complete a partial model and stay editable: double-click a sheet
in the tree to reopen its board.

![Intent sketch placed in the scene, model built over it](images/01_overpaint_sketch_over_model.png)

## Sheet on the 3D grid

**Sheet on the 3D grid** shows a grid around the model, seen from inside:
only its far walls, whichever way you turn. It exists only while you choose;
it is never in the document and never in the way of a selection.

![Picking a plane of the box grid, and a cylinder](images/31_sheet_on_grid.png)

- On a **line**, the plane through that line lights up; on a **cell**, the
  plane parallel to that wall. A label gives its position (`X = 40 mm`).
- The **cylinder** has planes holding the axis (every 15°), planes across it,
  and cylinders: hover a circle of the disc. A cylinder gives a curved sheet
  all around, read from outside.
- `Up` / `Down`, or `Shift` + wheel, step to the next parallel plane. In a
  front view, that is how to choose the depth.
- **Click** to lay the sheet: it covers that section of the grid, and you draw
  on it at once in the 3D view, which only turns if the plane is seen from
  its edge. `Esc`, or the command again, cancels.
- The grid button in the drawing bar adds the next sheet: sketch, add a
  sheet, go on, with the same tool and colour. To work flat, *Edit sketch
  sheet* or a double-click in the tree opens the 2D board at any time.

The bar at the top sets the shape, the step between the lines and the size.
*Auto* fits the model, on round coordinates; orange lines pass through the
origin. Select a round face before the command to centre a cylinder on it.

## See what is below

On the board, a sheet is a light table: what lies under it shows through,
whatever its paper.

![The same sheet without and with the light table](images/32_see_below.png)

- **Sketches below**: the other sheets, flat or curved, in true size and at
  their place, without their paper and even through the model. A sheet
  crossing this one is cut at the crossing; a perpendicular one, seen from
  its edge, does not show. Sketcher sketches and Draft drawings show as clear
  blue lines, whatever their colour in the 3D view, even through the model.
- **Model below**: the part of the model behind the sheet. With a 3D guide
  under the drawing, the guide already shows it and this one steps aside.

- **In front of the sheet too**: off by default. *Below* means behind the
  sheet, seen from its front; tick this when the sheet stands behind the
  model or crosses it, and the part before it shows as well.
- **Strength**: how clearly all this shows, live.

The button beside the tools, or `X`, switches everything; the arrow next to it
opens these settings, also found in the preferences (ticking one switches the
light table on). What is
hidden in the 3D view, and notebook pages, stay hidden. The picture is taken
again each time the board comes to the front; press `X` twice after moving
something. Nothing of it is stored, exported, copied or used by the fill tool.
A curved sheet has no light table: draw on it in the 3D view.

## Drawing in space

**Draw in the 3D view** is always at hand, beside *Edit sketch sheet*. The
other commands are experimental and off by default: tick *Drawing in space
(experimental)* in *Edit > Preferences > Croquis*. They appear at once, and
unticking it hides them again; the sheets already made stay as they are.

**Sheet from a line** replaces the choice of a plane: turn the model, drag
a line in the 3D view (`Shift` for 15° steps, `Esc` cancels). The sheet
holds that line and your line of sight, at the depth of the model under the
line. The view turns to face it and the board opens.

**Curved sheet** makes a surface out of two crossing curves, one sliding
along the other. The curves can be edges of the model, or strokes: select
two sheets, their last stroke is used. They need not touch exactly. With a
single curve selected, it is extruded on both sides, like a rolled sheet of
metal.

**Draw in the 3D view** first asks for the sheet, flat or curved: it lights
up under the pointer with its name, a click takes it. Where several lie one
over the other, the one with a stroke under the pointer comes first, and
`Tab` or `Shift` + wheel goes to the next. A sheet already selected, or the
only one shown, is taken at once.

To go on with another sheet, click it beside the current one, or press `Tab`
(or the sheet's name in the bar) to choose again. The tool, the colour and
the settings follow you; undo belongs to each sheet.

![Going on with another sheet, lit up under the pointer](images/33_pick_sheet.png)

A bar
at the top of the view holds the tools, undo, the colour, *Look straight at
the sheet*, *Move or rotate* and *Finish*. The shapes' button opens the list:
circle, ellipse, rectangle, arc. Tool keys (`P`, `G`, `M`, `L`, `S`…), `Ctrl+Z`,
`[` and `]` work as on the board, whose tab stays open beside. Off the
sheet, the left button does what it always does.

**Edit vector strokes** (`V`) works there too: click a line, a spline or a
shape, its control points show; drag the stroke to move it, a point to
reshape it, even beside the sheet. The colour and `[` `]` change the selected
stroke, `Delete` removes it, `Esc` unselects it (once more: finish). Texts and
pictures move the same way.

![Drawing on a curved sheet in the 3D view](images/30_draw_in_3d.png)

**Strokes to 3D curves** turns lines, splines, arrows and shapes into real
curves lying on the sheet, and **Curved sheet to surface** its surface into
a face: the sketch becomes the start of the model.

The surface shows as a light tint with a grid. When the drawing is done,
right-click the sheet in the tree and untick *Show the surface when not
drawing*: only the strokes remain. The surface comes back while you draw on
the sheet in the 3D view, and goes away when you finish.

Good to know:

- The drawing keeps its lengths along the two curves. Elsewhere it
  stretches a little when both are curved; an extruded sheet never does.
- The curves are read once: edit them, then make the sheet again.
- Without Croquis, FreeCAD shows neither the surface nor its picture, but
  the flat render is kept in the sheet's hidden image plane, and the
  curves and faces you made are ordinary Part objects.

## From the sketch to the model

The left end of the toolbar saves a change of workbench:

- **New Part** and **New Body** are FreeCAD's own commands.
- **New sketch on the selection**: with a Croquis sheet selected, a Sketcher
  sketch opens in its plane, in the active body if there is one, with your
  drawing under it to trace. With a face or a plane selected, or nothing, it
  is PartDesign's own *New sketch*.

- **Move or rotate**: FreeCAD's *Transform* tool, with its arrows, on what is
  selected: a sheet (picked in the tree or in the view), a body, a part, any
  object. With nothing selected it takes the only sheet, or the one you click.
  *OK* or the command again keeps the new place, *Cancel* puts it back; it is
  one undo step. While drawing in the 3D view, the same button in the drawing
  bar moves the sheet you draw on, then you go on drawing. A curved sheet
  stays on its curves and does not move.

The sketch is placed once: moving the sheet afterwards does not move it.
FreeCAD opens the sketch in the Sketcher workbench, so the drawing boards are
saved and closed.

## Notebook

Some pages belong to the design but not to the 3D scene: a supplier's
catalogue page, a sheet of formulas, quick notes. Keep them in a
**notebook**.

- **New notebook page** adds an A4 portrait page to the selected notebook
  (or to the document's first one, or to a new notebook) and opens its
  board. Paste a scan with `Ctrl+V`, write, draw, as on any sheet.

  ![A sketch on a notebook page](images/28_notebook_page_sketch.png)

- **New sheet from clipboard** with a notebook (or one of its pages)
  selected makes the clipboard picture a new page.
- **Move to notebook** (menu or tree context menu) turns selected sheets
  into pages; **Show in 3D** puts pages back in the scene.
- **Export sheets as PDF** with the notebook selected writes every page,
  in order, into one PDF.
- **Screen capture** freezes the screen: drag a rectangle over anything
  (a TechDraw view, a web page, a PDF, another application); `Esc` or a
  right click cancels. The picture goes onto the open board at its size
  on screen, else onto a new notebook page shaped like it. To capture an
  application hidden behind FreeCAD, tick *Hide FreeCAD while capturing
  the screen* in the preferences. On Wayland, where the system refuses a
  capture of the whole screen, only FreeCAD's window is offered. A capture
  is a picture: take it again when the source changes.

  ![A notebook page with screen captures, arrows and a sketch](images/27_notebook_page_captures.png)

- **Insert table…** (board toolbar, or the command with a sheet selected)
  puts cells of a spreadsheet of the document on the page: choose the
  spreadsheet and the range (`A1:D12`; empty: every filled cell). The
  table shows the values with their units and style, column widths and
  row heights; it is read again each time the sheet is written and when
  its board opens, so it follows the spreadsheet. Move, resize and rotate
  it with the edit tool (`V`); its panel changes the cells and the grid.
  In the PDF it stays vector. Merged cells show as separate cells.

  ![A table of the spreadsheet on a notebook page, selected, with its panel](images/26_notebook_page_table.png)

The notebook is a plain group under *Croquis* in the tree. Its pages keep
their image plane, hidden, so the file opens in any FreeCAD with the
pages' pictures. *Show / hide the sketches* leaves them hidden.

![The notebook in the tree, its pages off the 3D view](images/25_notebook_in_tree.png)

## TechDraw

**Send to TechDraw** puts the selected sheet or notebook page on the
selected TechDraw page, or on a new A4 landscape page, fitted on it, and
opens the page. Add a spreadsheet view, views of the model and the title
block there: values, notes and sketches on one printable page.

![A notebook page on a TechDraw page, with a dimensioned view and a spreadsheet view](images/29_techdraw_page.png)

The view follows the sheet: each time the sheet is written (board closed,
*Update 3D*, document saved), the page shows the new picture. It is a
plain TechDraw image view holding a copy of the picture in the document,
at the sheet's size in mm times its scale, so the page shows it without
Croquis and after the file is moved. Its *Croquis Scale* property is the
size on the page (1 = true size); TechDraw's own *Scale* is computed from
it. After editing *Croquis Scale*, the view takes it the next time the
sheet is written (or with `api.update_techdraw_views`).

## Exports

**Export sheets as PDF** saves the selected sheets as one PDF, a page per
sheet; lines, splines, arrows, fills and texts stay vector graphics.
**Export sheet as PNG** saves one sheet as a picture (transparent where the
paper is transparent).

![Exporting the selected sheets as one PDF](images/20_export_pdf_dialog.png)

## Preferences

*Edit > Preferences > Croquis*:

- **Interface**: language (same as FreeCAD, or forced; applied after a
  restart) and QML or classic widget panels.
- **New sheets**: default format, resolution, paper and image plane.
- **3D view**: live update of the 3D view after each change, and the guide
  of *Sketch on a face*.
- **Screen capture**: hide FreeCAD during the capture, to reach the
  applications behind it.
- **See what is below**: on or off, sketches, model, opacity.
- **Sheet on the 3D grid**: its shape, step and size.
- **Experimental**: *Sheet from a line*, *Curved sheet*, *Strokes to 3D
  curves* and *Curved sheet to surface*, off by default.
- **Pen input**: pressure curve, pressure simulated from mouse speed,
  stroke smoothing.

![Croquis preferences](images/04_preferences_croquis.png)
