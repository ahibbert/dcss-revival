#!/usr/bin/env python3
"""Exercise panel/swipe hit order using the live native frame assignments."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
src = (root / "ios/ios_controls.mm").read_text()


def part(start, end):
    pos = src.index(start)
    return src[pos:src.index(end, pos)]


order = part("- (void)applyOverlayZOrder\n{", "- (void)cancelMovementInput\n{")
assert order.index("bringSubviewToFront:_dismissButton") < order.index("bringSubviewToFront:_swipe") < order.index("bringSubviewToFront:_stripButton")
layout = part("- (void)layoutPanelTargets\n{", "- (void)refreshMoreControl\n{")
game = (root / "crawl-ref/source/tilesdl.cc").read_text()
start = game.index("    if (revival_panel::context().publish({")
publish = game[start:game.index("#endif", start)]
assert game.index("    layout_statcol();", game.index("void TilesFramework::do_layout()")) < start
assert "[self layoutPanelTargets];" in part("- (void)refreshMoreControl\n{", "[self publishControlGeometry];")
start = game.index("        const int sidebar_min_pw =", game.index("void TilesFramework::do_layout()"))
sidebar = game[start:game.index("\n    }\n",start)]
constants = "\n".join(next(line for line in game.splitlines() if line.startswith("static const int "+name+" ="))
                      for name in ("REVIVAL_STRIP_CHARS","REVIVAL_STRIP_LINES","min_stat_height","map_stat_margin"))
program = r'''
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cmath>
#include <cstdio>
#include <vector>
#include "RevivalMovement.h"
#include "RevivalPanelGeometry.h"
#include "RevivalSwipeGeometry.h"
#include "RevivalMore.h"
#include "RevivalAim.h"
#include "RevivalPopupState.h"
#define RevivalLogControls(...) ((void)0)
@interface UIView : NSObject
@property (nonatomic) CGRect frame,bounds;
@property (nonatomic) BOOL hidden;
@end
@implementation UIView
@end
@interface UIButton : UIView @end
@implementation UIButton @end
@interface UITouch : NSObject
@property (nonatomic) CGPoint point;
- (CGPoint)locationInView:(UIView *)view;
@end
static void (*onSample)()=nullptr;
@implementation UITouch
- (CGPoint)locationInView:(UIView *)view { if(onSample){auto fire=onSample;onSample=nullptr;fire();}return self.point; }
@end
@interface UIEvent : NSObject
@property (nonatomic) NSTimeInterval timestamp;
@end
@implementation UIEvent @end
using SDL_Keycode=int;
enum {SDL_USEREVENT=100,SDLK_KP_1=31,SDLK_KP_2,SDLK_KP_3,SDLK_KP_4,SDLK_KP_5,
      SDLK_KP_6,SDLK_KP_7,SDLK_KP_8,SDLK_KP_9,SDLK_PERIOD};
struct SDL_Event {int type;struct {int code;void *data1,*data2;} user;};
static std::vector<int> directions;
static int taps,errors;
static BOOL panel;
static bool gameInProgress = true;
static bool revival_game_in_progress() { return gameInProgress; }
static BOOL RevivalBagOpenOverlay(){return NO;}
static BOOL RevivalDungeonTap(){return NO;}
static void RevivalPushTap(int,int){++taps;}
static void RevivalPushRightTap(int,int){}
static void RevivalPushKey(SDL_Keycode){}
static int SDL_PushEvent(SDL_Event *e){
 if(e->type!=SDL_USEREVENT||e->user.code!=revival_movement::event_code
    ||reinterpret_cast<uintptr_t>(e->user.data2)!=revival_movement::context().snapshot())++errors;
 directions.push_back((int)reinterpret_cast<uintptr_t>(e->user.data1));return 1;
}
''' + part("static const double kPi =", ";") + ";\n" + part(
    "static void RevivalPushMovement(", "// A tap,") + part(
    "static const SDL_Keycode kDirKeys", "// -----") + part(
    "@interface RevivalSwipeView", "// Explicit acknowledgement") + r'''
@interface Panels:NSObject {
@public
    UIView *_hostWindow;
    UIButton *_stripButton,*_dismissButton;
    UIView *_settingsCard;
    RevivalSwipeView *_swipe;
    BOOL _bagOpen,_statsOpen;
}
@property (nonatomic) CGRect lastGoodSwipeFrame,lastTracedSwipeFrame;
@property (nonatomic) BOOL hasLastGoodSwipeFrame,hasSwipeTraceState,lastTracedSwipeHidden;
@property (nonatomic) uint64_t lastGoodSwipePanelRevision;
@property (nonatomic) NSInteger lastSwipeGuardMask,lastTracedSwipeMode,mode;
@end
@implementation Panels
''' + layout + r'''
@end
static Panels *controls;
static UIButton *strip,*dismiss;
static RevivalSwipeView *swipe;
static CGRect statsRect;
static int toggles,rawTaps,wakes;
void RevivalRefreshMoreControl(){++wakes;}
static void publishLayout(int w,int h,int divider,int left,int bottom,bool bag,bool full){
    struct {int x,y;} m_windowsz={w,h};
    const int m_stat_x_divider=divider;
    struct Stat {int sx,ey;} stat={left,bottom};
    Stat *m_region_stat=&stat;
    const bool m_revival_layout_bag_open=bag,m_revival_layout_stats_open=full;
''' + publish + r'''
}
''' + constants + r'''
struct Grid {
    int glyph;
    int grid_width_to_pixels(int columns)const{return glyph*columns;}
};
static void assignFrames(int width,int height,BOOL expanded,int density=1,
                         int glyph=7,int rowHeight=14,int tabSize=32){
    // Run the real closed-bag sidebar calculation with configurable font
    // metrics, then test conversion from SDL coordinates to UIKit points.
    struct {int tile_min_stat_width_characters;} Options={42};
    struct {int x,y;} m_windowsz={width,height};
    Grid stats={glyph},tabs={tabSize};
    Grid *m_region_stat=&stats,*m_region_tab=&tabs;
    const bool s_revival_bag_ui=true,m_revival_layout_bag_open=false;
    auto revival_stats_compact=[&](){return !expanded;};
    int sidebar_pw=0,m_stat_x_divider=width;
    if(height<=width){
''' + sidebar + r'''
    }
    const int left=height>width?0:m_stat_x_divider+map_stat_margin;
    if(m_stat_x_divider<=0||(expanded&&width-left<42*glyph))++errors;
    controls->_hostWindow.bounds=CGRectMake(0,0,width,height);
    controls->_statsOpen=expanded;
    publishLayout(width*density,height*density,m_stat_x_divider*density,left*density,
                  (expanded?min_stat_height:REVIVAL_STRIP_LINES)*rowHeight*density,false,expanded);
    [controls layoutPanelTargets];
    dismiss.hidden=!expanded;
}
static BOOL contains(CGRect r,CGPoint p){return !CGRectIsNull(r)&&!CGRectIsEmpty(r)
    &&p.x>=CGRectGetMinX(r)&&p.x<CGRectGetMaxX(r)
    &&p.y>=CGRectGetMinY(r)&&p.y<CGRectGetMaxY(r);}
enum Hit {HIT_RAW,HIT_SWIPE,HIT_DISMISS,HIT_STRIP};
static Hit topHit(CGPoint p){
    if(strip&&!strip.hidden&&contains(strip.frame,p))return HIT_STRIP;
    if(swipe&&!swipe.hidden&&contains(swipe.frame,p))return HIT_SWIPE;
    if(dismiss&&!dismiss.hidden&&contains(dismiss.frame,p))return HIT_DISMISS;
    return HIT_RAW;
}
int main(){@autoreleasepool{
 strip=[UIButton new];dismiss=[UIButton new];swipe=[RevivalSwipeView new];
 controls=[Panels new];controls->_hostWindow=[UIView new];
 controls->_swipe=swipe;controls->_dismissButton=dismiss;controls->_stripButton=strip;
 gameInProgress=false;
 controls->_hostWindow.bounds=CGRectMake(0,0,440,956);
 [controls layoutPanelTargets];
 if(!CGRectIsEmpty(swipe.frame)){fprintf(stderr,"FAIL startup swipe frame must be zero\n");return 1;}
 gameInProgress=true;
 UITouch *touch=[UITouch new];UIEvent *event=[UIEvent new];NSSet *set=[NSSet setWithObject:touch];
 auto drag=[&](CGPoint a,CGPoint b){
  auto &ctx=revival_movement::context();ctx.interrupt();ctx.ready(true);
  directions.clear();touch.point=a;event.timestamp=0;
  Hit h=topHit(a);
  if(h==HIT_SWIPE)[swipe touchesBegan:set withEvent:event];
  touch.point=b;event.timestamp=.12;
  if(h==HIT_SWIPE){[swipe touchesMoved:set withEvent:event];[swipe touchesEnded:set withEvent:event];}
  else if(h==HIT_STRIP)++toggles;
  else if(h==HIT_RAW)++rawTaps;
  return h;
 };
 int checks=0,failures=0;
 auto check=[&](BOOL ok,const char*label){++checks;if(!ok){++failures;fprintf(stderr,"FAIL %s\n",label);}};
 assignFrames(568,320,YES);statsRect=CGRectMake(258,0,310,182);
 Hit a=drag(CGPointMake(300,100),CGPointMake(335,100));
 check(contains(statsRect,CGPointMake(300,100)),"sample begins inside expanded stats");
 check(a==HIT_STRIP&&directions.empty(),"expanded stats drag sends zero movement");
 assignFrames(667,375,YES);statsRect=CGRectMake(357,0,310,182);
 a=drag(CGPointMake(400,100),CGPointMake(435,100));
 check(contains(statsRect,CGPointMake(400,100)),"second sample begins inside expanded stats");
 check(a==HIT_STRIP&&directions.empty(),"second expanded stats drag sends zero movement");
 assignFrames(568,320,NO);
 a=drag(CGPointMake(100,220),CGPointMake(135,220));
 check(a==HIT_SWIPE&&directions.size()==1,"real dungeon swipe emits exactly one step");
 assignFrames(390,844,NO);
 a=topHit(CGPointMake(380,80));
 check(a==HIT_SWIPE,"compact portrait top-right dungeon does not toggle stats");
 assignFrames(844,390,NO);
 a=topHit(CGPointMake(570,40));
 check(a==HIT_SWIPE,"compact landscape dungeon area does not toggle stats");
 for(int d:{1,2,3})for(int w:{568,667,844,932})for(bool expanded:{false,true}){
  int height=w==568?320:w==667?375:390;
  int left=w-(expanded?310:182),right=left-4,bottom=expanded?182:70;
  assignFrames(w,height,expanded,d);
  check(topHit({CGFloat(left),1})==HIT_STRIP,"stats own first pixel");
  check(topHit({CGFloat(w-1),CGFloat(bottom-1)})==HIT_STRIP,"stats own last pixel");
  check(topHit({CGFloat(left+1),CGFloat(bottom)})==HIT_RAW,"sidebar below stats free");
  check(topHit({CGFloat(right),1})==HIT_RAW,"gutter excluded");
  check(topHit({CGFloat(right-1),1})==HIT_SWIPE,"last dungeon column");
  a=drag({CGFloat(left+1),30},{CGFloat(left+33),30});
  check(a==HIT_STRIP&&directions.empty(),"stats drag never steps");
  a=drag({10,100},{44,100});
  check(a==HIT_SWIPE&&directions.size()==1,"one real dungeon step");
  swipe.hidden=YES;
  check(topHit({CGFloat(left),20})==HIT_STRIP,"Tap stats target");
  check(topHit({CGFloat(right-1),20})==(expanded?HIT_DISMISS:HIT_RAW),"Tap dungeon target");
  swipe.hidden=NO;
  const int refreshes=wakes;
  assignFrames(w,height,expanded,d);
  check(wakes==refreshes,"unchanged layout no wake");
 }
 for(int d:{1,2,3})for(bool expanded:{false,true}){
  assignFrames(375,667,expanded,d);
  int edge=expanded?182:70;
  check(topHit({32,CGFloat(edge-1)})==HIT_STRIP,"portrait stats bottom");
  check(topHit({32,CGFloat(edge)})==HIT_SWIPE,"portrait dungeon begins below stats");
  check(drag({32,CGFloat(edge+1)},{68,CGFloat(edge+1)})==HIT_SWIPE
        &&directions.size()==1,"portrait step");
 }
 for(int width:{568,667,844})for(int glyph:{6,7,8,9})for(int cell:{32,44})
 for(bool expanded:{false,true}){
  assignFrames(width,320,expanded,2,glyph,16,cell);
  const auto layout=revival_panel::context().snapshot();
  CGFloat left=layout.stats_left/2.0,right=layout.dungeon_right/2.0;
  check(right>0&&left>=right,"positive game and sidebar width");
  check(topHit({left,CGFloat(expanded?207:79)})==HIT_STRIP,"last stat line");
  check(topHit({right-1,16})==HIT_SWIPE,"font-dependent dungeon edge");
  check(drag({left+2,42},{left+38,42})==HIT_STRIP&&directions.empty(),"font-dependent stats");
 }
 assignFrames(568,320,NO);
 // Force a layout publication during the first location sample, after
 // UIKit has routed the gesture using its previous view hierarchy.
 onSample=[](){publishLayout(568,320,254,258,182,false,true);};
 a=drag({300,100},{335,100});
 check(!onSample&&directions.empty(),"layout changed during touch begin");
 assignFrames(568,320,NO);
 for(bool lift:{false,true}){
  assignFrames(568,320,NO);
  directions.clear();taps=0;touch.point={300,100};
  [swipe touchesBegan:set withEvent:event];
  onSample=[](){publishLayout(320,568,320,0,70,false,false);};
  touch.point={lift?302.0:335.0,100};
  if(!lift)[swipe touchesMoved:set withEvent:event];
  [swipe touchesEnded:set withEvent:event];
  check(!onSample&&directions.empty()&&!taps,"rotation sample cancels drag or tap");
 }
 assignFrames(568,320,NO);
 auto &ctx=revival_movement::context();ctx.ready(true);
 directions.clear();touch.point={300,100};[swipe touchesBegan:set withEvent:event];
 // The SDL layout changed before the main queue delivered the frame update.
 publishLayout(568,320,254,258,182,false,true);
 touch.point={335,100};[swipe touchesEnded:set withEvent:event];
 check(directions.empty(),"held swipe cancelled at publication");
 a=drag({300,100},{335,100});
 check(directions.empty(),"stale frame cannot acquire swipe");
 [controls layoutPanelTargets];
 check(!CGRectIsEmpty(swipe.frame)&&CGRectIsEmpty(strip.frame),"state mismatch retains swipe frame");
 controls->_statsOpen=YES;[controls layoutPanelTargets];
 check(topHit({300,100})==HIT_STRIP,"stats expansion delivered");
 controls->_hostWindow.bounds=CGRectMake(0,0,320,568);
 [controls layoutPanelTargets];
 check(!CGRectIsEmpty(swipe.frame)&&CGRectIsEmpty(strip.frame),"rotation mismatch retains swipe frame");
 controls->_bagOpen=YES;publishLayout(320,568,320,0,70,true,true);
 [controls layoutPanelTargets];
 check(!CGRectIsEmpty(swipe.frame)&&CGRectIsEmpty(strip.frame)&&!CGRectIsEmpty(dismiss.frame),
       "bag state retains nonzero swipe geometry without stat geometry");
 if(failures){fprintf(stderr,"%d/%d panel hit-order checks failed\n",failures,checks);return 1;}
 printf("PASS %d panel hit-order checks\n",checks);return errors?1:0;
}}
'''

with tempfile.TemporaryDirectory(prefix="panel-touch-") as tmp:
    path = Path(tmp) / "panel.mm"
    exe = path.with_suffix("")
    path.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-framework", "Foundation",
                    "-framework", "CoreGraphics", "-I", str(root / "crawl-ref/source"),
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
