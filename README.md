# Stone Soup Revival — an unofficial iOS port of Dungeon Crawl Stone Soup

This repository is a fork of [Dungeon Crawl Stone Soup](https://github.com/crawl/crawl)
(DCSS), the open-source roguelike, carrying an iOS port of its SDL2 tiles
client plus — in later stages — a modernised presentation layer: clearer
visual feedback and touch-first controls, over the completely unmodified
game underneath.

**This is an unofficial, unendorsed fan project.** It is not affiliated
with, and does not speak for, the DCSS development team. All credit for
the game — its code, design, tiles and decades of refinement — belongs to
the DCSS developers, artists and community contributors who created it.
Upstream's own README is preserved in this repository as
`README-UPSTREAM.md`.

The project owner will contact the DCSS team before any public release.
Until then, nothing here should be read as speaking for them, and no
release of this port has been made or announced anywhere.

## Non-monetisation pledge

**This port is free, and it will not be monetised in any way — no price,
no ads, no in-app purchases, no paid content, no analytics, no accounts,
ever.**

If you would like to give money, give it to the people who actually made
the game: the DCSS project and how to support it can be found at
[crawl.develz.org](https://crawl.develz.org). They earn it; this port just
carries their work to a new screen.

## Licence

- Game code: GNU General Public License v2 or later, as upstream
  (see `crawl-ref/source/LICENSE` and `crawl-ref/source/CREDITS.txt`,
  preserved intact).
- Tiles and artwork: mostly CC0 / public domain, as upstream; per-tile
  provenance lives in the upstream `crawl/tiles` records.
- This repository is the complete corresponding source for any binary
  distributed from it, including the iOS patch set under `ios/` and any
  platform commits on top of the pinned upstream tag.

## Provenance

- Upstream: https://github.com/crawl/crawl
- Pinned upstream release: **tag `0.35.0`**, commit
  `c5371359e89cfeca8e81a352f17019da98ac79e1`
- Working branch: `revival/0.35.0-ios`
- Bundle ID: `com.pebblerocket.dcssrevival`

## Status and scope

- **v1 (in progress):** the native port — iOS build of the SDL2 tiles
  client, touch-first controls, local saves. Stock tiles.
- **v2 (planned):** a renderer-side feedback layer — animation and status
  telegraphing inferred from the game's existing per-cell presentation
  contract, adding visual channels alongside the text, never removing it.
- **v3 (planned):** progressive replacement of the 32×32 tile art at
  higher resolution, highest-visibility sprites first. New art is
  contributed under CC0, like the bulk of the existing set.

No gameplay or balance changes are contemplated at any stage. The
proposition is presentation only: the same game, easier to read, on the
device in your pocket.
