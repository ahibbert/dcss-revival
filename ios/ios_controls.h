// Stone Soup Revival — touch controls + per-device init (v1 remainder).
//
// Declared here, implemented in ios_controls.mm, called from ios_main.mm.
// No game logic lives in either file; this is platform plumbing only.
#pragma once

#import <Foundation/Foundation.h>

// Read launch geometry without writing into the player's data directory.
void RevivalDeviceWindowSize(int &width, int &height);

// Hand the device shape to the game's sidebar panel bridge (tilesdl.cc)
// before the game starts: phone-sized screens get the compact stat
// strip, and the bag pull-up applies on both phone and iPad. Both
// panels start folded. Called on every launch, after
// RevivalDeviceWindowSize.
void RevivalConfigurePanels();

// Configure logging before SDL creates its window. No polling or window search.
void RevivalInstallControlsAsync(NSString *crawlDir);

struct SDL_Window;
// Called on SDL's owner thread after successful context setup / before teardown.
void RevivalBindSDLWindow(SDL_Window *window);
void RevivalUnbindSDLWindow(SDL_Window *window);
