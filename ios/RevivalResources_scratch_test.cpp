// POSIX scratch-only tests for the exact inline helper in RevivalResources.h.
// Build/run only in an explicitly disposable temporary directory.
#include "RevivalResources.h"
#include <dirent.h>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iterator>
#include <vector>

static bool put(const std::string &p, const std::string &s)
{
    std::ofstream f(p.c_str(), std::ios::binary);
    f << s;
    return f.good();
}
static bool has(const std::string &p, const std::string &s)
{
    std::ifstream f(p.c_str(), std::ios::binary);
    std::string v((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    return f.good() || f.eof() ? v == s : false;
}
static bool copy_tree(const std::string &from, const std::string &to)
{
    struct stat st;
    if (lstat(from.c_str(), &st) != 0) return false;
    if (S_ISREG(st.st_mode))
    {
        std::ifstream in(from.c_str(), std::ios::binary);
        std::ofstream out(to.c_str(), std::ios::binary);
        out << in.rdbuf();
        return in.good() || in.eof() ? out.good() : false;
    }
    if (!S_ISDIR(st.st_mode) || mkdir(to.c_str(), 0700) != 0) return false;
    DIR *d = opendir(from.c_str());
    if (!d) return false;
    bool ok = true;
    for (struct dirent *e = readdir(d); e; e = readdir(d))
    {
        if (!std::strcmp(e->d_name, ".") || !std::strcmp(e->d_name, "..")) continue;
        if (!copy_tree(from + "/" + e->d_name, to + "/" + e->d_name)) { ok = false; break; }
    }
    closedir(d);
    return ok;
}
static bool seed_bundle(const std::string &b)
{
    if (mkdir((b + "/dat").c_str(), 0700) != 0) return false;
    const char *dirs[] = {"dat/clua", "dat/database", "dat/defaults", "dat/des",
                          "dat/descript", "dat/dlua", "dat/tiles", "settings", "docs"};
    for (auto d : dirs) if (mkdir((b + "/" + d).c_str(), 0700) != 0) return false;
    return put(b + "/dat/dlua/loadmaps.lua", "map-sentinel\n")
        && put(b + "/dat/tiles/DejaVuSans.ttf", "font-sans\n")
        && put(b + "/dat/tiles/DejaVuSansMono.ttf", "font-mono\n")
        && put(b + "/docs/CREDITS.txt", "credits\n")
        && put(b + "/init.txt", "init\n")
        && put(b + "/settings/example.rc", "settings\n");
}
static bool protected_ok(const std::string &p)
{
    return has(p + "/saves/hero.cs", "save-A")
        && has(p + "/saves/second.cs", "save-second")
        && has(p + "/recovery/nested/opaque.bin", "opaque-B")
        && has(p + "/morgue/old.txt", "morgue")
        && has(p + "/macro.txt", "macro");
}
static void seed_player(const std::string &p)
{
    mkdir((p + "/saves").c_str(), 0700);
    mkdir((p + "/recovery").c_str(), 0700);
    mkdir((p + "/recovery/nested").c_str(), 0700);
    mkdir((p + "/morgue").c_str(), 0700);
    put(p + "/saves/hero.cs", "save-A");
    put(p + "/saves/second.cs", "save-second");
    put(p + "/recovery/nested/opaque.bin", "opaque-B");
    put(p + "/morgue/old.txt", "morgue");
    put(p + "/macro.txt", "macro");
    put(p + "/.revival-data-version", "old-version\n");
}
static bool run(const char *name, const std::string &bundle, const std::string &docs,
                bool expected, const char *failpoint = nullptr)
{
    char error[256];
    int rc = RevivalPreparePlayerDirectory(bundle.c_str(), docs.c_str(), error,
                                            sizeof(error), failpoint);
    bool ok = (rc == 0) == expected;
    std::cout << name << ": " << (ok ? "PASS" : "FAIL")
              << (error[0] ? std::string(" (") + error + ")" : "") << "\n";
    return ok;
}

int main()
{
    const char *scratch = std::getenv("REVIVAL_TEST_SCRATCH_ROOT");
    std::string tmpl = scratch && *scratch
        ? std::string(scratch) + "/revival-helper-XXXXXX"
        : "/tmp/revival-helper-XXXXXX";
    std::vector<char> pattern(tmpl.begin(), tmpl.end());
    pattern.push_back('\0');
    char *tmp = mkdtemp(pattern.data());
    if (!tmp) { std::cerr << "mkdtemp failed\n"; return 2; }
    const std::string root(tmp), seed = root + "/seed", fixture = root + "/fixture";
    const std::string bundle = root + "/bundle", docs = fixture + "/Documents";
    mkdir(seed.c_str(), 0700);
    mkdir((seed + "/saves").c_str(), 0700);
    put(seed + "/saves/hero.cs", "save-A");
    put(seed + "/saves/second.cs", "save-second");
    mkdir((seed + "/recovery").c_str(), 0700);
    mkdir((seed + "/recovery/nested").c_str(), 0700);
    mkdir((seed + "/morgue").c_str(), 0700);
    put(seed + "/recovery/nested/opaque.bin", "opaque-B");
    put(seed + "/morgue/old.txt", "morgue");
    put(seed + "/macro.txt", "macro");
    put(seed + "/.revival-data-version", "old-version\n");
    // Seed remains untouched; test cases mutate only this verified copy.
    if (!copy_tree(seed, fixture) || !protected_ok(fixture)) return 3;
    mkdir(docs.c_str(), 0700);
    mkdir(bundle.c_str(), 0700);
    if (!seed_bundle(bundle)) return 4;
    bool all = true;
    all &= run("valid bundle + missing player dir", bundle, docs, true);
    const std::string player = docs + "/StoneSoupRevival";
    seed_player(player);
    unlink((player + "/.revival-data-version").c_str());
    all &= run("legacy marker missing", bundle, docs, true);
    put(player + "/.revival-data-version", "different-version\n");
    all &= run("legacy marker changed", bundle, docs, true);
    all &= has(player + "/.revival-data-version", "different-version\n");
    all &= protected_ok(player);

    if (rename((bundle + "/dat").c_str(), (bundle + "/dat-held").c_str()) != 0) return 5;
    all &= run("missing dat directory", bundle, docs, false);
    rename((bundle + "/dat-held").c_str(), (bundle + "/dat").c_str());
    unlink((bundle + "/dat/dlua/loadmaps.lua").c_str());
    all &= run("missing key dat", bundle, docs, false);
    if (!put(bundle + "/dat/dlua/loadmaps.lua", "")) return 8;
    all &= run("empty required data", bundle, docs, false);
    put(bundle + "/dat/dlua/loadmaps.lua", "map-sentinel\n");
    unlink((bundle + "/dat/tiles/DejaVuSans.ttf").c_str());
    all &= run("partial resources", bundle, docs, false);
    put(bundle + "/dat/tiles/DejaVuSans.ttf", "font-sans\n");
    unlink((bundle + "/dat/tiles/DejaVuSans.ttf").c_str());
    symlink("/tmp", (bundle + "/dat/tiles/DejaVuSans.ttf").c_str());
    all &= run("required resource symlink conflict", bundle, docs, false);
    unlink((bundle + "/dat/tiles/DejaVuSans.ttf").c_str());
    put(bundle + "/dat/tiles/DejaVuSans.ttf", "font-sans\n");

    all &= run("injected before-create error", bundle, docs, false, "before-create");
    // A valid existing player directory is retained on interrupted return.
    all &= run("injected after-create interruption", bundle, docs, false, "after-create");
    all &= protected_ok(player);

    const std::string conflictDocs = root + "/conflict-docs", outside = root + "/outside";
    mkdir(conflictDocs.c_str(), 0700); mkdir(outside.c_str(), 0700);
    put(outside + "/sentinel", "outside-safe");
    symlink(outside.c_str(), (conflictDocs + "/StoneSoupRevival").c_str());
    all &= run("player symlink conflict", bundle, conflictDocs, false);
    all &= has(outside + "/sentinel", "outside-safe");

    // Each conflicting writable child must stay intact and untraversed.
    for (const char *leaf : {"saves", "morgue", "macro.txt", "revival-controls.log",
                             "revival-layout.log"})
    {
        std::string sub = root + "/test-" + leaf;
        std::string inner = sub + "/StoneSoupRevival";
        if (mkdir(sub.c_str(), 0700) || mkdir(inner.c_str(), 0700)) return 6;
        std::string link = inner + "/" + leaf;
        if (symlink(outside.c_str(), link.c_str()) != 0) return 7;
        all &= run(leaf, bundle, sub, false);
        struct stat st;
        all &= lstat(link.c_str(), &st) == 0 && S_ISLNK(st.st_mode);
        all &= has(outside + "/sentinel", "outside-safe");
    }
    // A current marker cannot hide a missing legacy dat directory. No
    // reinstall is needed now, and the generated test config stays untouched.
    put(player + "/.revival-data-version", "0.35.0-spike3");
    put(player + "/init.txt", "legacy-init-sentinel");
    put(player + "/saves/scores", "score-sentinel");
    all &= run("current marker, no legacy data", bundle, docs, true);
    all &= has(player + "/init.txt", "legacy-init-sentinel");
    all &= has(player + "/saves/scores", "score-sentinel");

    all &= protected_ok(player) && protected_ok(fixture);
    std::cout << (all ? "ALL PASS\n" : "FAILURES\n");
    return all ? 0 : 1;
}
