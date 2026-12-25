#!/usr/bin/env python3
"""Exercise production UIKit aiming handlers with a simulated window and SDL queue."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
ios = (root / "ios/ios_controls.mm").read_text()


def part(start, stop, after="@implementation RevivalControls"):
    pos = ios.index(start, ios.index(after))
    return ios[pos:ios.index(stop, pos)]


program = r'''
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cstdio>
#include <vector>
#include "RevivalAim.h"
#include "RevivalControlsLayout.h"
#include "RevivalBagLayout.h"
using revival_aim::action;
void RevivalRefreshMoreControl() {}
enum { UIApplicationStateActive=1, UISceneActivationStateForegroundActive=2,
       UIControlStateNormal=0, SDL_USEREVENT=3, SDLK_UNKNOWN=-1 };
struct UIEdgeInsets {double top,left,bottom,right;};
@interface UIApplication : NSObject
@property(nonatomic) int applicationState;
+ (instancetype)sharedApplication;
@end
@implementation UIApplication
+ (instancetype)sharedApplication {
    static auto app=[UIApplication new];return app;
}
@end
@interface Scene : NSObject
@property(nonatomic) int activationState;
@end
@implementation Scene
@end
@class Window;
@interface UIView : NSObject
@property(nonatomic) CGRect frame,aimDownFrame;
@property(nonatomic) BOOL hidden,enabled;
@property(nonatomic) uintptr_t downToken,shownToken;
@property(nonatomic) NSInteger tag;
@property(nonatomic,copy) NSString *title,*accessibilityLabel,*accessibilityIdentifier;
- (void)setTitle:(NSString*)title forState:(int)state;
@property(nonatomic,assign) Window *window;
@end
@implementation UIView
- (void)setTitle:(NSString*)title forState:(int)state {self.title=title;}
@end
@interface Window : UIView
@property(nonatomic) CGRect bounds;
@property(nonatomic) double alpha;
@property(nonatomic) UIEdgeInsets safeAreaInsets;
@property(nonatomic,retain) Scene *windowScene;
- (void)bringSubviewToFront:(UIView*)v;
@end
@implementation Window
- (void)bringSubviewToFront:(UIView*)v {}
@end
typedef UIView RevivalMoreButton;
static bool accept=true;
struct SDL_Event {int type;struct {int code;void *data1,*data2;} user;};
static std::vector<SDL_Event> events;
static int SDL_PushEvent(SDL_Event *e) {if(!accept)return 0;events.push_back(*e);return 1;}
static const char *SDL_GetError(){return "test rejection";}
static double bottom;
static bool revival_publish_control_geometry(double,double,double,double top,...) {bottom=top;return false;}
static void RevivalWakePanelGeometry(Window*){}
''' + part('static inline void RevivalMovementOverlayVisibility(', '// The SWIPE layer:', '') + r'''
@interface Controls : NSObject {
@public
    Window *_hostWindow;
    NSArray<UIView *> *_clusterViews,*_aimButtons;
    UIView *_settingsCard,*_moreButton,*_swipe,*_pad,*_stripButton,*_dismissButton;
    BOOL _bagOpen,_statsOpen,_kbOn;
    int _mode,_padOwnerKey;
    CGRect _keyboardScreenFrame;
}
- (void)publishControlGeometry;
@end
@implementation Controls
- (CGRect)visibleKeyboardRectForScreenFrame:(CGRect)r {return r;}
- (void)cancelMovementInput {}
- (void)invalidateMoreGesture {}
''' + part('- (void)aimDown:', '+ (UIButton *)clusterButton:') + part(
    '- (void)publishControlGeometry\n{', '- (CGRect)visibleKeyboardRectForScreenFrame:') + part(
    '- (void)applicationWillResignActive:', '- (void)detachFromWindow') + r'''
@end
static int cases,errors;
void check(bool ok,const char* msg){++cases;if(!ok){++errors;fprintf(stderr,"FAIL %s\n",msg);}}
int main(){ @autoreleasepool {
    check(int(action::previous)==2&&int(action::next)==3&&int(action::cancel)==4
          &&int(action::select)==5&&int(action::more)==6,"stable action ids plus More");
    Controls *c=[Controls new];Window *w=c->_hostWindow=[Window new];
    w.alpha=1;w.windowScene=[Scene new];w.windowScene.activationState=UISceneActivationStateForegroundActive;
    UIApplication.sharedApplication.applicationState=UIApplicationStateActive;
    c->_settingsCard=[UIView new];c->_settingsCard.hidden=YES;
    c->_moreButton=[UIView new];c->_moreButton.hidden=YES;
    c->_swipe=[UIView new];c->_pad=[UIView new];c->_padOwnerKey=SDLK_UNKNOWN;
    c->_stripButton=[UIView new];c->_dismissButton=[UIView new];
    c->_clusterViews=@[[UIView new],[UIView new],[UIView new],[UIView new],[UIView new]];
    c->_aimButtons=@[[UIView new],[UIView new],[UIView new],[UIView new],[UIView new]];
    for(int i=0;i<5;++i){ c->_aimButtons[i].tag=i;c->_aimButtons[i].window=w; }
    auto &ch=revival_aim::context();
    ch.publish_room(true);
    auto begin=[&](){ch.end();ch.begin();ch.set_presented(true);events.clear();[c publishControlGeometry];};
    const action choices[]={action::select,action::cancel,action::more,action::next,action::previous};
    for(auto screen:{CGSizeMake(320,568),CGSizeMake(568,320),CGSizeMake(390,844),
                     CGSizeMake(844,390),CGSizeMake(1024,768),CGSizeMake(1366,1024)}) {
        w.bounds=CGRectMake(0,0,screen.width,screen.height);
        w.safeAreaInsets=screen.width==844?UIEdgeInsets{0,47,21,47}:UIEdgeInsets{20,0,20,0};
        for(int mode:{0,1,2}) for(BOOL keyboard:{NO,YES}) {
            c->_mode=mode;c->_bagOpen=c->_statsOpen=YES;c->_kbOn=keyboard;begin();
            check(c->_pad.hidden&&c->_swipe.hidden&&c->_stripButton.hidden&&c->_dismissButton.hidden,
                  "targeting interceptors suspended");
            for(int i=0;i<5;++i)check(c->_clusterViews[i].hidden==(i!=2||!keyboard),"ordinary cluster suppressed");
            for(int i=0;i<5;++i) {
                begin();auto b=c->_aimButtons[i];
                const bool shouldShow = i!=2 || !keyboard;
                check(b.hidden==!shouldShow&&b.enabled==shouldShow&&b.frame.size.width>=44&&b.frame.size.height>=44
                    &&CGRectContainsRect(w.bounds,b.frame)
                    &&CGRectGetMinY(b.frame)+0.01>=bottom*screen.height,"aim slot geometry");
                check(CGRectEqualToRect(b.frame,c->_clusterViews[i].frame),"target slot reuses cluster geometry");
                for(int j=0;j<i;++j)check(!CGRectIntersectsRect(b.frame,c->_aimButtons[j].frame),"slots disjoint");
                if(!shouldShow)continue;
                [c aimDown:b];[c aimUp:b];[c aimUp:b];
                check(events.size()==1,"only one event");
                if(events.size()!=1)continue;
                auto e=events[0];
                check(e.type==SDL_USEREVENT&&e.user.code==revival_aim::event_code&&!e.user.data1,
                      "private event, not mouse or key");
                check(ch.receive(reinterpret_cast<uintptr_t>(e.user.data2))&&ch.take()==choices[i],"correct command");
            }
            ch.end();ch.set_presented(false);
            [c publishControlGeometry];
            check(c->_bagOpen&&c->_statsOpen&&!c->_clusterViews[0].hidden&&c->_aimButtons[0].hidden,
                  "panel state and ordinary controls restored");
        }
    }
    c->_kbOn=NO;
    NSString *names[]={@"Select",@"Exit",@"More",@"Find",@"Look"};
    NSString *labels[]={@"Select map destination",@"Exit map",@"More map actions",@"Find on map",@"Examine map square"};
    for(int mode:{0,1,2}) for(int i=0;i<5;++i) {
        c->_mode=mode;begin();auto button=c->_aimButtons[i];[c aimDown:button];
        ch.begin(true);[c publishControlGeometry];[c aimUp:button];
        check(events.empty()&&!button.hidden&&button.enabled&&ch.for_map(),"old target hold cannot fire on map");
        check([button.title isEqual:names[i]]&&[button.accessibilityLabel isEqual:labels[i]]
              &&[button.accessibilityIdentifier isEqual:[@"revival.map." stringByAppendingString:names[i].lowercaseString]],
              "visible title and accessibility match map role");
        [c aimDown:button];[c aimUp:button];[c aimUp:button];
        check(events.size()==1&&ch.receive(reinterpret_cast<uintptr_t>(events[0].user.data2))
              &&ch.take()==choices[i],"map delivers exactly one ticket");
        events.clear();ch.begin(true);[c publishControlGeometry];[c aimDown:button];
        ch.begin();[c publishControlGeometry];[c aimUp:button];
        check(!ch.for_map()&&events.empty()&&[button.accessibilityIdentifier hasPrefix:@"revival.aim."],
              "map hold cancelled and targeting restored");
    }
    ch.end();c->_kbOn=NO;ch.set_presented(true);[c publishControlGeometry];
    check(!ch.active()&&ch.presented()&&c->_pad.hidden&&c->_swipe.hidden
          &&c->_stripButton.hidden&&c->_dismissButton.hidden,
          "nested presentation suppresses interceptors without active lease");
    for(int i=0;i<5;++i)
        check(c->_clusterViews[i].hidden&&c->_aimButtons[i].hidden,
              "nested overlay hides ordinary controls and inactive target buttons");
    ch.set_presented(false);[c publishControlGeometry];
    check(!ch.presented()&&!c->_clusterViews[0].hidden,
          "ordinary controls restore when presentation ends");
    auto b=c->_aimButtons[0];auto other=c->_aimButtons[2];
    begin();[c aimUp:b];check(events.empty(),"orphan up");
    begin();[c aimDown:b];[c aimDown:b];[c aimUp:b];
    check(events.empty(),"duplicate down invalidates held press");
    begin();[c aimDown:b];[c aimCancel:b];[c aimUp:b];check(events.empty(),"drag off");
    begin();[c aimDown:b];ch.end();ch.begin();[c aimUp:b];check(events.empty(),"nested modal");
    begin();[c aimDown:b];[c applicationWillResignActive:nil];[c aimUp:b];check(events.empty(),"background");
    begin();[c aimDown:b];w.bounds=CGRectMake(0,0,568,320);[c aimUp:b];check(events.empty(),"relayout");
    begin();[c aimDown:b];w.hidden=YES;[c aimUp:b];w.hidden=NO;check(events.empty(),"hidden window");
    begin();[c aimDown:b];c->_moreButton.hidden=NO;[c aimUp:b];check(events.empty(),"More priority");
    c->_moreButton.hidden=YES;
    begin();[c aimDown:b];accept=false;[c aimUp:b];accept=true;
    check(events.empty()&&ch.can_emit(ch.snapshot()),"rejected enqueue is retryable");
    [c aimDown:b];[c aimUp:b];check(events.size()==1,"first retry after rejected push");
    begin();[c aimDown:b];[c aimDown:other];[c aimUp:other];[c aimUp:b];
    check(events.size()==1&&!b.hidden,"pending event retains touch shield");
    auto ticket=ch.snapshot();ch.interrupt();check(!ch.receive(ticket),"invalidated pending action");
    begin();[c aimDown:b];[c aimUp:b];check(ch.receive(ch.snapshot()),"received");
    ch.interrupt();check(ch.take()==action::none,"interrupted before consume");
    begin();c->_keyboardScreenFrame=CGRectMake(0,140,568,180);[c publishControlGeometry];
    check(!b.hidden&&!CGRectIntersectsRect(c->_keyboardScreenFrame,b.frame),"docked keyboard");
    c->_keyboardScreenFrame=CGRectMake(230,150,318,150);[c publishControlGeometry];
    check(!b.hidden&&!CGRectIntersectsRect(c->_keyboardScreenFrame,b.frame),"floating keyboard");
    ch.publish_room(false);
    c->_keyboardScreenFrame=CGRectMake(0,120,568,200);
    [c publishControlGeometry];
    check(b.hidden&&!c->_clusterViews[2].hidden,"short landscape leaves keyboard dismissal");
    if(errors){fprintf(stderr,"%d failures in %d checks\n",errors,cases);return 1;}
    printf("PASS %d native targeting checks on simulated windows and event queue\n",cases);
} }
'''
with tempfile.TemporaryDirectory(prefix="aim-buttons-") as tmp:
    source = Path(tmp) / "buttons.mm"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-framework", "Foundation",
                    "-framework", "CoreGraphics", "-I", str(root / "crawl-ref/source"),
                    "-I", str(root / "ios"), str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
