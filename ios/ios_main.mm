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
#include "../crawl-ref/source/RevivalCloud.h"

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

extern "C" void RevivalCloudSyncSaves(const char *trigger)
{
    @autoreleasepool {
        NSFileManager *fm = [NSFileManager defaultManager];
        if (!fm.ubiquityIdentityToken) return;
        NSURL *container = [fm URLForUbiquityContainerIdentifier:@"iCloud.com.pebblerocket.dcssrevival"];
        if (!container) return; // App ID container assignment is pending: local-only.
        NSURL *cloudRoot = [[container URLByAppendingPathComponent:@"Documents"]
            URLByAppendingPathComponent:@"StoneSoupRevival"];
        NSString *docs = [NSSearchPathForDirectoriesInDomains(NSDocumentDirectory,
            NSUserDomainMask, YES) firstObject];
        std::string localRoot = [[docs stringByAppendingPathComponent:@"StoneSoupRevival"] fileSystemRepresentation];
        std::string cloudPath = [cloudRoot fileSystemRepresentation];
        // Discovery (Wesnoth pattern): enumerate the ubiquity metadata
        // index for the cloud player directory and request every item,
        // so saves uploaded by another device materialise here (as
        // files or .icloud placeholders) before the merge scans the
        // directories. Bounded: the launch/save/exit path never waits
        // on iCloud for more than about three seconds.
        {
            NSMetadataQuery *query = [[NSMetadataQuery alloc] init];
            [query setSearchScopes:@[NSMetadataQueryUbiquitousDocumentsScope]];
            [query setPredicate:[NSPredicate predicateWithValue:YES]];
            [query startQuery];
            NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:3.0];
            while ([query isGathering]
                   && [[NSDate date] compare:deadline] == NSOrderedAscending)
                [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                         beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
            [query disableUpdates];
            NSString *prefix = [[cloudRoot path] stringByAppendingString:@"/"];
            unsigned found = 0, requested = 0;
            for (NSMetadataItem *item in [query results]) {
                NSURL *url = [item valueForAttribute:NSMetadataItemURLKey];
                if (!url || ![[url path] hasPrefix:prefix]) continue;
                ++found;
                if ([fm startDownloadingUbiquitousItemAtURL:url error:nil])
                    ++requested;
            }
            [query stopQuery];
#ifdef REVIVAL_STAGE1_TRACE
            char qline[256];
            snprintf(qline, sizeof(qline),
                     "icloud discover trigger=%s found=%u requested=%u",
                     trigger ? trigger : "unknown", found, requested);
            RevivalStage1Trace(qline);
#endif
        }
        for (const char *name : {"saves", "morgue"}) {
            std::string local = localRoot + "/" + name, cloud = cloudPath + "/" + name;
            NSString *cloudDir = [NSString stringWithUTF8String:cloud.c_str()];
            if (![fm createDirectoryAtPath:cloudDir withIntermediateDirectories:YES
                attributes:nil error:nil]) continue;
            auto result = revival_cloud::merge_save_directories(local, cloud);
            char line[256]; snprintf(line, sizeof(line), "icloud sync trigger=%s dir=%s up=%u down=%u state=%d",
                trigger ? trigger : "unknown", name, result.uploaded, result.downloaded,
                static_cast<int>(result.state));
#ifdef REVIVAL_STAGE1_TRACE
            RevivalStage1Trace(line);
#endif
            for (const auto& pending : result.pending_downloads) {
                NSString *path = [NSString stringWithUTF8String:(cloud + "/" + pending).c_str()];
                [fm startDownloadingUbiquitousItemAtURL:[NSURL fileURLWithPath:path] error:nil];
            }
        }
    }
}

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

static unsigned revivalUIKitTouchLogs = 0;
static bool revivalUIKitProbeInstalled = false;

static NSString *RevivalViewName(UIView *view)
{
    return view ? NSStringFromClass([view class]) : @"(none)";
}

static void RevivalTraceViewTree(UIView *view, NSUInteger depth)
{
    if (!view)
        return;
    NSString *indent = [@"" stringByPaddingToLength:MIN(depth * 2, 40)
        withString:@" " startingAtIndex:0];
    CGRect frame = view.frame;
    char line[512];
    snprintf(line, sizeof(line),
        "UIKit view %s%s frame=%.1f,%.1f,%.1f,%.1f hidden=%d userInteractionEnabled=%d",
        [indent UTF8String], [RevivalViewName(view) UTF8String],
        frame.origin.x, frame.origin.y, frame.size.width, frame.size.height,
        view.hidden ? 1 : 0, view.userInteractionEnabled ? 1 : 0);
    RevivalStage1Trace(line);
    for (UIView *child in view.subviews)
        RevivalTraceViewTree(child, depth + 1);
}

@interface RevivalStage1TouchProbe : UIGestureRecognizer
@end

@implementation RevivalStage1TouchProbe
- (void)revivalLogTouches:(NSSet<UITouch *> *)touches phase:(const char *)phase
{
    for (UITouch *touch in touches)
    {
        if (revivalUIKitTouchLogs >= 100)
            return;
        ++revivalUIKitTouchLogs;
        UIWindow *window = (UIWindow *)self.view;
        CGPoint point = [touch locationInView:window];
        UIView *hit = [window hitTest:point withEvent:nil];
        char line[256];
        snprintf(line, sizeof(line), "UIKit touch phase=%s x=%.1f y=%.1f hit=%s",
            phase, point.x, point.y, [RevivalViewName(hit) UTF8String]);
        RevivalStage1Trace(line);
    }
}
- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{ [self revivalLogTouches:touches phase:"began"]; }
- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{ [self revivalLogTouches:touches phase:"moved"]; }
- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{ [self revivalLogTouches:touches phase:"ended"]; }
- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event
{ [self revivalLogTouches:touches phase:"cancelled"]; }
@end

static void RevivalUIKitDump(const char *when)
{
    if (![NSThread isMainThread])
    {
        NSString *label = [NSString stringWithUTF8String:when ?: "unknown"];
        dispatch_async(dispatch_get_main_queue(), ^{ RevivalUIKitDump(label.UTF8String); });
        return;
    }
    @autoreleasepool {
        char title[128];
        snprintf(title, sizeof(title), "UIKit hierarchy dump: %s", when ?: "unknown");
        RevivalStage1Trace(title);
        UIWindow *keyWindow = nil;
        UIWindowScene *keyScene = nil;
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes)
        {
            if (![scene isKindOfClass:[UIWindowScene class]])
                continue;
            UIWindowScene *windowScene = (UIWindowScene *)scene;
            for (UIWindow *window in windowScene.windows)
                if (window.isKeyWindow) { keyWindow = window; keyScene = windowScene; }
            for (UIWindow *window in windowScene.windows)
            {
                char line[256];
                snprintf(line, sizeof(line), "UIKit window key=%d level=%.1f root=%s",
                    window.isKeyWindow ? 1 : 0, window.windowLevel,
                    window.rootViewController
                        ? [NSStringFromClass([window.rootViewController class]) UTF8String]
                        : "(none)");
                RevivalStage1Trace(line);
                RevivalTraceViewTree(window, 0);
            }
        }
        if (!keyWindow)
        {
            RevivalStage1Trace("UIKit key window not found");
            return;
        }
        __block bool foundSDL = false;
        __block bool sdlFrontmost = false;
        __block bool hasSiblingAbove = false;
        __block void (^findSDL)(UIView *);
        findSDL = ^(UIView *view) {
            NSString *name = RevivalViewName(view);
            if ([name containsString:@"SDL_uikitview"])
            {
                foundSDL = true;
                UIView *parent = view.superview;
                NSUInteger index = [parent.subviews indexOfObjectIdenticalTo:view];
                sdlFrontmost = index == parent.subviews.count - 1;
                hasSiblingAbove = !sdlFrontmost;
                RevivalStage1Trace("UIKit SDL view located");
                RevivalStage1Trace([[NSString stringWithFormat:
                    @"UIKit SDL view frontmost among siblings=%d", sdlFrontmost ? 1 : 0] UTF8String]);
                RevivalStage1Trace([[NSString stringWithFormat:
                    @"UIKit views ordered above SDL among siblings=%lu",
                    (unsigned long)(parent.subviews.count - index - 1)] UTF8String]);
            }
            for (UIView *child in view.subviews) findSDL(child);
        };
        findSDL(keyWindow);
        RevivalStage1Trace(foundSDL ? "UIKit SDL view in key window hierarchy"
                                    : "UIKit SDL view NOT in key window hierarchy");
        if (!foundSDL) RevivalStage1Trace("UIKit SDL view frontmost=unknown; no SDL view found");
        (void)hasSiblingAbove;
        NSUInteger keyIndex = [keyScene.windows indexOfObjectIdenticalTo:keyWindow];
        for (NSUInteger i = 0; i < keyScene.windows.count; ++i)
        {
            UIWindow *window = keyScene.windows[i];
            if (window != keyWindow && (window.windowLevel > keyWindow.windowLevel
                || (window.windowLevel == keyWindow.windowLevel && i > keyIndex)))
            {
                char line[256];
                snprintf(line, sizeof(line), "UIKit window ordered above key window level=%.1f root=%s",
                    window.windowLevel,
                    window.rootViewController
                        ? [NSStringFromClass([window.rootViewController class]) UTF8String]
                        : "(none)");
                RevivalStage1Trace(line);
            }
        }
        if (!revivalUIKitProbeInstalled)
        {
            RevivalStage1TouchProbe *probe = [[RevivalStage1TouchProbe alloc] initWithTarget:nil action:nil];
            probe.cancelsTouchesInView = NO;
            probe.delaysTouchesBegan = NO;
            probe.delaysTouchesEnded = NO;
            [keyWindow addGestureRecognizer:probe];
            revivalUIKitProbeInstalled = true;
            RevivalStage1Trace("UIKit non-cancelling touch probe installed on key window");
        }
    }
}

extern "C" void RevivalStage1UIKitDump(const char *when)
{
    RevivalUIKitDump(when);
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
    RevivalStage1Trace("build=23 revision="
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
        RevivalCloudSyncSaves("launch");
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
        RevivalCloudSyncSaves("exit");
#ifdef REVIVAL_STAGE1_TRACE
        RevivalStage1Trace("startup early-exit crawl_main returned");
#endif
        return result;
    }
}
