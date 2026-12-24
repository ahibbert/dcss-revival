#ifndef REVIVAL_RESOURCES_H
#define REVIVAL_RESOURCES_H

// Small POSIX-only bootstrap shared by SDL_main and the scratch test. It
// validates the immutable bundled crawldata and creates only the writable
// player directory. It never copies, removes, or rewrites player data.
#include <cerrno>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <string>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

namespace revival_resources_detail {

inline bool fail(char *error, size_t cap, const char *message)
{
    if (error && cap)
        std::snprintf(error, cap, "%s: %s", message, std::strerror(errno));
    return false;
}

inline bool fail_text(char *error, size_t cap, const char *message)
{
    if (error && cap)
        std::snprintf(error, cap, "%s", message);
    return false;
}

inline bool readable_file(const std::string &path)
{
    struct stat st;
    if (lstat(path.c_str(), &st) != 0 || !S_ISREG(st.st_mode) || st.st_size == 0)
        return false;
    int fd = open(path.c_str(), O_RDONLY | O_NOFOLLOW);
    if (fd < 0)
        return false;
    close(fd);
    return true;
}

inline bool directory(const std::string &path)
{
    struct stat st;
    return lstat(path.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}

inline bool validate_bundle(const char *root, char *error, size_t cap)
{
    if (!root || !*root)
        return fail_text(error, cap, "empty resource root");
    const std::string base(root);
    if (!directory(base))
        return fail_text(error, cap, "resource root missing or is not a real directory");
    const char *dirs[] = {"dat", "dat/clua", "dat/database", "dat/defaults",
                          "dat/des", "dat/descript", "dat/dlua", "dat/tiles",
                          "settings", "docs"};
    for (size_t i = 0; i < sizeof(dirs) / sizeof(dirs[0]); ++i)
        if (!directory(base + "/" + dirs[i]))
            return fail_text(error, cap, "resource bundle is missing a required directory");
    const char *files[] = {"dat/dlua/loadmaps.lua", "dat/tiles/DejaVuSans.ttf",
                           "dat/tiles/DejaVuSansMono.ttf", "docs/CREDITS.txt", "init.txt"};
    for (size_t i = 0; i < sizeof(files) / sizeof(files[0]); ++i)
        if (!readable_file(base + "/" + files[i]))
            return fail_text(error, cap, "required bundled file is missing, empty or unreadable");
    return true;
}

} // namespace revival_resources_detail

// Returns 0 on success, -1 on error. `documents_root` must be the existing
// app Documents directory. The only permitted mutation is mkdirat of its
// StoneSoupRevival child; existing regular files and directories there are
// left untouched. `test_failpoint` is for scratch tests only: "before-create"
// or "after-create" deterministically exercises an error boundary.
inline int RevivalPreparePlayerDirectory(const char *resource_root,
                                         const char *documents_root,
                                         char *error, size_t error_capacity,
                                         const char *test_failpoint = nullptr)
{
    using namespace revival_resources_detail;
    if (error && error_capacity)
        error[0] = '\0';
    if (!validate_bundle(resource_root, error, error_capacity))
        return -1;
    if (!documents_root || !*documents_root)
    {
        fail_text(error, error_capacity, "empty Documents root");
        return -1;
    }
    int parent = open(documents_root, O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (parent < 0)
    {
        fail(error, error_capacity, "cannot safely open Documents root");
        return -1;
    }
#ifdef REVIVAL_RESOURCES_TESTING
    if (test_failpoint && !std::strcmp(test_failpoint, "before-create"))
    {
        close(parent);
        errno = EIO;
        fail(error, error_capacity, "injected pre-create failure");
        return -1;
    }
#else
    (void)test_failpoint;
#endif
    if (mkdirat(parent, "StoneSoupRevival", 0700) != 0 && errno != EEXIST)
    {
        fail(error, error_capacity, "cannot create player directory");
        close(parent);
        return -1;
    }
    int player = openat(parent, "StoneSoupRevival",
                        O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (player < 0)
    {
        fail(error, error_capacity, "player path is not a safe directory");
        close(parent);
        return -1;
    }
    // Check known writable entry points before handing the directory to
    // Crawl. Leave any conflicts in place for recovery. These checks cover
    // startup, not concurrent replacement or arbitrary nested engine paths.
    struct Child { const char *name; bool directory; };
    const Child children[] = {
        {"saves", true}, {"morgue", true}, {"macro.txt", false},
        {"revival-controls.log", false}, {"revival-layout.log", false}
    };
    for (const auto &child : children)
    {
        struct stat st;
        int rc = fstatat(player, child.name, &st, AT_SYMLINK_NOFOLLOW);
        if (rc != 0 && errno == ENOENT)
            continue;
        if (rc != 0 || !(child.directory ? S_ISDIR(st.st_mode) : S_ISREG(st.st_mode)))
        {
            close(player);
            close(parent);
            fail_text(error, error_capacity, "unsafe or inaccessible player data path");
            return -1;
        }
    }
    close(player);
    close(parent);
#ifdef REVIVAL_RESOURCES_TESTING
    if (test_failpoint && !std::strcmp(test_failpoint, "after-create"))
    {
        errno = EIO;
        fail(error, error_capacity, "injected post-create interruption");
        return -1;
    }
#endif
    return 0;
}

#endif
