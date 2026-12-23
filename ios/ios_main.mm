// Stone Soup Revival — iOS entry shim.
//
// SDL2's iOS runtime (libSDL2main) provides main() and calls SDL_main.
// The game's own main() is compiled as crawl_main (main.cc is built
// with -Dmain=crawl_main), so this file owns SDL_main and does the
// platform setup the game expects:
//
//   The game wants a *writable* crawl_dir holding dat/, settings/ and
//   docs/ — saves, morgue files and the description databases all live
//   under it. The bundle ships a pristine copy in crawldata/; on first
//   launch (or when the data version marker changes) we copy it into
//   the app's Documents directory and pass -dir pointing at the copy.
//
// No game logic lives here; this is platform plumbing only.

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#include <SDL.h>

#import "ios_controls.h"

#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <sys/stat.h>
#include <thread>
#include <vector>

// The game's entry point (main.cc, renamed at compile time).
int crawl_main(int argc, char *argv[]);

static const char *kDataVersion = "0.35.0-spike3";

extern "C" int SDL_main(int argc, char *argv[])
{
    @autoreleasepool {
        NSFileManager *fm = [NSFileManager defaultManager];
        NSString *docs = [NSSearchPathForDirectoriesInDomains(
            NSDocumentDirectory, NSUserDomainMask, YES) firstObject];
        NSString *dest = [docs stringByAppendingPathComponent:@"StoneSoupRevival"];
        NSString *src = [[[NSBundle mainBundle] resourcePath]
            stringByAppendingPathComponent:@"crawldata"];
        NSString *marker = [dest stringByAppendingPathComponent:@".revival-data-version"];
        NSString *want = [NSString stringWithUTF8String:kDataVersion];

        BOOL needCopy = YES;
        if ([fm fileExistsAtPath:marker])
        {
            NSString *have = [NSString stringWithContentsOfFile:marker
                                                       encoding:NSUTF8StringEncoding
                                                          error:nil];
            if ([have isEqualToString:want]
                && [fm fileExistsAtPath:[dest stringByAppendingPathComponent:@"dat"]])
                needCopy = NO;
        }
        if (needCopy)
        {
            [fm removeItemAtPath:dest error:nil];
            [fm createDirectoryAtPath:dest
                withIntermediateDirectories:YES
                                 attributes:nil
                                      error:nil];
            for (NSString *item in [fm contentsOfDirectoryAtPath:src error:nil])
            {
                [fm copyItemAtPath:[src stringByAppendingPathComponent:item]
                            toPath:[dest stringByAppendingPathComponent:item]
                             error:nil];
            }
            // copyItemAtPath preserves the bundle's read-only directory
            // permissions (r-xr-xr-x), which would leave the game unable
            // to create saves/, morgue/ etc. inside its crawl_dir. Make
            // every copied directory owner-writable.
            NSDirectoryEnumerator *en = [fm enumeratorAtPath:dest];
            NSString *rel;
            [fm setAttributes:@{NSFilePosixPermissions: @0755}
                 ofItemAtPath:dest
                        error:nil];
            while ((rel = [en nextObject]) != nil)
            {
                NSString *full = [dest stringByAppendingPathComponent:rel];
                NSDictionary *attrs = [fm attributesOfItemAtPath:full error:nil];
                if ([attrs fileType] == NSFileTypeDirectory)
                {
                    [fm setAttributes:@{NSFilePosixPermissions: @0755}
                         ofItemAtPath:full
                                error:nil];
                }
            }
            [want writeToFile:marker
                   atomically:YES
                     encoding:NSUTF8StringEncoding
                        error:nil];
        }

        // Simulation flags (revival-phonesim) must be read before the
        // init file is written and the panels are configured.
        RevivalDetectSimFlags(dest);

        // REVIVAL (iOS portrait): regenerate the init file for THIS
        // device's launch orientation and phone zoom default.
        RevivalWriteDeviceInit(dest);

        // Sidebar panels: tell the game this device's shape (compact
        // stat strip on phones, bag pull-up on both) before it lays
        // anything out. Both panels start folded.
        RevivalConfigurePanels();

        // One-shot self-verification hook (see ios_controls.h). Never
        // armed in normal use; the flag file is not in the bundle.
        int autoverify = RevivalConsumeAutoverify(dest);

        // The GL wrapper drives the OpenGL ES 1.x fixed-function
        // pipeline. Upstream requests an ES 1.0 context only on
        // Android (windowmanager-sdl.cc, __ANDROID__ block); elsewhere
        // SDL would hand us its default ES 2 context, in which every
        // fixed-function call is GL_INVALID_OPERATION and the game
        // renders black. Request the ES 1 context here, before the
        // game creates its window. SDL_GL_SetAttribute is a no-op
        // until the video subsystem exists (it writes through the
        // video device pointer), so initialise video first; the
        // game's own SDL_Init later is refcounted and harmless.
        // REVIVAL (iOS portrait): the game now follows device orientation
        // on phones; iPad remains landscape-only. Keep SDL's orientation
        // hint in step with the plist (the same short-side test used by
        // RevivalConfigurePanels).
        CGRect screenBounds = [UIScreen mainScreen].bounds;
        BOOL phoneUI = MIN(screenBounds.size.width, screenBounds.size.height)
                       <= 500.0;
        SDL_SetHint(SDL_HINT_ORIENTATIONS,
                    phoneUI && RevivalLandscapeSimForced()
                        ? "LandscapeRight"
                        : phoneUI && RevivalPortraitSimForced()
                        ? "Portrait"
                        : phoneUI ? "Portrait LandscapeLeft LandscapeRight"
                            : "LandscapeLeft LandscapeRight");
        SDL_InitSubSystem(SDL_INIT_VIDEO);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 1);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
        SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,
                            SDL_GL_CONTEXT_PROFILE_ES);
        // Touch drives the mouse path, exactly as the Android build
        // relies on; don't let synthetic mouse events double back
        // into touch events.
        SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "1");
        SDL_SetHint(SDL_HINT_MOUSE_TOUCH_EVENTS, "0");

        static std::string dirStorage;
        dirStorage = [dest UTF8String];

        // The tiles UI draws on demand: it renders a frame when an
        // event arrives. On desktop SDL the new window immediately
        // produces window events, which drives the first frame; on
        // iOS no initial event is delivered, so the startup screen
        // would wait forever on a black (already-swapped) buffer.
        // Post two harmless synthetic mouse-motion events shortly
        // after launch to wake the UI loop and force the first real
        // frames. A real user's first touch does the same job, but
        // the menu must be visible before they can aim it.
        std::thread([] {
            // Wake the UI loop so the startup screen draws.
            for (int delay : {3, 6})
            {
                std::this_thread::sleep_for(std::chrono::seconds(delay));
                SDL_Event e{};
                e.type = SDL_MOUSEMOTION;
                e.motion.x = 120;
                e.motion.y = 120;
                SDL_PushEvent(&e);
            }
        }).detach();

        std::vector<char *> args;
        args.push_back(argc > 0 ? argv[0] : (char *)"crawl");
        args.push_back((char *)"-dir");
        args.push_back(&dirStorage[0]);
        if (autoverify == 2)
        {
            args.push_back((char *)"-name");
            args.push_back((char *)"Spike");
            args.push_back((char *)"-species");
            args.push_back((char *)"Minotaur");
            args.push_back((char *)"-background");
            args.push_back((char *)"Fighter");
        }
        else if (autoverify == 3)
        {
            // No -name: the run stops at the name prompt, which is
            // what the v3 script tests.
            args.push_back((char *)"-species");
            args.push_back((char *)"Minotaur");
            args.push_back((char *)"-background");
            args.push_back((char *)"Fighter");
        }
        for (int i = 1; i < argc; i++)
            args.push_back(argv[i]);
        args.push_back(nullptr);
        // Touch control schemes (TAP / PAD / SWIPE) install
        // themselves once the game's window exists.
        RevivalInstallControlsAsync(dest);
        if (autoverify)
            RevivalRunAutoverify();

        return crawl_main(static_cast<int>(args.size()) - 1, args.data());
    }
}
