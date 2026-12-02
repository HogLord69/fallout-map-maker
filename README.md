# Fallout Map Maker

Turn any picture of a map into a Fallout-style world map: dark brown hills with pale tops, dusty pale plains,
ruined towns, bomb craters and a thin blue grid, in the manner of the world map of *Fallout: Sonora*.

![A relief picture of West Texas, and the map made from it](examples/before_after.png)

## Download

Get **FalloutMapMaker.exe** from the [Releases](../../releases) page and run it. That is all: it is one file, and
everything it needs is inside it, the art it paints with included. You do not need Python, a game, or anything else
installed. It runs on 64-bit Windows 10 and 11. (Windows may ask before running a program it has not seen before:
choose "More info", then "Run anyway".)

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

## What is built in

- **Fallout: Sonora's world map art.** The program sets pieces of Sonora's own world map into yours: its ruined
  towns, its crater, its surface grain and its sea, and it takes the land's colours to Sonora's. That is what makes
  the result look like Sonora's map. The art is the work of Sonora's authors (see Credits) and is included with
  their permission, on the condition that they are credited. **When you share a map made with it, credit
  Fallout: Sonora.** Turn "Sonora's art" off (tab 1) and everything is drawn by the program instead.
- **Fallout 2's 256 colours.** Pictures are saved in exactly the colours the game can show, and the game's world map
  tiles (`WRLDMP00.FRM` onward, 350x300 each) can be written straight away.

## Your own games (optional)

Nothing more is needed. If you point the program at your own **Fallout 2** folder (tab 3) it also draws the place
circles and names with the game's own art and lettering; without it they are drawn plainly. Your own
**Fallout: Sonora** folder can be used in place of the built-in copy. The folders are remembered in
`.fallout_map_maker.json` in your user folder.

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

**Fallout: Sonora** (2020-2021), a total conversion of Fallout 2, is by Alexander "BLACK DESIGNER" Poshelyuzhin
(design, scripting, 3D, maps, text) and Alexander "Red888guns" Berezin (3D, critters, talking heads), with Osman
"Wolfram" Adzhiusmanov, Grigory Sokolov, Denis "MASTER" Voloshin, Dmitry Kuznetsov, Foxx and Lexx. Its world map
art (`mapmaker_data/sonora_worldmap.png`) is theirs and is used here with their permission and with thanks.

Made for the Fallout 2 mod FOC. The example's relief picture is drawn from USGS 3DEP elevation data. Fallout is a
trademark of its owners; this is a free fan tool, not a commercial product, and is not affiliated with them.

## Licence

The program and its source are under the [MIT licence](LICENSE): use them, change them and pass them on freely.
That covers the code only. Fallout: Sonora's world map art stays its authors': it may be used with credit to them,
as it is here. Fallout 2's colour table is the game's.
