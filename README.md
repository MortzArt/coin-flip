<!-- Made by BUSY Bar Emulator from catalog.json. Edit it freely: once you change it, it is yours and is not made again. -->

# Coin Flip

Flip a coin, roll one or two dice, or draw a random number on BUSY Bar. Hold Start to get ready, let go to throw: the coin spins across the display, the dice bounce off the wall, the lottery ball whirls, and the result lands in big letters.

<img src="screenshots/front-3@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/front-1@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/front-4@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/front-2@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/back-1@8x.png" width="480" alt="Coin Flip, the back display">
<img src="screenshots/back-2@8x.png" width="480" alt="Coin Flip, the back display">
<img src="screenshots/back-5@8x.png" width="480" alt="Coin Flip, the back display">
<img src="screenshots/back-4@8x.png" width="480" alt="Coin Flip, the back display">

## How to use

- **Start**: Hold to get ready, let go to throw
- **Wheel turn**: Changes the mode: Coin, Dice, 2 Dice, Number (or the range end while you set it)
- **Wheel press**: Number mode: set the range end (1 to N, up to 9999), press again when done
- **Back**: Leaves the range setting, or quits

2 Dice lands a die in each corner with its number beside it, and the total big in the middle, in gold for doubles. Turn the wheel fast for big steps while setting the range. The back display shows the result large, a picture of it and your latest throws. The app always opens on Coin and remembers the range. The pictures and animations are drawn by tools/make_art.py and packed with the BUSY Bar firmware's seq2anim encoder.

## Settings

Change them in the BUSY Bar's local web interface.

- **Number mode: up to**: Number mode draws from 1 to this. The wheel changes it too. Default: 100.
- **Sound effects**: The flip, the rattle of the dice and the landing. Default: on.

## Build and install

```sh
npm ci
npm run build         # dist/dev.mortzart.coinflip.tgz
npm run app:install   # on a BUSY Bar connected over USB
```

Or open the folder in BUSY Bar Emulator and press Refresh.

## License

MIT: see [LICENSE](LICENSE).

Made for [BUSY Bar](https://busy.app).
