<!-- Made by BUSY Bar Emulator from catalog.json. Edit it freely: once you change it, it is yours and is not made again. -->

# Coin Flip

Flip a coin, roll a die or draw a random number on BUSY Bar. Hold Start to get ready, let go to throw: the coin spins across the display, the die bounces off the wall, the lottery ball whirls, and the result lands in big letters.

<img src="screenshots/front-3@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/front-1@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/front-2@8x.png" width="576" alt="Coin Flip, the front display">
<img src="screenshots/back-3@8x.png" width="480" alt="Coin Flip, the back display">
<img src="screenshots/back-1@8x.png" width="480" alt="Coin Flip, the back display">
<img src="screenshots/back-2@8x.png" width="480" alt="Coin Flip, the back display">

## How to use

- **Start**: Hold to get ready, let go to throw
- **Wheel turn**: Number mode: sets the end of the range (1 to N, up to 9999; turn fast for big steps)
- **Wheel press**: Next mode: Coin, Dice, Number
- **Back**: Quits

The back display shows the result large, a picture of it and your last eight throws. The app remembers the mode and the range. The pictures and animations are drawn by tools/make_art.py and packed with the BUSY Bar firmware's seq2anim encoder.

## Settings

Change them in the BUSY Bar's local web interface.

- **Number mode: up to**: Number mode draws from 1 to this. The wheel changes it too. Default: 100.
- **Click on landing**: Default: on.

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
