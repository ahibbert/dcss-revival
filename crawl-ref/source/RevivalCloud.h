// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <array>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <map>
#include <stdio.h>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace revival_cloud {

enum class status { merged, pending_download, conflict, unsafe_entry, scan_failed, copy_failed };
enum class copy_status { copied, conflict, failed };

struct result {
	status state = status::merged;
	unsigned uploaded = 0;
	unsigned downloaded = 0;
	std::vector<std::string> pending_downloads;
	std::string detail;
};

struct entry {
	struct stat metadata {};
	bool placeholder = false;
};

class fd_owner {
public:
	explicit fd_owner(int fd = -1) : fd_(fd) {}
	~fd_owner() { if(fd_ >= 0) ::close(fd_); }
	fd_owner(const fd_owner&) = delete;
	fd_owner& operator=(const fd_owner&) = delete;
	fd_owner(fd_owner&& other) noexcept : fd_(other.fd_) { other.fd_ = -1; }
	fd_owner& operator=(fd_owner&& other) noexcept { if(this != &other) { if(fd_ >= 0) ::close(fd_); fd_ = other.fd_; other.fd_ = -1; } return *this; }
	int get() const { return fd_; }
	int release() { const int result = fd_; fd_ = -1; return result; }
private:
	int fd_;
};

inline bool same_mtime(const struct stat& a, const struct stat& b)
{
	return a.st_mtimespec.tv_sec == b.st_mtimespec.tv_sec && a.st_mtimespec.tv_nsec == b.st_mtimespec.tv_nsec;
}

inline bool same_ctime(const struct stat& a, const struct stat& b)
{
	return a.st_ctimespec.tv_sec == b.st_ctimespec.tv_sec && a.st_ctimespec.tv_nsec == b.st_ctimespec.tv_nsec;
}

inline bool internal_name(const std::string& name)
{
	return name.find(".revival-tmp") != std::string::npos || name.rfind(".revival-stage-", 0) == 0;
}

inline bool valid_save_name(const std::string& name)
{
	if(name.empty() || name == "." || name == ".." || name.front() == '.' || name.back() == '.' || name.size() > 255 || name.find("..") != std::string::npos || internal_name(name)) return false;
	for(unsigned char c : name) if(c < 0x20 || c == 0x7f || c == '/' || c == '\\' || c == ':') return false;
	return true;
}

inline bool scan(const std::string& path, bool cloud, std::map<std::string, entry>& entries, status& failure, std::string& detail)
{
	fd_owner root(::open(path.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW));
	if(root.get() < 0) { failure = status::scan_failed; detail = std::strerror(errno); return false; }
	DIR* raw = ::fdopendir(root.get());
	if(!raw) { failure = status::scan_failed; detail = std::strerror(errno); return false; }
	root.release(); // fdopendir now owns the descriptor.
	struct dir_owner { DIR* p; ~dir_owner() { if(p) ::closedir(p); } } dir{raw};
	errno = 0;
	while(dirent* item = ::readdir(dir.p)) {
		std::string name(item->d_name);
		if(name == "." || name == "..") { errno = 0; continue; }
		struct stat metadata {};
		if(::fstatat(::dirfd(dir.p), name.c_str(), &metadata, AT_SYMLINK_NOFOLLOW) != 0) {
			failure = status::scan_failed; detail = std::strerror(errno); return false;
		}
		const bool placeholder = cloud && name.size() > 8 && name.front() == '.' && name.compare(name.size() - 7, 7, ".icloud") == 0;
		if(placeholder) name = name.substr(1, name.size() - 8);
		// DCSS adaptation (differs from the Wesnoth original): DCSS keeps
		// regenerable cache subdirectories (db/, des/) inside its saves
		// directory. Those are device-local derived data, not saves, so
		// directories are skipped on both sides instead of failing the
		// whole merge as unsafe entries.
		if(S_ISDIR(metadata.st_mode)) { errno = 0; continue; }
		if(!valid_save_name(name) || S_ISLNK(metadata.st_mode) || !S_ISREG(metadata.st_mode)) {
			failure = status::unsafe_entry; detail = std::string(item->d_name); return false;
		}
		if(entries.count(name)) { failure = status::unsafe_entry; detail = "duplicate save entry: " + name; return false; }
		entries.emplace(name, entry{metadata, placeholder});
		errno = 0;
	}
	if(errno) { failure = status::scan_failed; detail = std::strerror(errno); return false; }
	return true;
}

inline bool same_bytes(const std::string& left, const std::string& right)
{
	fd_owner a(::open(left.c_str(), O_RDONLY | O_NOFOLLOW));
	fd_owner b(::open(right.c_str(), O_RDONLY | O_NOFOLLOW));
	if(a.get() < 0 || b.get() < 0) return false;
	std::array<char, 65536> x {}, y {};
	for(;;) {
		const ssize_t nx = ::read(a.get(), x.data(), x.size());
		const ssize_t ny = ::read(b.get(), y.data(), y.size());
		if(nx < 0 || ny < 0 || nx != ny || (nx && std::memcmp(x.data(), y.data(), static_cast<size_t>(nx)))) return false;
		if(nx == 0) return true;
	}
}

template<typename Flush = int (*)(int)>
inline copy_status copy_new(const std::string& from, const std::string& to,
	const struct stat& expected, std::string& detail, Flush flush = ::fsync);
inline bool destination_exists(const std::string& directory, const std::string& name, bool& exists, std::string& detail);

inline bool content_fingerprint(const std::string& path, std::string& output)
{
	fd_owner file(::open(path.c_str(), O_RDONLY | O_NOFOLLOW));
	if(file.get() < 0) return false;
	uint64_t hash = 14695981039346656037ull;
	std::array<unsigned char, 16384> buffer{};
	for(;;) {
		const ssize_t count = ::read(file.get(), buffer.data(), buffer.size());
		if(count < 0) { if(errno == EINTR) continue; return false; }
		if(count == 0) break;
		for(ssize_t i = 0; i < count; ++i) { hash ^= buffer[static_cast<size_t>(i)]; hash *= 1099511628211ull; }
	}
	static constexpr char digits[] = "0123456789abcdef";
	output.resize(16);
	for(int i = 15; i >= 0; --i) { output[static_cast<size_t>(i)] = digits[hash & 0xf]; hash >>= 4; }
	return true;
}

inline std::string conflict_name(const std::string& name, const std::string& fingerprint, unsigned suffix = 0)
{
	const size_t dot = name.find_last_of('.');
	const size_t split = dot == std::string::npos || dot == 0 ? name.size() : dot;
	std::string result = name.substr(0, split) + " (iCloud conflict " + fingerprint;
	if(suffix) result += "-" + std::to_string(suffix);
	result += ")" + name.substr(split);
	if(result.size() > 255) {
		const size_t ext_size = name.size() - split;
		std::string tag = " (iCloud conflict " + fingerprint;
		if(suffix) tag += "-" + std::to_string(suffix);
		tag += ")";
		if(ext_size + tag.size() >= 255) return tag.substr(1, 255);
		result = name.substr(0, 255 - ext_size - tag.size()) + tag + name.substr(split);
	}
	return result;
}

inline copy_status copy_conflict_version(const std::string& source_dir, const std::string& target_dir,
		const std::string& original_name, const struct stat& source_metadata, std::string& copied_name, std::string& detail)
{
	std::string fingerprint;
	if(!content_fingerprint(source_dir + "/" + original_name, fingerprint)) { detail = "cannot fingerprint divergent save: " + original_name; return copy_status::failed; }
	for(unsigned suffix = 0; suffix < 1000; ++suffix) {
		const std::string candidate = conflict_name(original_name, fingerprint, suffix);
		bool exists = false;
		if(!destination_exists(target_dir, candidate, exists, detail)) return copy_status::failed;
		if(exists) {
			if(same_bytes(source_dir + "/" + original_name, target_dir + "/" + candidate)) { copied_name = candidate; return copy_status::conflict; }
			continue;
		}
		const copy_status result = copy_new(source_dir + "/" + original_name, target_dir + "/" + candidate, source_metadata, detail);
		if(result == copy_status::copied) copied_name = candidate;
		if(result == copy_status::conflict) continue;
		return result;
	}
	detail = "unable to allocate conflict copy name for " + original_name;
	return copy_status::failed;
}

inline bool same_source(const struct stat& current, const struct stat& original)
{
	return S_ISREG(current.st_mode) && current.st_dev == original.st_dev
		&& current.st_ino == original.st_ino && current.st_size == original.st_size
		&& same_mtime(current, original) && same_ctime(current, original);
}

// A file may be replaced while its bytes are being flushed. Keep both descriptors
// open until publication and use the directory entry only while we still own it.
template<typename Flush>
inline copy_status copy_new(const std::string& from, const std::string& to,
	const struct stat& expected, std::string& detail, Flush flush)
{
	fd_owner source(::open(from.c_str(), O_RDONLY | O_NOFOLLOW));
	if(source.get() < 0) { detail = std::strerror(errno); return copy_status::failed; }
	struct stat before {};
	if(::fstat(source.get(), &before) != 0) { detail = std::strerror(errno); return copy_status::failed; }
	if(!same_source(before, expected)) {
		detail = "source changed before copy"; return copy_status::failed;
	}

	const size_t slash = to.find_last_of('/');
	const std::string parent = slash == std::string::npos ? "." : to.substr(0, slash);
	const std::string basename = slash == std::string::npos ? to : to.substr(slash + 1);
	fd_owner destination(::open(parent.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW));
	if(destination.get() < 0) { detail = std::strerror(errno); return copy_status::failed; }
	struct stat existing {};
	if(::fstatat(destination.get(), basename.c_str(), &existing, AT_SYMLINK_NOFOLLOW) == 0) {
		detail = "destination already exists: " + basename; return copy_status::conflict;
	}
	if(errno != ENOENT) { detail = std::strerror(errno); return copy_status::failed; }

	std::string stage;
	fd_owner staged;
	for(unsigned attempt = 0; attempt < 64; ++attempt) {
		stage = ".revival-stage-" + std::to_string(::getpid()) + "-" + std::to_string(attempt);
		const int fd = ::openat(destination.get(), stage.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
		if(fd >= 0) { staged = fd_owner(fd); break; }
		if(errno != EEXIST) { detail = std::strerror(errno); return copy_status::failed; }
	}
	if(staged.get() < 0) { detail = "could not allocate a unique stage file"; return copy_status::failed; }

	bool copied = true;
	std::array<char, 65536> buffer {};
	for(;;) {
		const ssize_t count = ::read(source.get(), buffer.data(), buffer.size());
		if(count < 0) { detail = std::strerror(errno); copied = false; break; }
		if(count == 0) break;
		ssize_t offset = 0;
		while(offset < count) {
			const ssize_t written = ::write(staged.get(), buffer.data() + offset, static_cast<size_t>(count - offset));
			if(written <= 0) { detail = written < 0 ? std::strerror(errno) : "zero-length stage write"; copied = false; break; }
			offset += written;
		}
		if(!copied) break;
	}
	const struct timespec times[2] = {before.st_atimespec, before.st_mtimespec};
	struct stat prepared {};
	if(copied && (::fchmod(staged.get(), 0600) != 0 || ::futimens(staged.get(), times) != 0
			|| ::fstat(staged.get(), &prepared) != 0 || flush(staged.get()) != 0)) {
		detail = std::strerror(errno);
		copied = false;
	}

	struct stat current {};
	if(copied && (::lstat(from.c_str(), &current) != 0 || !same_source(current, before))) {
		detail = "source changed while copying";
		copied = false;
	}

	const auto owns_stage = [&]() {
		struct stat open_file {}, named_file {};
		return ::fstat(staged.get(), &open_file) == 0
			&& ::fstatat(destination.get(), stage.c_str(), &named_file, AT_SYMLINK_NOFOLLOW) == 0
			&& named_file.st_dev == open_file.st_dev && named_file.st_ino == open_file.st_ino;
	};
	// A provider may update the same inode in place during the flush.
	if(!owns_stage() || (prepared.st_ino != 0 && (::fstat(staged.get(), &current) != 0
			|| !same_source(current, prepared)))) {
		detail = "stage changed while copying";
		return copy_status::failed;
	}
	if(!copied) {
		::unlinkat(destination.get(), stage.c_str(), 0);
		return copy_status::failed;
	}
	if(::renameatx_np(destination.get(), stage.c_str(), destination.get(), basename.c_str(), RENAME_EXCL) != 0) {
		const int error = errno;
		if(owns_stage()) ::unlinkat(destination.get(), stage.c_str(), 0);
		detail = error == EEXIST ? "destination appeared before publication: " + basename : std::strerror(error);
		return error == EEXIST ? copy_status::conflict : copy_status::failed;
	}
	return copy_status::copied;
}

inline bool destination_exists(const std::string& directory, const std::string& name, bool& exists, std::string& detail)
{
	fd_owner root(::open(directory.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW));
	if(root.get() < 0) { detail = std::strerror(errno); return false; }
	struct stat metadata {};
	if(::fstatat(root.get(), name.c_str(), &metadata, AT_SYMLINK_NOFOLLOW) == 0) { exists = true; return true; }
	if(errno == ENOENT) { exists = false; return true; }
	detail = std::strerror(errno);
	return false;
}

inline result merge_save_directories(const std::string& local, const std::string& cloud)
{
	result outcome;
	std::map<std::string, entry> local_entries, cloud_entries;
	if(!scan(local, false, local_entries, outcome.state, outcome.detail) || !scan(cloud, true, cloud_entries, outcome.state, outcome.detail)) return outcome;

	for(const auto& cloud_item : cloud_entries) {
		if(cloud_item.second.placeholder) outcome.pending_downloads.push_back(cloud_item.first);
	}
	if(!outcome.pending_downloads.empty()) { outcome.state = status::pending_download; return outcome; }
	std::vector<std::string> conflicts;
	for(const auto& local_item : local_entries) {
		const auto cloud_item = cloud_entries.find(local_item.first);
		if(cloud_item != cloud_entries.end() && !cloud_item->second.placeholder &&
			!same_bytes(local + "/" + local_item.first, cloud + "/" + local_item.first)) {
			std::string local_copy, cloud_copy, detail;
			const copy_status keep_cloud = copy_conflict_version(cloud, local, local_item.first, cloud_item->second.metadata, local_copy, detail);
			if(keep_cloud == copy_status::failed) { outcome.state = status::copy_failed; outcome.detail = detail; return outcome; }
			if(keep_cloud == copy_status::copied) ++outcome.downloaded;
			const copy_status keep_local = copy_conflict_version(local, cloud, local_item.first, local_item.second.metadata, cloud_copy, detail);
			if(keep_local == copy_status::failed) { outcome.state = status::copy_failed; outcome.detail = detail; return outcome; }
			if(keep_local == copy_status::copied) ++outcome.uploaded;
			conflicts.push_back(local_item.first + " => " + local_copy + " / " + cloud_copy);
		}
	}
	for(const auto& item : cloud_entries) {
		if(item.second.placeholder || local_entries.count(item.first)) continue;
		bool exists = false;
		if(!destination_exists(local, item.first, exists, outcome.detail)) { outcome.state = status::scan_failed; return outcome; }
		if(exists) { outcome.state = status::conflict; outcome.detail = item.first; return outcome; }
	}
	for(const auto& item : local_entries) {
		if(cloud_entries.count(item.first)) continue;
		bool exists = false;
		if(!destination_exists(cloud, item.first, exists, outcome.detail)) { outcome.state = status::scan_failed; return outcome; }
		if(exists) { outcome.state = status::conflict; outcome.detail = item.first; return outcome; }
	}

	for(const auto& item : cloud_entries) {
		if(item.second.placeholder || local_entries.count(item.first)) continue;
		std::string detail;
		const copy_status copied = copy_new(cloud + "/" + item.first, local + "/" + item.first, item.second.metadata, detail);
		if(copied != copy_status::copied) { outcome.state = copied == copy_status::conflict ? status::conflict : status::copy_failed; outcome.detail = detail; return outcome; }
		++outcome.downloaded;
	}
	for(const auto& item : local_entries) {
		if(cloud_entries.count(item.first)) continue;
		std::string detail;
		const copy_status copied = copy_new(local + "/" + item.first, cloud + "/" + item.first, item.second.metadata, detail);
		if(copied != copy_status::copied) { outcome.state = copied == copy_status::conflict ? status::conflict : status::copy_failed; outcome.detail = detail; return outcome; }
		++outcome.uploaded;
	}
	if(!conflicts.empty()) {
		outcome.state = status::conflict;
		for(const auto& conflict : conflicts) { if(!outcome.detail.empty()) outcome.detail += "; "; outcome.detail += conflict; }
	}
	return outcome;
}
} // namespace revival_cloud
