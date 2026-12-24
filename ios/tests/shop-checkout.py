#!/usr/bin/env python3
"""Run the real shop command and checkout loops with disposable stock and a popup spy."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
src = (game / "shopping.cc").read_text()
def method(name):
    i = src.index(name)
    return src[i:src.index("\n}",i)+2] + "\n"

h = (game / "revival-touch-target.h").read_text()
i = h.index("struct revival_touch_target_state")
touch = h[i:h.index("\n};", i)+3]
ctor = method("ShopMenu::ShopMenu(")
cost = method("int ShopMenu::selected_cost(") + method("int ShopMenu::max_cost(")
purchase = method("void ShopMenu::purchase_selected(")
command = method("bool ShopMenu::process_command(")
buttons = ""
if "void ShopMenu::init_touch_controls(" in src:
    buttons = method("void ShopMenu::init_touch_controls(") + method("void ShopMenu::show_touch_more(")
else:
    buttons = "void ShopMenu::init_touch_controls() {}\n"
program = r'''
''' + (Path(__file__).with_name("touch-display.h")).read_text() + r'''
#define ASSERT(x) assert(x)
struct no_excursions {};
enum class easy_confirm_type {none,all};
struct {easy_confirm_type easy_confirm=easy_confirm_type::all;} Options;
enum {MSGCH_PROMPT,ACT_EXECUTE,ACT_EXAMINE,CMD_MENU_ACCEPT_SELECTION,
      CMD_MENU_CYCLE_MODE,CMD_MENU_EXIT,CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN};
using command_type=int;
enum {CK_PGUP=901,CK_PGDN=902};
int channel_to_colour(int){return 0;}
string colour_to_str(int){return "white";}
struct Player {int gold=100;map<int,int> last_pickup={{8,3}};} you;
struct item_def {int id,price,quantity=1;bool listed=false;};
using level_pos=int;
enum {MF_MULTISELECT=1, MF_QUIET_SELECT=2, MF_ALLOW_FORMATTING=4, MF_INIT_HOVER=8, MF_USE_TWO_COLUMNS=16};
struct shop_struct {vector<item_def> stock={{1,30},{2,50},{3,90}};};
string shop_name(shop_struct&){return "Test store";}
struct {bool is_on_list(const item_def& i,const int*)const{return i.listed;}} shopping_list;
bool answer=false,voucher=false,full=false;
int prompts,purchases,spent_vouchers,failures,total;
string question;
bool have_voucher(){return voucher;}
bool yesno(const char *q,bool lower,int def,bool clear,bool interrupt,bool silent=false){
    assert(lower&&def=='n'&&!clear&&!interrupt);
    ++prompts;
    question=q?q:"";
    return answer;
}
bool _purchase(shop_struct& shop,int,int i,int price,bool use){
    assert(i>=0 && i<(int)shop.stock.size() && price==shop.stock[i].price);
    if(use){assert(voucher);voucher=false;++spent_vouchers;}
    else {assert(you.gold>=price);you.gold-=price;}
    ++purchases;
    shop.stock.erase(shop.stock.begin()+i);
    return !full;
}
struct MenuEntry {
    item_def* data=nullptr;
    bool marked=false;
    int hotkey=0;
    string name;
    MenuEntry()=default;
    MenuEntry(string s,int,int,int key=0):hotkey(key),name(s){}
    virtual ~MenuEntry()=default;
};
enum {MF_SINGLESELECT=32,MF_ARROWS_SELECT=64,KMC_CONFIRM=1,MEL_ITEM};
const int NUM_ORDERS=3;
string shopping_order_names[]={"type","price","name"};
int next_key=0,more_opens=0,control_key=0,page=0;
struct Menu {
    vector<MenuEntry*> rows;
    Menu(int flags,string,int context){assert(context==KMC_CONFIRM && flags&MF_SINGLESELECT);}
    ~Menu(){for(auto e:rows)delete e;}
    void set_more(string){}
    void set_title(string){}
    void add_entry(MenuEntry *entry){rows.push_back(entry);}
    void set_hovered(int){}
    vector<MenuEntry*> show(){
        ++more_opens;
        for(auto e:rows)if(e->hotkey && e->hotkey==next_key)return {e};
        return {};
    }
};
struct ShopEntry:MenuEntry{
    item_def* item;
    int cost;
    explicit ShopEntry(item_def &i):item(&i),cost(i.price){data=&i;}
};
struct InvMenu {
    vector<MenuEntry*> items;
    explicit InvMenu(int){}
    void set_flags(int){}
    int get_flags(){return 0;}
    void set_tag(string){}
    void set_title(string){}
    bool alive=true;
    int menu_action=ACT_EXECUTE;
    struct {shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);} m_ui;
    bool process_command(int cmd){
        if(cmd==CMD_MENU_PAGE_UP)--page;
        if(cmd==CMD_MENU_PAGE_DOWN)++page;
        return cmd!=CMD_MENU_EXIT;
    }
    vector<MenuEntry*> selected_entries()const{
        vector<MenuEntry*> result;
        for(auto e:items)if(e->marked)result.push_back(e);
        return result;
    }
    void clear(){for(auto e:items)delete e;items.clear();}
    ~InvMenu(){clear();}
};
''' + touch + r'''
struct ShopMenu:InvMenu {
    shop_struct& shop;
    shared_ptr<revival_touch_target_state> touch_controls;
    bool touch_done=false;
    void show_touch_more();
    int order=0;
    bool cycle_mode(bool){
        if(can_purchase)menu_action=menu_action==ACT_EXECUTE?ACT_EXAMINE:ACT_EXECUTE;
        return can_purchase;
    }
    int pos=1,outside_items=0;
    vector<int> bought_indices;
    bool bought_something=false,can_purchase=true;
    formatted_string more;
    ShopMenu(shop_struct&,const level_pos&,bool);
    void init_entries(){for(auto& i:shop.stock)items.push_back(new ShopEntry(i));}
    void update_help(){}
    void update_more(){}
    void update_menu(bool){}
    void resort(){}
    int selected_cost(bool use_shopping_list=false)const;
    int max_cost(bool use_shopping_list=false)const;
    bool process_command(command_type);
    void purchase_selected();
    void init_touch_controls();
    bool process_key(int key){control_key=key;return true;}
};
''' + ctor + cost + purchase + command + buttons + r'''
void check(bool ok,string label){
    ++total;
    if(!ok){++failures;fprintf(stderr,"FAIL %s\n",label.c_str());}
}
void reset(){
    you=Player{};answer=voucher=full=false;
    prompts=purchases=spent_vouchers=0;question.clear();
}
void submit(ShopMenu& m,string kind="tap"){
    auto& root=*m.m_ui.vbox;
    if(find_button(root,"Buy"))gesture(root,"Buy",kind);
}
int main(){
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,true);m.items[0]->marked=true;
        m.process_command(CMD_MENU_ACCEPT_SELECTION);
        check(prompts==1&&question.find("30 gold")!=string::npos,
              "Return also needs an actual popup question");
        check(!purchases && you.gold==100 && m.shop.stock.size()==3,"No by keyboard");
    }
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,true);
        check(find_button(*m.m_ui.vbox,"Buy"),"touch Buy exists");
        submit(m);
        check(prompts==0 && purchases==0,"empty checkout");
        m.items[0]->marked=true;
        for(auto k:{"orphan","drag","reflow","right"})submit(m,k);
        check(prompts==0 && purchases==0,"guarded release");
        submit(m);
        check(prompts==1&&!purchases && you.gold==100&&m.items[0]->marked,"No retains selection");
        answer=true;submit(m);
        check(prompts==2&&purchases==1&&you.gold==70&&m.shop.stock.size()==2
              &&m.shop.stock.front().id==2&&m.bought_something,"Yes buys selected once");
        submit(m);
        check(purchases==1&&prompts==2,"no repeated purchase");
    }
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,true); m.shop.stock[1].listed=true;answer=true;
        submit(m);
        check(prompts==1&&question.find("shopping list")!=string::npos
              &&question.find("50 gold")!=string::npos&&you.gold==50&&purchases==1
              &&m.shop.stock[1].id==3,"list purchase and price");
    }
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,true);m.items[1]->marked=m.items[2]->marked=true;answer=true;
        submit(m);
        check(!prompts&&!purchases&&m.more.text.find("enough money")!=string::npos,"cannot afford");
        voucher=true;you.gold=49;submit(m);
        check(!prompts&&!purchases&&voucher,"voucher insufficient");
        you.gold=50;answer=false;submit(m);
        check(prompts==1&&question.find("voucher")!=string::npos&&question.find("140 gold")!=string::npos
              &&!purchases&&voucher&&you.gold==50,"voucher refusal");
        answer=true;submit(m);
        check(prompts==2&&purchases==2&&spent_vouchers==1&&you.gold==0&&m.shop.stock.size()==1,
              "one voucher covers most expensive selection");
    }
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,false);
        m.items[1]->marked=true;answer=true;
        submit(m);m.process_command(CMD_MENU_ACCEPT_SELECTION);
        check(!prompts&&!purchases&&!find_button(*m.m_ui.vbox,"Buy"),"remote shop read only");
    }
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,true);m.menu_action=ACT_EXAMINE;m.items[0]->marked=true;answer=true;
        submit(m);
        check(!prompts&&!purchases,"examine mode");
        m.menu_action=ACT_EXECUTE;full=true;submit(m);
        check(m.outside_items==1 && purchases==1&&you.last_pickup.at(8)==3,"outside delivery");
    }
    reset();
    {
        shop_struct stock;ShopMenu m(stock,1,true);
        auto more=[&](int key){
            next_key=key;
            if(find_button(*m.m_ui.vbox,"More"))gesture(*m.m_ui.vbox,"More");
        };
        more('m');check(m.menu_action==ACT_EXAMINE,"More to examine mode");
        more('m');check(m.menu_action==ACT_EXECUTE && more_opens==2,"More to marking mode");
        more('$');check(control_key=='$',"More to shopping list transfer");
        more('/');check(control_key=='/',"More to sort");
        control_key=0;more(CK_ESCAPE);
        check(control_key==0&&!prompts&&!purchases,"More cancellation");
        auto& root=*m.m_ui.vbox;
        if(find_button(root,"Down"))gesture(root,"Down");
        check(page==1,"page down");
        if(find_button(root,"Up"))gesture(root,"Up");
        check(page==0,"page up");
        if(find_button(*m.m_ui.vbox,"Leave"))gesture(*m.m_ui.vbox,"Leave");
        check(!m.alive && !purchases && !prompts,"Leave exits the active menu");
    }
    printf("%d/%d passed\n",total-failures,total);
    return failures!=0;
}
'''
with tempfile.TemporaryDirectory(prefix="shop-test-") as tmp:
    source = Path(tmp) / "shop.cpp"
    source.write_text(program)
    exe = Path(tmp) / "shop"
    subprocess.run(["clang++", "-std=c++14", "-DREVIVAL_IOS", "-DUSE_TILE_LOCAL", str(source),
                    "-o", str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
