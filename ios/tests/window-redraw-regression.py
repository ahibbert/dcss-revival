#!/usr/bin/env python3
"""Run the actual Objective-C++ window reconciliation against fake UIKit and SDL."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
src = (root / "ios/ios_controls.mm").read_text()
interface = src[src.index("@interface RevivalWindowBridge"):src.index("@implementation RevivalWindowBridge")]
start = src.index("- (void)reconcile\n{", src.index("@implementation RevivalWindowBridge"))
methods = src[start:src.index("- (void)dealloc", start)]
program = r'''
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cstdio>

typedef unsigned int Uint32;
enum { UIWindowLevelNormal, UIApplicationStateActive, UISceneActivationStateForegroundActive,
       SDL_WINDOWEVENT, SDL_WINDOWEVENT_EXPOSED };
#define REVIVAL_DIAGNOSTIC(...) ((void)0)
@interface UIApplication : NSObject
@property (nonatomic) int applicationState;
+ (instancetype)sharedApplication;
@end
@implementation UIApplication
+ (instancetype)sharedApplication {
    static UIApplication *app = [UIApplication new];
    app.applicationState = UIApplicationStateActive;
    return app;
}
@end
@interface UIWindowScene : NSObject
@property (nonatomic) int activationState;
@end
@implementation UIWindowScene
@end
@class UIWindow;
@interface UIView : NSObject
@property (nonatomic, assign) UIWindow *window;
@property (nonatomic) BOOL hidden;
@property (nonatomic) CGFloat alpha;
@property (nonatomic) CGRect bounds;
- (void)removeFromSuperview;
@end
@implementation UIView
- (void)removeFromSuperview { self.window = nil; }
@end
@interface Controller : NSObject
@property (nonatomic, retain) UIView *viewIfLoaded;
@end
@implementation Controller
@end
@interface UIWindow : UIView
@property (nonatomic, retain) UIWindowScene *windowScene;
@property (nonatomic, retain) Controller *rootViewController;
@property (nonatomic) int windowLevel;
@end
@implementation UIWindow
@end

static int attempts, attaches, detaches, relayouts, nextResult;
static Uint32 expectedID = 41;
static int failures;
static void check(bool ok, const char *what) {
    if (!ok) { ++failures; fprintf(stderr, "FAIL %s\n", what); }
}
@interface RevivalControls : NSObject
- (instancetype)initWithWindow:(UIWindow *)w;
- (void)attachToWindow:(UIWindow *)w;
- (void)detachFromWindow;
- (void)relayoutForWindowBounds;
@end
@implementation RevivalControls
- (instancetype)initWithWindow:(UIWindow *)w { ++attaches; return [super init]; }
- (void)attachToWindow:(UIWindow *)w { ++attaches; }
- (void)detachFromWindow { ++detaches; }
- (void)relayoutForWindowBounds { ++relayouts; }
@end
static RevivalControls *gControls;
struct SDL_Event {
    int type;
    struct { Uint32 windowID, event, timestamp; } window;
};
static Uint32 SDL_GetTicks() { return 123; }
static const char *SDL_GetError() { return "injected rejection"; }
static int SDL_PushEvent(SDL_Event *event) {
    ++attempts;
    check(event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_EXPOSED
          && event->window.windowID == expectedID, "wrong event or SDL identity");
    return nextResult;
}
''' + interface + '\n@implementation RevivalWindowBridge\n' + methods + r'''
@end

int main() {
    @autoreleasepool {
        UIWindow *host = [UIWindow new];
        host.windowScene = [UIWindowScene new];
        host.windowScene.activationState = UISceneActivationStateForegroundActive;
        host.rootViewController = [Controller new];
        UIView *surface = [UIView new];
        host.rootViewController.viewIfLoaded = surface;
        host.bounds = surface.bounds = CGRectMake(0, 0, 1024, 768);
        host.alpha = surface.alpha = 1;
        RevivalWindowBridge *b = [RevivalWindowBridge new];
        b.window = b.gameWindow = host;
        b.sdlWindowID = expectedID;
        [b reconcile];
        check(!attempts && !attaches, "unbound surface must stay idle");
        surface.window = host;
        nextResult = 0;
        [b reconcile];
        check(attempts == 1 && attaches == 1 && b.ready, "initial filtered expose");
        nextResult = 1;
        [b reconcile];
        check(attempts == 2 && attaches == 1 && !relayouts, "retry without reattaching");
        int before = attempts;
        [b reconcile];
        check(attempts == before, "no redundant expose after success");
        before = attempts;
        host.bounds = CGRectMake(0, 0, 768, 1024);
        nextResult = -1;
        [b reconcile];
        [b reconcile];
        nextResult = 1;
        [b reconcile];
        [b reconcile];
        check(attempts == before + 3 && relayouts == 1, "rotation retries until accepted");
        before = attempts;
        surface.hidden = YES;
        [b reconcile];
        check(attempts == before && detaches == 1, "hidden surface");
        surface.hidden = NO;
        nextResult = 0;
        [b reconcile];
        b.suspended = YES;
        [b reconcile];
        [b reconcile];
        check(attempts == before + 1 && detaches == 2, "no retries while suspended");
        nextResult = 1;
        b.suspended = NO;
        [b reconcile];
        [b reconcile];
        check(attempts == before + 2 && attaches == 3, "resume exactly once");
        before = attempts;
        nextResult = -1;
        host.bounds = surface.bounds;
        [b reconcile];
        [b retire];
        [b reconcile];
        check(attempts == before + 1 && !b.ready, "no stale exposure after retirement");
        nextResult = 1;
        b.window = b.gameWindow = host;
        b.sdlWindowID = expectedID = 77;
        [b reconcile];
        [b reconcile];
        check(attempts == before + 2 && b.ready, "new SDL owner repaints once");
    }
    if (!failures) puts("PASS window readiness, filtered/failed redraws, rotation, suspend and rebind");
    return failures != 0;
}
'''
with tempfile.TemporaryDirectory(prefix="window-redraw-") as tmp:
    source = Path(tmp) / "window.mm"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-framework", "Foundation",
                    "-framework", "CoreGraphics", str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
