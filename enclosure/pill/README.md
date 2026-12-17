# Pill

The newest case for the same board: a PSP-style outline with elliptical ends, a flat back and a silver band
round the edge. Nothing on the PCB changes, so a finished console moves across from the
[original case](../README.md) or the [Pebble](../pebble/README.md).

<p align="center">
  <img src="../../docs/images/pill-hero.webp" width="49%" alt="Pill, front">
  <img src="../../docs/images/pill-exploded.webp" width="40%" alt="Pill, exploded around the board">
</p>

> [!NOTE]
> The geometry is checked in software against the KiCad model of the board: every part clears it, through
> the full button and trigger travel. It reuses the Pebble's internals and the trigger mechanism of the
> original case, which is printed and in use. There are no photos of a printed Pill yet, so print the front
> shell first and try your board in it.

## What's different

| | Original | Pebble | Pill |
| --- | --- | --- | --- |
| Size | 186 × 80 mm | 186 × 85 mm | 202 × 80 × 18.8 mm |
| Outline | rounded rectangle | rounded, rear grips | elliptical ends, flat back |
| Colours | one per shell | white front, black back | black body, silver band |
| L / R triggers | wrap-around | wrap-around | slices of the band at the top corners |
| Legends | on the caps | A/B/X/Y and SELECT/START on the face | A/B/X/Y and SEL/START/MENU on the face |
| D-pad | four round caps | four arrow keys | four arrow keys |
| Board support | screw bosses | bosses and edge ribs | bosses and edge ribs |
| Power button | short plunger | short plunger | long plunger in guide rails |
| Made in | Autodesk Fusion | Python | Python, [`source/pill.py`](source/pill.py) |

## Print it

Three plates for Bambu Studio or OrcaSlicer are in [`print`](print). In every file **filament 1 is black
PETG and filament 2 is silver PETG**, already assigned per part.

| Plate | What | Supports |
| --- | --- | --- |
| `Pill_front.3mf` | front shell, face down; the legends are its first layers and the band its last, in silver | none |
| `Pill_back.3mf` | back shell, open side down; the band is its first layers and GAME STATION its top layers, in silver | **turn on tree supports, build plate only** |
| `Pill_parts.3mf` | caps and D-pad keys (black), triggers (silver), power plunger | none |

Use a 0.4 mm nozzle and **0.2 mm layers for the parts plate**. The cap stems are a whole number of 0.2 mm
layers long and end just above their switches; another layer height can hold a button down. The screen
surround is a separate part on filament 1: give it a third colour if you want a contrasting frame.

Any other slicer: the same parts are in [`print/stl`](print/stl), in assembled position. `Front_band`,
`Back_band`, `Front_inlay` and `Back_inlay` are the silver parts.

## Put it together

You need the same parts as for the other cases: four M2 × 3 mm heat-set inserts, four **M2 × 14** screws,
two 14.5 mm pieces of 1.75 mm filament for the trigger pivots and tape for the LCD. Follow the
[final assembly steps](../../docs/BUILD.md#5-final-assembly). Slide the long power plunger between its rails
in the front shell before the board goes in.

## Change it

`source/pill.py` is the design, with the sizes in the `P` table at the top. It shares its approach with the
Pebble's `pebble.py`.

```sh
pip install numpy scipy scikit-image shapely "manifold3d<4" trimesh fonttools networkx rtree
python enclosure/pill/source/pill.py          # parts -> enclosure/pill/build
python enclosure/pill/source/make_3mf.py      # plates and STLs -> enclosure/pill/print
kicad-cli pcb export glb -f -o pcba.glb hardware/kicad/F1GameStation.kicad_pcb
python enclosure/pill/source/check.py pcba.glb
```

The legends use DejaVu Sans Bold from `firmware/launcher/assets/fonts`; set `F1GS_FONT` to use another.
`check.py` reports overlaps at rest, through the trigger stroke and with every button pressed. The only
contact should be about 0.45 mm³ per trigger, which is the leaf spring's preload. `render.py` and
`encode_gif.sh` make the pictures and the animation in Blender, with the board from
[`../pebble/source/prep_pcba.py`](../pebble/source/prep_pcba.py).

## License

[CERN-OHL-S-2.0](../../hardware/LICENSE).
