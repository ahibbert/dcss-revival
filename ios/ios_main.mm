// Stone Soup Revival — iOS entry shim.
//
// SDL2's iOS runtime (libSDL2main) provides main() and calls SDL_main.
// The game's own main() is compiled as crawl_main (main.cc is built
// with -Dmain=crawl_main), so this file owns SDL_main and does the
// platform setup the game expects:
//
//   Read packaged resources directly from the signed app bundle.
//   Keep the existing -dir for player-owned data on every upgrade.
//
// No game logic lives here; this is platform plumbing only.

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#include <SDL.h>

#import "ios_controls.h"
#include "RevivalResources.h"
#include "ios_stage1_trace.h"

#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <mutex>
#include <string>
#include <sys/stat.h>
#include <thread>
#include <vector>
#include <unistd.h>
#include <unistd.h>

// The game's entry point (main.cc, renamed at compile time).
int crawl_main(int argc, char *argv[]);

static std::string resourceRoot;

#ifdef REVIVAL_STAGE1_TRACE
static std::mutex revivalTraceMutex;
extern "C" void RevivalStage1Trace(const char *marker)
{
    std::lock_guard<std::mutex> lock(revivalTraceMutex);
    @autoreleasepool {
        NSString *docs = [NSSearchPathForDirectoriesInDomains(
            NSDocumentDirectory, NSUserDomainMask, YES) firstObject];
        NSString *path = [docs stringByAppendingPathComponent:
            @"dcss-stage1-trace.log"];
        FILE *file = fopen([path fileSystemRepresentation], "a");
        if (!file)
            return;
        struct timespec now{};
        clock_gettime(CLOCK_REALTIME, &now);
        fprintf(file, "%lld.%03ld %s\n", (long long)now.tv_sec,
                now.tv_nsec / 1000000, marker ? marker : "(null)");
        fflush(file);
        fsync(fileno(file));
        fclose(file);
    }
}
#endif

// Used by files.cc only on this port. The path stays alive through crawl_main.
const char *RevivalResourceRoot()
{
    return resourceRoot.c_str();
}

extern "C" int SDL_main(int argc, char *argv[])
{
#ifdef REVIVAL_STAGE1_TRACE
    RevivalStage1Trace("build=10 revision="
        REVIVAL_STAGE1_STRINGIFY(REVIVAL_STAGE1_TRACE_REV)
        " process-main SDL_main entry");
#endif
    @autoreleasepool {
        NSString *docs = [NSSearchPathForDirectoriesInDomains(
            NSDocumentDirectory, NSUserDomainMask, YES) firstObject];
        NSString *src = [[[NSBundle mainBundle] resourcePath]
            stringByAppendingPathComponent:@"crawldata"];
        NSString *dest = [docs stringByAppendingPathComponent:@"StoneSoupRevival"];
        char error[256] = {};
        const char *bundle = [src fileSystemRepresentation];
        const char *player = [dest fileSystemRepresentation];
        if (!player || RevivalPreparePlayerDirectory(bundle,
                [docs fileSystemRepresentation], error, sizeof(error)) != 0)
        {
#ifdef REVIVAL_STAGE1_TRACE
            RevivalStage1Trace("startup early-exit player-directory preparation failed");
#endif
            fprintf(stderr, "Cannot prepare game storage: %s\n", error);
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Unable to start",
                "Game data or storage is unavailable. Your existing saves were "
                "left in place. Check free space and reopen the app.", nullptr);
            return 1;
        }
        resourceRoot = bundle;
#ifdef REVIVAL_STAGE1_TRACE
        RevivalStage1Trace("startup storage preparation complete");
#endif
        int width = 0, height = 0;
        RevivalConfigurePanels();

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
        BOOL phoneUI = UIDevice.currentDevice.userInterfaceIdiom == UIUserInterfaceIdiomPhone;
        SDL_SetHint(SDL_HINT_ORIENTATIONS,
                    phoneUI ? "Portrait LandscapeLeft LandscapeRight"
                            : "LandscapeLeft LandscapeRight");
        if (SDL_InitSubSystem(SDL_INIT_VIDEO) != 0)
        {
#ifdef REVIVAL_STAGE1_TRACE
            RevivalStage1Trace("startup early-exit SDL video init failed");
#endif
            fprintf(stderr, "SDL video startup failed: %s\n", SDL_GetError());
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Unable to start",
                "The game display could not start. Reopen the app.", nullptr);
            return 1;
        }
        RevivalDeviceWindowSize(width, height);
        if (SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 1) != 0
            || SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0) != 0
            || SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,
                                   SDL_GL_CONTEXT_PROFILE_ES) != 0)
        {
#ifdef REVIVAL_STAGE1_TRACE
            RevivalStage1Trace("startup early-exit GL context attributes failed");
#endif
            fprintf(stderr, "SDL GL setup failed: %s\n", SDL_GetError());
            SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Unable to start",
                "The game display could not be configured. Reopen the app.", nullptr);
            return 1;
        }
        // Touch drives the mouse path, exactly as the Android build
        // relies on; don't let synthetic mouse events double back
        // into touch events.
        SDL_SetHint(SDL_HINT_TOUCH_MOUSE_EVENTS, "1");
        SDL_SetHint(SDL_HINT_MOUSE_TOUCH_EVENTS, "0");

        // All path overrides come from the app. Never pass arbitrary launch
        // arguments through to the game's save, script or wizard options.
        std::string dirStorage(player);
        std::string initStorage = resourceRoot + "/init.txt";
        std::string widthOpt = "tile_window_width = " + std::to_string(width);
        std::string heightOpt = "tile_window_height = " + std::to_string(height);

        // Legacy timing workaround retained pending native first-presentation
        // diagnosis (round3/startup-plan.md). It is not evidence of readiness.
        // The exact SDL host now also emits non-input expose on readiness/resume.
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
        // Use the packaged defaults and supply dimensions in memory. Neither
        // a stale forced-prompt test config nor a legacy generated init file
        // will be overwritten or activated on upgrade.
        args.push_back((char *)"-rc");
        args.push_back(&initStorage[0]);
        args.push_back((char *)"-extra-opt-last");
        args.push_back(&widthOpt[0]);
        args.push_back((char *)"-extra-opt-last");
        args.push_back(&heightOpt[0]);
        args.push_back(nullptr);
        // Touch control schemes (TAP / PAD / SWIPE) install
        // themselves once the game's window exists.
        RevivalInstallControlsAsync(dest);

        int result = crawl_main(static_cast<int>(args.size()) - 1, args.data());
#ifdef REVIVAL_STAGE1_TRACE
        RevivalStage1Trace("startup early-exit crawl_main returned");
#endif
        return result;
    }
}
