#!/usr/bin/env python3
"""Exercise the iOS defaults reader, selection path and layout with no real preferences."""
from pathlib import Path
import subprocess
import tempfile

ios = (Path(__file__).resolve().parents[1] / "ios_controls.mm").read_text()

def extract(signature):
    first = ios.index(signature)
    return ios[first:ios.index("\n}", first)+2] + "\n"

reader = extract("static NSInteger RevivalReadMovementMode(")
layout = extract("- (void)layoutSettingsPanel\n{")
select = extract("- (void)schemeChosen:(UIButton *)sender\n{")
write = extract("- (void)setMode:(NSInteger)mode\n{")
panel = extract("- (void)buildSettingsPanelInWindow:(UIWindow *)window\n{")
assert "How Spike" not in ios
assert "_mode = RevivalReadMovementMode([NSUserDefaults standardUserDefaults]);" in ios
for text in ("Swipe (default)", "Tap a square to move", "Use the arrows to move",
             "Swipe to step", "Hold to repeat", "one turn", "Save and Exit",
             "Items (gear and supplies)", "Spells (cast)", "Memorise (learn)",
             "Abilities (powers)", "Monsters (nearby foes)", "Skills (training)",
             "Commands has actions such as rest, drop, Look, Autofight and Autofire",
             "System Commands", "Navigation", "Look", "replay messages", "resume"):
    assert text in panel, text
for signature in ("- (void)relayoutForWindowBounds\n{", "- (void)toggleSettings\n{",
                  "- (void)syncFromGame\n{"):
    assert "[self layoutSettingsPanel]" in extract(signature)
assert "UIAccessibilityTraitSelected" in extract("- (void)refreshSchemeHighlight\n{")
assert "UIControlEventTouchUpInside" in panel and "UIControlEventTouchDown" not in panel
assert "b.tag = i;" in panel and "for (int i : {2, 0, 1})" in panel
assert "caption.userInteractionEnabled = NO;" in panel
key = next(line for line in ios.splitlines() if line.startswith("static NSString *const kModeKey"))
assert key.endswith('@"RevivalControlMode";')
program = r'''
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cstdio>
#include <cmath>
#include <initializer_list>
@interface MemoryDefaults:NSObject
@property(nonatomic,strong) NSMutableDictionary *values;
@end
@implementation MemoryDefaults
+ (instancetype)standardUserDefaults { static MemoryDefaults *instance=[MemoryDefaults new];return instance; }
- (id)objectForKey:(NSString*)key {return self.values[key];}
- (void)setBool:(BOOL)b forKey:(NSString*)key {self.values[key]=@(b);}
- (void)setInteger:(NSInteger)i forKey:(NSString*)key {self.values[key]=@(i);}
- (BOOL)synchronize{return YES;}
@end
#define NSUserDefaults MemoryDefaults
struct Insets{CGFloat top,left,bottom,right;};
CGRect UIEdgeInsetsInsetRect(CGRect b,Insets i){
    return CGRectMake(b.origin.x+i.left,b.origin.y+i.top,b.size.width-i.left-i.right,b.size.height-i.top-i.bottom);
}
static int measurements;
@interface Control:NSObject
@property(nonatomic) CGRect frame,bounds;
@property(nonatomic) CGSize contentSize;
@property(nonatomic) Insets safeAreaInsets;
@property(nonatomic) NSInteger tag;
@property(nonatomic) CGFloat lineHeight,preferredWidth;
@property(nonatomic,strong) Control *caption;
@end
@implementation Control
- (Control*)titleLabel{return self;}
- (Control*)font{return self;}
- (Control*)viewWithTag:(int)tag {assert(tag==100);return self.caption;}
- (CGSize)sizeThatFits:(CGSize)limit {
    ++measurements;assert(limit.width>0);
    return CGSizeMake(limit.width,self.lineHeight*ceil(self.preferredWidth/limit.width));
}
@end
typedef Control UIButton;
typedef Control UILabel;
''' + key + "\n" + reader + r'''
@interface Controller:NSObject {
@public
    Control *_hostWindow,*_settingsCard,*_settingsTitle,*_settingsHelp,*_settingsDone,*_settingsBody,*_settingsReturnToMenu,*_settingsShareDiagnostics;
    NSArray<UIButton*> *_schemeButtons;
    CGRect _settingsSafeBounds;
    CGSize _settingsLineHeights;
    NSInteger _mode,applied,cancelled,closed,highlighted;
}
- (void)setMode:(NSInteger)mode;
@end
@implementation Controller
- (void)applyMode{++applied;}
- (void)cancelMovementInput{++cancelled;}
- (void)closeSettings{++closed;}
- (void)refreshSchemeHighlight{++highlighted;}
''' + layout + write + select + r'''
@end
int checks;
void check(bool value,const char *what){
    ++checks;if(!value){fprintf(stderr,"FAIL %s\n",what);abort();}
}
int main(){@autoreleasepool{
    auto d=[MemoryDefaults standardUserDefaults]; d.values=[NSMutableDictionary dictionary];
    check(RevivalReadMovementMode(d)==2,"fresh install chooses Swipe");
    check([d.values[@"RevivalSwipeDefaultV1"] boolValue]&&[d.values[kModeKey] isEqual:@2],"migration stored");
    for(int old:{0,1,2}){
        [d.values removeObjectForKey:@"RevivalSwipeDefaultV1"];
        d.values[kModeKey]=@(old);
        check(RevivalReadMovementMode(d)==2,"approved one-time migration");
    }
    [d.values removeObjectForKey:kModeKey];
    check(RevivalReadMovementMode(d)==2,"missing preference after migration");
    for(id value in @[@"bad mode",@"0",@YES,@NO,@(-1),@3,@1.5,@[],[NSNull null]]){
        d.values[kModeKey]=value;
        check(RevivalReadMovementMode(d)==2,"invalid preference falls back to Swipe");
    }
    Controller *c=[Controller new];
    c->_hostWindow=[Control new];c->_settingsCard=[Control new];c->_settingsBody=[Control new];
    c->_settingsTitle=[Control new];c->_settingsHelp=[Control new];c->_settingsDone=[Control new];c->_settingsReturnToMenu=[Control new];c->_settingsShareDiagnostics=[Control new];
    c->_schemeButtons=@[[Control new],[Control new],[Control new]];
    for(int i=0;i<3;++i){
        Control *b=c->_schemeButtons[i];b.tag=(i+2)%3;b.caption=[Control new];
        [c schemeChosen:b];
        check(c->_mode==b.tag&&RevivalReadMovementMode(d)==b.tag,"choice survives relaunch");
        check(c->applied==i+1&&c->cancelled==i+1&&c->closed==i+1&&c->highlighted==i+1,"one choice and movement cancelled");
    }
    [c setMode:8];check(c->_mode==2&&RevivalReadMovementMode(d)==2,"invalid choice cannot persist");
    for(auto screen:{CGSizeMake(320,568),CGSizeMake(568,320),CGSizeMake(375,667),CGSizeMake(667,375),
                     CGSizeMake(390,844),CGSizeMake(844,390),CGSizeMake(1024,768),CGSizeMake(1366,1024)}){
        auto w=c->_hostWindow;w.bounds=CGRectMake(2,3,screen.width,screen.height);
        w.safeAreaInsets=screen.width==844?Insets{0,47,21,47}:Insets{20,0,20,0};
        CGRect safe=UIEdgeInsetsInsetRect(w.bounds,w.safeAreaInsets);
        for(CGFloat scale:{1.,1.5,3.}){
            c->_settingsDone.lineHeight=c->_settingsTitle.lineHeight=22*scale;
            c->_settingsShareDiagnostics.lineHeight=22*scale;
            c->_settingsTitle.preferredWidth=165*scale;
            c->_settingsHelp.lineHeight=18*scale;c->_settingsHelp.preferredWidth=2250*scale;
            for(Control *b in c->_schemeButtons){b.caption.lineHeight=18*scale;b.caption.preferredWidth=660*scale;}
            [c layoutSettingsPanel];
            int before=measurements;
            [c layoutSettingsPanel];
            check(measurements==before,"idle tick leaves scrolling and focus alone");
            CGRect frame=c->_settingsCard.frame,card=CGRectMake(0,0,frame.size.width,frame.size.height);
            auto body=c->_settingsBody;
            CGRect done=c->_settingsDone.frame;
            check(CGRectContainsRect(safe,frame),"panel within safe area");
            check(CGRectContainsRect(card,done)&&done.size.height>=44,"Done pinned and large enough");
            check(CGRectContainsRect(card,body.frame)&&!CGRectIntersectsRect(body.frame,done)&&body.frame.size.height>=44,
                  "scroll viewport above Done");
            CGRect content=CGRectMake(0,0,body.contentSize.width,body.contentSize.height);
            check(CGRectContainsRect(content,c->_settingsTitle.frame),"title fits");
            CGFloat previous=CGRectGetMaxY(c->_settingsTitle.frame);
            for(Control *b in c->_schemeButtons){
                check(b.frame.size.height>=44&&b.frame.size.width>=44&&CGRectGetMinY(b.frame)>previous
                      &&CGRectContainsRect(content,b.frame),"independent scheme targets");
                CGRect local=CGRectMake(0,0,b.frame.size.width,b.frame.size.height);
                check(CGRectContainsRect(local,b.caption.frame)
                      &&[b.caption sizeThatFits:b.caption.frame.size].height<=b.caption.frame.size.height,"caption fits");
                previous=CGRectGetMaxY(b.frame);
            }
            check(CGRectContainsRect(content,c->_settingsHelp.frame)&&CGRectGetMinY(c->_settingsHelp.frame)>previous,
                  "help reachable by scrolling");
        }
    }
    printf("PASS %d movement settings, migration, selection, safe area and scaled text checks\n",checks);
}}
'''
with tempfile.TemporaryDirectory(prefix="movement-settings-") as tmp:
    src = Path(tmp)/"settings.mm"
    src.write_text(program)
    exe = src.with_suffix("")
    subprocess.run(["clang++","-std=c++17","-fobjc-arc","-framework","Foundation",
                    "-framework","CoreGraphics",str(src),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
