# لفّة في مصر

A relaxed 3D driving game in Arabic across a compressed map of Egypt. Original code, map, car designs, textures and music; inspired by the idea of city driving games, with nothing copied from any of them.

**Play:** open `dist/laffa-fe-masr.html` in a browser. It is one file and needs no internet.

## What is in it
- 13 towns, the Nile with its two branches, the Suez Canal, Sinai, the Red Sea and the western desert
- 30 landmarks to find, each with a photo in the album
- Free driving, ride jobs with haggling, a traffic challenge, and a self-driving "calm driver" with cinema cameras
- 6 cars, 9 paints, upgrades, day and night, rain, photo mode, 3 synthesised radio stations
- Keyboard and touch controls, 3 quality levels, progress saved in the browser

## Build and test
```
npm install
npm run build   # writes dist/laffa-fe-masr.html
npm test        # map checks, then plays the built file offline in Chromium (needs Playwright)
```

## Layout
`src/world.js` map, roads, routes · `src/scene.js` land, sea, towns, plants · `src/landmarks.js` the sights · `src/cars.js` cars · `src/sky.js` light and weather · `src/traffic.js` other drivers · `src/audio.js` sound · `src/main.js` game rules and screens

## Design decisions
- The map is compressed (about 5 x 7 km) so every region is a few minutes apart; positions are approximate, not survey data.
- The height map is computed at build time and packed into the page, so phones do not have to compute it.
- Cars have no real makes. Third-party parts: three.js (MIT), Lalezar and Cairo fonts (SIL OFL).
