#!/usr/bin/env python3
"""Compile production UI wrapping snippets and syntax-check both iOS SDKs."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "crawl-ref/source"
TMP = ROOT.parent / "tmp"


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def block_after(source, marker):
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for pos in range(brace, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
    raise AssertionError(f"unterminated production block: {marker}")


def syntax_check(sdk_name):
    work = ROOT.parent
    platform = subprocess.check_output(
        ["bash", "-c", f"source '{ROOT}/ios/build-platform.sh'; WORK='{work}' DCSS_SDK={sdk_name} revival_configure_build_platform; printf '%s\\n%s\\n%s\\n' \"$SDK\" \"$TARGET_TRIPLE\" \"$VCPKG\""],
        text=True).splitlines()
    sdk, target, vcpkg = platform
    shim = ROOT / "ios/gles-shim"
    includes = [GAME, GAME / "rltiles", Path(vcpkg) / "include",
                Path(vcpkg) / "include/SDL2", Path(vcpkg) / "include/freetype2",
                Path(vcpkg) / "include/libpng16", GAME / "contrib/lua/src", shim]
    flags = ["clang++", "-target", target, "-isysroot", sdk, "-std=c++14",
             "-O2", "-g", "-DUSE_TILE", "-DUSE_TILE_LOCAL", "-DUSE_SDL",
             "-DUSE_GL", "-DUSE_GLES", "-DUSE_FT"]
    for inc in includes:
        flags += ["-I", str(inc)]
    flags += ["-include", str(ROOT / "ios/ios-prefix.h"), "-fsyntax-only"]
    failed = False
    for rel in ("ui.cc", "startup.cc"):
        cmd = flags + [str(GAME / rel)]
        print(f"== {sdk_name}: {rel} ==", flush=True)
        result = subprocess.run(cmd, cwd=ROOT)
        failed = failed or result.returncode != 0
    if failed:
        raise RuntimeError(f"{sdk_name} syntax check failed")


def main():
    ui = (GAME / "ui.cc").read_text()
    hdr = (GAME / "ui.h").read_text()
    unicode_h = (GAME / "unicode.h").read_text()
    startup = (GAME / "startup.cc").read_text()
    require("char *next_glyph(char *s);" in unicode_h, "native writable glyph signature changed")
    optin_start = ui.index("formatted_string text_to_split = m_text;", ui.index("if (wrap_long_words && width > 0)"))
    optin_end = ui.index("m_text_wrapped = m_font->split(text_to_split, width, height);", optin_start)
    optin = ui[optin_start:optin_end]
    split = block_after((GAME / "fontwrapper-ft.cc").read_text(),
                        "formatted_string FTFontWrapper::split(")

    harness = r'''#include <algorithm>
#include <cassert>
#include <climits>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>
using std::string; using std::vector; using std::min;
struct Op { int type; int colour; string text; };
const int FSOP_TEXT=1, FSOP_COLOUR=0, FSOP_BG=2;
struct formatted_string {
 vector<Op> ops;
 formatted_string()=default;
 formatted_string(const string& s) { ops.push_back({FSOP_TEXT,-1,s}); }
 string tostring() const { string s; for (auto&o:ops) if(o.type==FSOP_TEXT)s+=o.text; return s; }
 formatted_string& operator+=(const string&s) { if(ops.empty())ops.push_back({FSOP_TEXT,-1,{}}); ops.back().text+=s; return *this; }
 formatted_string& operator+=(const formatted_string&s) { ops.insert(ops.end(),s.ops.begin(),s.ops.end()); return *this; }
 formatted_string chop_bytes(int n) const { formatted_string r; r.ops.push_back({FSOP_TEXT,-1,tostring().substr(0,n)}); return r; }
 char& operator[](size_t i) { return ops.back().text[i]; }
};
struct Density { int logical_to_device(int n){return n;} } display_density;
char* next_glyph(char*p){ unsigned char c=*p; int n=c<0x80?1:(c&0xe0)==0xc0?2:(c&0xf0)==0xe0?3:4; return p+n; }
char* prev_glyph(char*p,char*start){ if(p<=start)return nullptr; --p; while(p>start && ((*p&0xc0)==0x80))--p; return p; }
int glyph_count(const char*s){int n=0;while(*s){s=next_glyph(const_cast<char*>(s));++n;}return n;}
int _find_newline(char*p){char*q=strchr(p,'\n');return q?int(q-p):INT_MAX;}
int find_index_before_width(char*p,unsigned w){int n=0;char*q=p;while(*q){if(*q=='\n')return INT_MAX;const char*z=next_glyph(q);if(n+1>(int)w)return int(q-p);q=(char*)z;++n;}return INT_MAX;}
struct Font { int char_height(bool=false){return 1;} int string_width(const char*s){return glyph_count(s);} };
Font font;
struct FTFontWrapper { int char_height(bool=false){return 1;} formatted_string split(const formatted_string&,unsigned,unsigned); };
''' + split + r'''
formatted_string apply_optin(formatted_string m_text, int width) {
 Font* m_font=&font; bool wrap_long_words=true; (void)wrap_long_words;
 if(wrap_long_words && width>0){
''' + optin + r'''
 return text_to_split; }
 return m_text;
}
int main(){
 FTFontWrapper wrapper;
 string prefix="[Dungeon] ";
 string a=prefix+"ABCDEFGHIJKLMNOPQRSTUVWXYZABCD";
 string b=prefix+"ABCDEFGHIJKLMNOPQRSTUVWXYZABCE";
 assert(a.size()==b.size() && a.substr(0,a.size()-1)==b.substr(0,b.size()-1));
 string suffix=", a level 19 Deep Elf Conjurer of Vehumet";
 string wide="水界長名水界長名水界長名水界長";
 string accented="ÉléonoreÉléonoreÉléonoreÉléono";
 for(int width:{14,29,80}) for(string name:{a,b,"Resume: "+a+suffix,"Resume: "+b+suffix,
                          "Resume: "+wide+suffix, "Resume: "+accented+suffix}){
  formatted_string original; original.ops.push_back({FSOP_COLOUR,7,{}}); original.ops.push_back({FSOP_TEXT,-1,name}); auto broken=wrapper.split(original,width,100);
  bool had_long=!broken.tostring().empty() && broken.tostring().find("..")!=string::npos;
  if(width < 40 && (name==a || name==b)) assert(had_long); // Original split ellipsizes the distinguishing tail.
  auto prepared=apply_optin(original,width); auto rendered=wrapper.split(prepared,width,100);
  string flat=rendered.tostring(), compact; for(char c:flat) if(c!='\n' && c!=' ')compact+=c;
  string expected; for(char c:name)if(c!=' ')expected+=c;
  if(compact!=expected){ std::cerr<<"content mismatch input="<<name<<" output="<<rendered.tostring()<<" width="<<width<<"\n"; return 2; }
  assert(original.tostring()==name);
  if(width==14) assert(had_long || rendered.tostring().find('\n')!=string::npos);
 }
 formatted_string exact("12345678901234 Tail");
 auto exact_rendered=wrapper.split(apply_optin(exact,14),14,100).tostring();
 assert(exact_rendered.find("12345678901234")!=string::npos);
 assert(exact_rendered.find("\n\n")==string::npos);
 std::cout<<"PASS production opt-in and FT split preserve full text across widths\\n";
}
'''
    TMP.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="startup-row-", dir=TMP) as td:
        cpp = Path(td) / "probe.cpp"
        exe = Path(td) / "probe"
        cpp.write_text(harness)
        subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", str(cpp), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

    require("label->set_wrap_long_words(true);" in startup, "saved row does not opt into long-token wrapping")
    require("label->set_ellipsize(true);" in startup, "generic legacy ellipsizing path missing")
    require("chars.at(i).save_loadable ? WHITE : RED" in startup and '" (WIZ)"' in startup,
            "unavailable/WIZ row state changed")
    require("num_saves > 0," in startup and "min(num_saves + 1, 3)" in startup,
            "iOS one-save scroller does not reserve New Game access")
    require("btn->id = NUM_GAME_TYPE + i;" in startup and "NUM_GAME_TYPE + num_chars" in startup,
            "save or New Game identifiers changed")
    require("Errors during initialization!" in startup and "[ctrl-p]" in startup,
            "warning or help action wiring missing")

    errors = []
    for sdk_name in ("iphoneos", "iphonesimulator"):
        try:
            syntax_check(sdk_name)
        except (subprocess.CalledProcessError, RuntimeError) as exc:
            errors.append(f"{sdk_name}: {exc}")
    if errors:
        raise RuntimeError("syntax failures: " + "; ".join(errors))
    print("PASS startup save-row regression")

if __name__ == "__main__":
    main()
