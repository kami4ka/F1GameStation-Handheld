# Pebble

A second case for the same board: softer, two-tone and shaped for longer sessions. Nothing on the PCB
changes, so you can move a finished console from the [original case](../README.md) into this one.

<p align="center">
  <img src="../../docs/images/pebble-hero.webp" width="49%" alt="Pebble, front">
  <img src="../../docs/images/pebble-back.webp" width="49%" alt="Pebble, back with the two ribbed grips">
</p>

> [!NOTE]
> The geometry is checked in software against the KiCad model of the board: every part clears it, through
> the full button and trigger travel. The trigger mechanism is the one from the original case. There are no
> photos of a printed Pebble here yet, so print the front shell first and try your board in it.

## What's different

| | Original | Pebble |
| --- | --- | --- |
| Size | 186 × 80 mm | 186 × 85 mm, with rear grips |
| Back | flat | two ribbed grip horns, 9 mm deep |
| Colours | one per shell, lettered caps | white front, black back, inlaid legends and screen surround |
| D-pad | four round caps | four PSP-style keys with arrows |
| Start / Select | round caps | pills |
| Speaker | three slots | dot grid |
| Board support | four screw bosses | four screw bosses and four side-wall ribs under the PCB edges |
| Shell joint | butt joint | alignment lip on the front shell |
| Reset / FEL | open the case | pinholes in the back |
| Made in | Autodesk Fusion | Python, [`source/pebble.py`](source/pebble.py) |

## Print it

Three plates for Bambu Studio or OrcaSlicer are in [`print`](print). In every file **filament 1 is white
PETG and filament 2 is black PETG**, already assigned per part.

| Plate | What | Supports |
| --- | --- | --- |
| `Pebble_front.3mf` | front shell, face down, with the black screen surround and legends in the first layers | none |
| `Pebble_back.3mf` | back shell, open side down, with a white GAME STATION in the top layers | **turn on tree supports, build plate only** |
| `Pebble_parts.3mf` | caps, D-pad keys, triggers and power button, all black | none |

Use a 0.4 mm nozzle and **0.2 mm layers for the parts plate**. The cap stems are a whole number of 0.2 mm
layers long and end 0.06 mm above their switches; another layer height can hold a button down.

Any other slicer: the same parts are in [`print/stl`](print/stl), in assembled position. `Front_inlay` and
`Back_inlay` are the second colour. Skip them and the legends print as shallow recesses.

## Put it together

You need the same parts as for the original case: four M2 × 3 mm heat-set inserts, four M2 screws, two
14.5 mm pieces of 1.75 mm filament and tape for the LCD. Follow the
[final assembly steps](../../docs/BUILD.md#5-final-assembly).

**Screws:** by the model, M2 × 12 reach only 1.4 mm into the inserts. M2 × 14 use their full length and
still don't bottom out, so get those if you are buying screws.

## Change it

`source/pebble.py` is the design. The sizes are in the `P` table at the top.

```sh
pip install numpy scipy scikit-image shapely "manifold3d<4" trimesh fonttools networkx rtree
python enclosure/pebble/source/pebble.py       # parts -> enclosure/pebble/build
python enclosure/pebble/source/make_3mf.py     # plates and STLs -> enclosure/pebble/print
```

The legends use Arial Black from macOS; set another font path in `pebble.py` and `make_3mf.py` elsewhere.
After a change, check the fit against the board:

```sh
kicad-cli pcb export glb -f -o pcba.glb hardware/kicad/F1GameStation.kicad_pcb
python enclosure/pebble/source/check.py pcba.glb
```

`check.py` reports overlaps at rest, through the trigger stroke and with every button pressed. The only
contact should be 0.45 mm³ per trigger, which is the leaf spring's preload. `prep_pcba.py`, `render.py` and
`encode_gif.sh` make the pictures and the animation in Blender.

## License

[CERN-OHL-S-2.0](../../hardware/LICENSE).
