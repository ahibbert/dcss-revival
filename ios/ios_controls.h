// Stone Soup Revival — touch controls + per-device init (v1 remainder).
//
// Declared here, implemented in ios_controls.mm, called from ios_main.mm.
// No game logic lives in either file; this is platform plumbing only.
#pragma once

#import <Foundation/Foundation.h>

// Regenerate the crawl init file inside the writable crawl dir with the
// landscape point size of the device actually running the game (the game
// sizes its SDL window from tile_window_width/height before creating it,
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
// exists, it is deleted; if its contents contain "armed-v2" this returns
// YES and the caller should add the fixed character-creation arguments
// (-name Spike -species Minotaur -background Fighter) and then call
// RevivalRunAutoverify() to drive a scripted title -> dungeon -> move
// sequence with the same synthetic SDL events the control schemes use.
// Exists so zoom + key injection can be verified on a device with no
// hands on it; inert in normal use (the flag file is never shipped).
BOOL RevivalConsumeAutoverify(NSString *crawlDir);
void RevivalRunAutoverify(void);
