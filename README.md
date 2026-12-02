# Fallout Map Maker

Turn any picture of a map into a Fallout-style world map: dark brown hills with pale tops, dusty pale plains,
ruined towns, bomb craters and a thin blue grid, in the manner of the world map of *Fallout: Sonora*.

![A relief picture of West Texas, and the map made from it](examples/before_after.png)

## Download

Get **FalloutMapMaker.exe** from the [Releases](../../releases) page and run it. That is all: it is one file, and
everything it needs is inside it. You do not need Python, a game, or anything else installed. It runs on 64-bit
Windows 10 and 11. (Windows may ask before running a program it has not seen before: choose "More info", then
"Run anyway".)

## How to use it

1. **Open a picture of a map.** Satellite and shaded-relief pictures work best. The program suggests how many game
   tiles the map should be.
2. **Set the ground** (tab 1). Blue becomes water. A slider sets how much of the land is hills, and you choose
   whether hills are where the picture is rougher, darker or lighter.
3. **Set places** (tab 2). Pick town, crater, burn, meteor pit or a place circle with a name, then click the map.
4. **Paint the map.** A large map takes about 20 seconds.
5. **Save** (tab 3): the picture, the picture with its circles, or a project file to come back to.

A picture has no heights in it, so the program reads the ground from the picture itself. On a plain road or
political map it cannot tell where the mountains are; you can still set how much of the land is hills.

## Your own games (optional)

The program paints everything itself and saves a full-colour picture. Point it at games you own (tab 3) for more:

| Folder | What it adds |
|---|---|
| **Fallout 2** | The game's own 256 colours, so the picture is exactly what the game can show; the game's world map tiles (`WRLDMP00.FRM` onward, 350x300 each); the game's place circles and lettering. |
| **Fallout: Sonora** | Sonora's own art set into the map (its ruined towns, its crater, its surface grain, its sea) and the land's colours taken to Sonora's, so the map looks like Sonora's. |

No game files are in this repository or in the program. They are read from your own copies and the folders are
remembered in `.fallout_map_maker.json` in your user folder.

**Sonora's art belongs to its authors.** A map made with it carries their work: credit them, and ask before you
publish such a map. Turn "Sonora's art" off for a map you will share, and everything is drawn instead.

## Using the tiles in a game

The tiles are written in order, row by row. The game also needs `data\worldmap.txt` to say how many tiles the map
is across (`num_horizontal_tiles`) and to have a `[Tile N]` section for each tile, and each tile needs a line in
`art\intrface\intrface.lst`.

## From source

    pip install numpy scipy pillow
    python fallout_map_maker.py

Without a window:

    python fallout_map_maker.py --picture map.png --out fallout.png
    python fallout_map_maker.py --project my_map.json --out fallout.png --circles --tiles tiles_folder

`mapstyle.py` is the painter on its own (`paint_map`), for use from other programs.

## Credits

Made for the Fallout 2 mod FOC. The look follows the world map of *Fallout: Sonora* (2020-2021, by Alexander
"BLACK DESIGNER" Poshelyuzhin, Alexander "Red888guns" Berezin and their team). The example is painted from USGS
3DEP elevation data. Fallout is a trademark of its owners; this is a fan tool and is not affiliated with them.

## Licence

The program and its source are under the [MIT licence](LICENSE): use them, change them and pass them on freely.
That covers this code only. Art the program reads from your own games stays its authors'.
