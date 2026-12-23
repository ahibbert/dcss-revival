// Stone Soup Revival — touch controls + per-device init (v1 remainder).
//
// Declared here, implemented in ios_controls.mm, called from ios_main.mm.
// No game logic lives in either file; this is platform plumbing only.
#pragma once

#import <Foundation/Foundation.h>

// Regenerate the crawl init file inside the writable crawl dir with the
// point size for the launch orientation of the device actually running
// the game (the game sizes its SDL window from tile_window_width/height
// before creating it,
// and SDL on iOS keeps the requested size), plus the phone zoom default
// (tile_viewport_scale). Called on every launch; saves are not touched.
void RevivalWriteDeviceInit(NSString *crawlDir);

// Hand the device shape to the game's sidebar panel bridge (tilesdl.cc)
// before the game starts: phone-sized screens get the compact stat
// strip, and the bag pull-up applies on both phone and iPad. Both
// panels start folded. Called on every launch, after
// RevivalWriteDeviceInit.
void RevivalConfigurePanels();

// Install the touch-control overlay (settings gear, bag button, swipe
// layer, d-pad, zoom and keyboard buttons) once the game's SDL window
// exists. The overlay is installed from a helper thread; crawlDir is
// used for the controls log file (revival-controls.log in the crawl
// dir).
void RevivalInstallControlsAsync(NSString *crawlDir);

// One-shot self-verification hook. If <crawlDir>/revival-autoverify
// exists, it is deleted and its contents select a scripted run:
//   "armed-v2"      full character presets (-name Spike -species
//                   Minotaur -background Fighter); the script drives
//                   title -> dungeon -> moves.
//   "armed-v3 X Y"  species/background presets only, so the run stops
//                   at the name prompt; the script then taps the
//                   name-prompt button at window point (X, Y) — the
//                   exact RevivalPushTap path a player's SWIPE-mode
//                   tap takes — proving the prompt's options are
//                   tappable with no keyboard. Without coordinates it
//                   just parks at the prompt for a screenshot.
//   "armed-v8 W H X Y"  resizes portrait (W x H), drives the tap-load
//                   double tap, then round-trips through landscape.
//   "armed-v9 X Y"  taps the Spike row twice to load, proves east/east/
//                   north movement, opens and folds the bag and stats
//                   panels, then resizes through 956x440 and 440x956.
//   "armed-v10 W H X Y" resizes to W x H before the tap-load, then
//                   proves east/east/north movement and the bag/stats
//                   panels before round-tripping through H x W and back.
//   "armed-v11 X Y" portrait startup/settings/bag/action and orientation
//                   round-trip verification; X/Y are the Spike row centre.
//   "armed-v14 X Y" item tap/liveness drive; X/Y are the Yhuulixu row
//                   centre. Presence of revival-moreforce selects its
//                   separate modal-wait drive.
// Returns the mode (0 = not armed). The caller adds the matching
// arguments and calls RevivalRunAutoverify(). Inert in normal use;
// the flag file is never shipped.
int RevivalConsumeAutoverify(NSString *crawlDir);
void RevivalRunAutoverify(void);

// Simulation flags for reproducing phone-only behaviour on any
// device. If <crawlDir>/revival-phonesim exists when this is called
// (early, before RevivalWriteDeviceInit), the launch pretends to be
// a phone: the init file is written at 956x440 and the compact stat
// strip is enabled, whatever the hardware. Used to exercise the
// phone layout/stat code paths — which otherwise only ever run on
// the phone — on the iPad sitting at home. One-shot; never shipped.
// If <crawlDir>/revival-portraitsim exists, a phone launch instead uses
// 440x956 and a portrait-only SDL orientation hint for that launch;
// iPad launches consume and ignore it. One-shot; never shipped.
void RevivalDetectSimFlags(NSString *crawlDir);
// True only for a phone launch armed with revival-portraitsim. iPad
// launches ignore the flag and remain landscape-only.
bool RevivalPortraitSimForced();
bool RevivalLandscapeSimForced();
