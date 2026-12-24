#!/usr/bin/env python3
"""Exercise real DCSS package I/O only in a new, private temporary directory."""
import hashlib
import select
import signal
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
end_source = (game / "end.cc").read_text()
start = end_source.index("void retire_finished_game()")
cleanup = end_source[start:end_source.index("NORETURN void screen_end_game(", start)]
# Exercise the current tag decision and crash destructor against package.cc.
# The host supplies the failing Lua result and replaces UI/process shutdown.
def excerpt(name, begin, end):
    text = (game / name).read_text()
    assert text.count(begin) == 1, begin
    at = text.index(begin)
    return text[at:text.index(end, at)]

decision = excerpt("tags.cc", '    if (!dlua.callfn("dgn_save_data",', '\n    CANARY;')
dispose = excerpt("player.cc", 'player::~player()', '\nbool player::airborne')
handler = excerpt("main.cc", '        catch (const ext_fail_exception &fe)',
                  '        catch (const short_read_exception&)')
assert "CrawlIsCrashing = true;" in (game / "end.cc").read_text()

driver = r'''
#undef fsetxattr
#undef fgetxattr
#include <sys/xattr.h>
#include "package.h"
#include "game-exit-type.h"
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <stdexcept>
#include <sys/stat.h>
#include <unistd.h>

static const char *const name = "EndFixture.cs";
static const char data[] = "disposable terminal checkpoint";
static int reject = 0;
static int attempts = 0, warnings = 0;
static bool reject_marker = false, reject_read = false;
extern "C" ssize_t inject_getattr(int fd, const char *key, void *value, size_t n,
                                    uint32_t pos, int flags) {
    if (reject_read) { errno = EIO; return -1; }
    return fgetxattr(fd, key, value, n, pos, flags);
}
extern "C" int inject_setattr(int fd, const char *key, const void *value, size_t n,
                                uint32_t pos, int flags) {
    if (reject_marker) { errno = ENOSPC; return -1; }
    return fsetxattr(fd, key, value, n, pos, flags);
}
struct { bool need_save; } crawl_state;
struct { package *save; } you;
enum { MSGCH_ERROR };
void mprf(int, const char*, ...) { ++warnings; }
#ifdef REVIVAL_IOS
''' + cleanup + r'''
struct Blocked : std::exception {};
void game_ended(game_exit why, const string&) {
    assert(why == game_exit::abort);
    throw Blocked();
}
struct ext_fail_exception : std::runtime_error {
    using std::runtime_error::runtime_error;
};
void fail(const char *msg, ...) { throw ext_fail_exception(msg); }
static bool CrawlIsCrashing = false;
struct player {
    package *save = nullptr;
    ~player();
};
#define ASSERT assert
''' + dispose + r'''
#undef ASSERT
static void end(int code, bool print_error, const char *, const char *why) {
    assert(code == 1 && !print_error && strstr(why, "Lua"));
    CrawlIsCrashing = true;
}
struct {
    bool reject;
    string error = "simulated dungeon failure";
    bool callfn(const char *fn, const char *signature, string *out) {
        assert(!strcmp(fn, "dgn_save_data") && !strcmp(signature, "u"));
        *out += reject ? "pre" : "new-two";
        return !reject;
    }
} dlua;
static void save_dungeon(string &th) {
''' + decision + r'''
}
void sysfail(const char*, ...) { throw std::runtime_error("system failure"); }
void corrupted(const char*, ...) { throw std::runtime_error("corrupted package"); }
// Two synthetic records, no game serialization or player data.
static int barrier_count, stop_at;
int fdatasync(int fd) {
    const int result = fsync(fd);
    if (result == 0 && stop_at && ++barrier_count == stop_at)
        _exit(70 + stop_at); // controlled process exit, not a power failure
    return result;
}
int open_u(const char *s, int flags, mode_t mode) {
    assert(!strcmp(s, name));
    return open(s, flags, mode);
}
int unlink_u(const char *s) {
    assert(!strcmp(s, name));
    ++attempts;
    if (reject) {
        errno = reject;
        if (reject == EINTR) reject = 0;
        return -1;
    }
    return unlink(s);
}
bool lock_file(int fd, bool write, bool) {
    struct flock lock{};
    lock.l_type = write ? F_WRLCK : F_RDLCK;
    lock.l_whence = SEEK_SET;
    return fcntl(fd, F_SETLK, &lock) == 0;
}
static void verify(package& p) {
    vector<char> bytes;
    chunk_reader reader(&p, "sentinel");
    reader.read_all(bytes);
    assert(bytes.size() == sizeof(data) && !memcmp(bytes.data(), data, sizeof(data)));
}
static void blocked(bool rw, bool empty = false) {
    try { package p(name, rw, empty); }
    catch (const Blocked&) { return; }
    throw std::runtime_error("finished checkpoint reopened");
}
static void replace_record(package &p, const char *key, const string &bytes) {
    chunk_writer out(&p, key);
    out.write(bytes.data(), bytes.size());
}

static string retrieve_record(package &p, const char *key) {
    vector<char> bytes;
    chunk_reader in(&p, key);
    in.read_all(bytes);
    return string(bytes.begin(), bytes.end());
}

static int check_publication(const string &mode) {
    if (mode == "seed") {
        assert(access(name, F_OK) != 0 && errno == ENOENT);
        package p(name, true, true);
        replace_record(p, "one", "old-one");
        replace_record(p, "two", "old-two");
        p.commit();
        return 0;
    }
    if (mode == "inspect") {
        package p(name, false);
        assert(p.list_chunks().size() == 2);
        auto one = retrieve_record(p, "one"), two = retrieve_record(p, "two");
        assert(one.find('\0') == string::npos && two.find('\0') == string::npos);
        printf("%s %s\n", one.c_str(), two.c_str());
        return 0;
    }
    if (mode == "dungeon-error" || mode == "dungeon-ok") {
        player owner;
        owner.save = new package(name, true);
        dlua.reject = mode == "dungeon-error";
        try {
            replace_record(*owner.save, "one", "new-one");
            // tag_write constructs the tag in memory before writing its body.
            // The outer writer has already emitted the save version.
            chunk_writer writer(owner.save, "two");
            writer.write("v", 1);
            string th;
            save_dungeon(th);
            writer.write(th.data(), th.size());
        }
''' + handler + r'''
        if (!CrawlIsCrashing) {
            owner.save->commit();
            delete owner.save;
            owner.save = nullptr;
        }
        return CrawlIsCrashing ? 73 : 0;
    }
    package p(name, true);
    assert(retrieve_record(p, "one") == "old-one");
    assert(retrieve_record(p, "two") == "old-two");
    replace_record(p, "one", "new-one");
    if (mode == "explicit" || mode == "before-header" || mode == "after-header") {
        replace_record(p, "two", "new-two");
        stop_at = mode == "before-header" ? 1 : mode == "after-header" ? 2 : 0;
        p.commit();
        _exit(0); // do not rely on the package destructor for this control
    }
    struct FixtureFailure {};
    try {
        chunk_writer out(&p, "two");
        out.write("pre", 3);
        throw FixtureFailure{};
    }
    catch (const FixtureFailure &) {
        assert(retrieve_record(p, "two") == "pre");
        if (mode == "abort") p.abort();
        else if (mode == "kill") {
            puts("ready");
            fflush(stdout);
            for (;;) pause();
        }
        else if (mode == "later-commit") p.commit();
        else assert(mode == "ordinary-close");
    }
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    const string mode = argv[1];
    if (mode.compare(0, 4, "pub-") == 0) return check_publication(mode.substr(4));
    if (mode == "create") {
        assert(access(name, F_OK) != 0 && errno == ENOENT);
        package p(name, true, true);
        { chunk_writer writer(&p, "sentinel"); writer.write(data, sizeof(data)); }
        p.commit();
        return 0;
    }
    if (mode == "read") {
        package p(name, false);
        verify(p);
        return 0;
    }
    if (mode == "read-error") {
        reject_read = true;
        for (int i = 0; i < 3; ++i) {
            try { package file(name, i != 0, i == 2); }
            catch (const std::runtime_error& e) {
                assert(!strcmp(e.what(), "system failure"));
                continue;
            }
            throw std::runtime_error("metadata read failure was ignored");
        }
        return 0;
    }
    if (mode == "blocked") {
        blocked(false); // startup listing
        blocked(true);  // explicit restore
        blocked(true, true); // no silent truncation or marker inheritance
        return 0;
    }
    if (mode == "temp") {
        package p;
        assert(p.retire_finished_save());
        p.unlink();
        assert(!attempts);
        return 0;
    }
    if (mode == "readonly") {
        package p(name, false);
        assert(!p.retire_finished_save() && !attempts);
        verify(p);
        return 0;
    }
    if (mode == "double" || mode == "cleanup") {
        crawl_state.need_save = true;
        retire_finished_game();
        delete_files();
        assert(!crawl_state.need_save && !warnings);
        you.save = new package(name, true);
        crawl_state.need_save = true;
        reject_marker = mode == "double";
        if (reject_marker) reject = EACCES;
        retire_finished_game();
        assert(!crawl_state.need_save && warnings == int(reject_marker));
        verify(*you.save);
        errno = 0;
        assert(you.save->retire_finished_save() == !reject_marker);
        if (reject_marker) assert(errno == EACCES);
        delete_files();
        assert(!you.save && warnings == int(reject_marker) && attempts == 1);
        if (reject_marker) blocked(false);
        return 0;
    }
    package p(name, true);
    verify(p);
    if (mode == "replaced") {
        assert(rename(name, "Original.cs") == 0);
        int replacement = open(name, O_CREAT | O_EXCL | O_WRONLY, 0600);
        assert(replacement >= 0 && write(replacement, "other", 5) == 5);
        close(replacement);
    }
    if (mode == "hardlink") assert(link(name, "Alias.cs") == 0);
    if (mode == "unlinked") assert(unlink(name) == 0);
    if (mode == "interrupt") reject = EINTR;
    if (mode == "denied") reject = EACCES;
    if (mode == "full") reject = ENOSPC;
    bool ok = p.retire_finished_save();
    verify(p); // postmortem still owns a readable package
    if (mode == "replaced" || mode == "hardlink") {
        assert(!ok && !attempts);
        assert(!p.retire_finished_save() && errno == ESTALE);
        if (mode == "hardlink") blocked(false);
        p.unlink();
        assert(!attempts);
        return 0;
    }
    if (!ok) { perror("retirement"); return 2; }
    if (mode == "unlinked") assert(!attempts);
    if (mode == "interrupt") assert(attempts == 2);
    if (mode == "late-cleanup") {
        assert(access(name, F_OK) != 0);
        int replacement = open(name, O_CREAT | O_EXCL | O_WRONLY, 0600);
        assert(replacement >= 0 && write(replacement, "other", 5) == 5);
        close(replacement);
        p.unlink();
        p.unlink();
        assert(attempts == 1);
        return 0;
    }
    // Simulate process loss at the first message pause. No cleanup/destructors.
    _exit(0);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-terminal-") as td:
    root = Path(td)
    source = root / "check.cpp"
    source.write_text(driver)
    exe = root / "check"
    subprocess.run(["clang++", "-std=c++14", "-DREVIVAL_IOS=1", "-Dfsetxattr=inject_setattr",
                    "-Dfgetxattr=inject_getattr", "-I", str(game),
                    "-I", str(game / "contrib/lua/src"), "-I", str(game / "contrib/pcre"),
                    str(source), str(game / "package.cc"), "-lz", "-o", str(exe)], check=True)
    def run(mode):
        subprocess.run([str(exe), mode], cwd=root, timeout=10, check=True)

    path = root / "EndFixture.cs"
    # Every check starts with a new committed pair and reads through a
    # different OS process. Unpublished bytes need not vanish from the file.
    def publication(mode, status=0):
        result = subprocess.run([str(exe), "pub-" + mode], cwd=root, timeout=10,
                                stdout=subprocess.PIPE, text=True)
        if result.returncode != status and mode == "dungeon-error":
            raise AssertionError(("unexpected return from dungeon error", result.returncode,
                                  "published records", publication("inspect")))
        assert result.returncode == status, (mode, result.returncode, status)
        return result.stdout.strip()

    def stop_after_failure():
        # Signal only this fresh child after its writer has unwound and the
        # package is still open. Never select a process by name or external PID.
        with subprocess.Popen([str(exe), "pub-kill"], cwd=root, stdout=subprocess.PIPE,
                              text=True) as child:
            try:
                assert select.select([child.stdout], [], [], 5)[0], "no child handshake"
                assert child.stdout.readline() == "ready\n"
                child.kill()
                assert child.wait(timeout=5) == -signal.SIGKILL
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)

    for mode, code, expected in (
        ("dungeon-ok", 0, "new-one vnew-two"),
        ("dungeon-error", 73, "old-one old-two"),
        ("abort", 0, "old-one old-two"),
        ("kill", 0, "old-one old-two"),
        ("ordinary-close", 0, "new-one pre"),
        ("later-commit", 0, "new-one pre"),
        ("before-header", 71, "old-one old-two"),
        ("after-header", 72, "new-one new-two"),
        ("explicit", 0, "new-one new-two"),
    ):
        publication("seed")
        assert publication("inspect") == "old-one old-two"
        if mode == "kill":
            stop_after_failure()
        else:
            publication(mode, code)
        pair = publication("inspect")
        assert pair == expected, (mode, expected, pair)
        print("PASS publication", mode, pair)
        path.unlink()

    run("create")
    run("read")
    snapshot = path.read_bytes()
    digest = hashlib.sha256(snapshot).digest()
    path.unlink()
    path.write_bytes(snapshot)
    assert hashlib.sha256(path.read_bytes()).digest() == digest
    run("read")
    run("temp")
    run("readonly")
    run("read-error")
    assert path.read_bytes() == snapshot
    for scenario in ("normal", "cleanup", "double", "interrupt", "unlinked", "late-cleanup",
                     "replaced", "hardlink", "denied", "full"):
        if not path.exists():
            path.write_bytes(snapshot)
        run("read")
        run(scenario)
        if scenario == "double":
            # No disk change was possible. Only the current process can block it.
            assert path.read_bytes() == snapshot
            run("read")
        elif scenario in ("denied", "full"):
            run("blocked")  # a new process must still reject the marked file
            assert path.read_bytes() == snapshot
        elif scenario in ("replaced", "late-cleanup"):
            assert path.read_bytes() == b"other"
            if scenario == "replaced":
                assert (root / "Original.cs").read_bytes() == snapshot
        elif scenario == "hardlink":
            assert path.read_bytes() == (root / "Alias.cs").read_bytes() == snapshot
        else:
            assert not path.exists(), f"{scenario}: checkpoint survived process exit"
            if scenario == "normal":
                run("create")  # same name after a successful terminal departure
                run("read")
        print("PASS", scenario)
        if path.exists():
            path.unlink()
