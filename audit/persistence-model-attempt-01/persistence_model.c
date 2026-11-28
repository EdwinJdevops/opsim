#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

/* Test-only Linux x86-64 shadow persistence model. Never preload globally.
 * Only queue.sqlite and queue.sqlite-journal in one fresh directory are modeled.
 * A successful file sync snapshots bytes. A directory sync snapshots names.
 * Recovery is performed by the parent from those shadows, never the live files.
 * Each successful mutation/sync is one indivisible model transition.
 */
static pthread_mutex_t model_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned long sequence;
static const char *names[] = {"queue.sqlite", "queue.sqlite-journal"};

static void fail(void) { _exit(120); }
static void path_join(char *out, const char *root, const char *name) {
    int n = snprintf(out, PATH_MAX, "%s/%s", root, name);
    if (n < 0 || n >= PATH_MAX) fail();
}
static void put_all(int fd, const void *bytes, size_t count) {
    const char *p = bytes;
    while (count) {
        ssize_t n = syscall(SYS_write, fd, p, count);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) fail();
        p += n; count -= (size_t)n;
    }
}
static int open_output(const char *path, int append) {
    int fd = (int)syscall(SYS_openat, AT_FDCWD, path,
        O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW | (append ? O_APPEND : O_TRUNC), 0600);
    if (fd < 0) fail();
    return fd;
}
static int tracked_path(const char *path) {
    const char *root = getenv("OPSIM_PERSIST_LIVE");
    if (!root || root[0] != '/') return -1;
    if (!strcmp(root, path)) return 2;
    char full[PATH_MAX];
    for (int i = 0; i < 2; i++) {
        path_join(full, root, names[i]);
        if (!strcmp(full, path)) return i;
    }
    return -1;
}
static int tracked_fd(int fd) {
    char link[64], path[PATH_MAX];
    int n = snprintf(link, sizeof link, "/proc/self/fd/%d", fd);
    if (n < 0 || (size_t)n >= sizeof link) return -1;
    ssize_t k = readlink(link, path, sizeof path - 1);
    if (k < 0) return -1;
    path[k] = 0;
    return tracked_path(path);
}
static int armed(void) {
    const char *p = getenv("OPSIM_PERSIST_ARM");
    return p && access(p, F_OK) == 0;
}
static void snapshot_file(int source, int index) {
    const char *shadow = getenv("OPSIM_PERSIST_SHADOW");
    if (!shadow) fail();
    char dest[PATH_MAX]; path_join(dest, shadow, names[index]);
    struct stat st;
    if (fstat(source, &st) || !S_ISREG(st.st_mode) || st.st_size > 16 * 1024 * 1024) fail();
    int out = open_output(dest, 0);
    char buf[65536]; off_t offset = 0;
    while (offset < st.st_size) {
        ssize_t n = syscall(SYS_pread64, source, buf, sizeof buf, offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) fail();
        put_all(out, buf, (size_t)n); offset += n;
    }
    if (syscall(SYS_close, out)) fail();
}
static void snapshot_names(void) {
    const char *live = getenv("OPSIM_PERSIST_LIVE");
    const char *shadow = getenv("OPSIM_PERSIST_SHADOW");
    if (!live || !shadow) fail();
    char path[PATH_MAX]; path_join(path, shadow, "names");
    int out = open_output(path, 0);
    for (int i = 0; i < 2; i++) {
        path_join(path, live, names[i]);
        struct stat st;
        if (lstat(path, &st) == 0) {
            if (!S_ISREG(st.st_mode)) fail();
            put_all(out, names[i], strlen(names[i])); put_all(out, "\n", 1);
        } else if (errno != ENOENT) fail();
    }
    if (syscall(SYS_close, out)) fail();
}
static void event(const char *op, int index, long amount, long offset) {
    const char *audit = getenv("OPSIM_PERSIST_AUDIT");
    const char *cut = getenv("OPSIM_PERSIST_CUT");
    if (!audit) fail();
    sequence++;
    char line[512];
    int n = snprintf(line, sizeof line,
        "{\"seq\":%lu,\"op\":\"%s\",\"file\":\"%s\",\"amount\":%ld,\"offset\":%ld}\n",
        sequence, op, index == 2 ? "." : names[index], amount, offset);
    if (n < 0 || (size_t)n >= sizeof line) fail();
    int fd = open_output(audit, 1); put_all(fd, line, (size_t)n);
    if (syscall(SYS_close, fd)) fail();
    if (cut && sequence == strtoul(cut, NULL, 10)) {
        const char *marker = getenv("OPSIM_PERSIST_REACHED");
        if (!marker) fail();
        fd = open_output(marker, 0); put_all(fd, line, (size_t)n);
        if (syscall(SYS_close, fd)) fail();
        raise(SIGSTOP); /* Parent must kill this owned process; never resume. */
        fail();
    }
}
static void mutation(const char *op, int fd, long amount, long offset) {
    int saved = errno, index = tracked_fd(fd);
    if (index >= 0 && armed()) {
        pthread_mutex_lock(&model_lock);
        event(op, index, amount, offset);
        pthread_mutex_unlock(&model_lock);
    }
    errno = saved;
}
ssize_t pwrite64(int fd, const void *buf, size_t count, off64_t offset) {
    ssize_t n = syscall(SYS_pwrite64, fd, buf, count, offset);
    if (n >= 0) mutation("pwrite", fd, n, offset);
    return n;
}
ssize_t pwrite(int fd, const void *buf, size_t count, off_t offset) {
    return pwrite64(fd, buf, count, offset);
}
ssize_t write(int fd, const void *buf, size_t count) {
    off_t offset = lseek(fd, 0, SEEK_CUR);
    ssize_t n = syscall(SYS_write, fd, buf, count);
    if (n >= 0) mutation("write", fd, n, offset);
    return n;
}
int ftruncate64(int fd, off64_t size) {
    int n = (int)syscall(SYS_ftruncate, fd, size);
    if (!n) mutation("truncate", fd, size, 0);
    return n;
}
int ftruncate(int fd, off_t size) { return ftruncate64(fd, size); }
static int synchronize(int fd, int data_only) {
    int n = (int)syscall(data_only ? SYS_fdatasync : SYS_fsync, fd);
    int saved = errno, index = tracked_fd(fd);
    if (!n && index >= 0 && armed()) {
        pthread_mutex_lock(&model_lock);
        if (index == 2) snapshot_names(); else snapshot_file(fd, index);
        event(index == 2 ? "directory_sync" : "file_sync", index, 0, 0);
        pthread_mutex_unlock(&model_lock);
    }
    errno = saved;
    return n;
}
int fsync(int fd) { return synchronize(fd, 0); }
int fdatasync(int fd) { return synchronize(fd, 1); }
int unlinkat(int dirfd, const char *path, int flags) {
    char resolved[PATH_MAX];
    int index = -1;
    if (path[0] == '/') index = tracked_path(path);
    else {
        char base[PATH_MAX]; ssize_t n;
        if (dirfd == AT_FDCWD) {
            if (getcwd(base, sizeof base)) { path_join(resolved, base, path); index = tracked_path(resolved); }
        } else {
            char link[64]; snprintf(link, sizeof link, "/proc/self/fd/%d", dirfd);
            n = readlink(link, base, sizeof base - 1);
            if (n >= 0) { base[n] = 0; path_join(resolved, base, path); index = tracked_path(resolved); }
        }
    }
    int n = (int)syscall(SYS_unlinkat, dirfd, path, flags), saved = errno;
    if (!n && index >= 0 && armed()) {
        pthread_mutex_lock(&model_lock); event("unlink", index, 0, 0);
        pthread_mutex_unlock(&model_lock);
    }
    errno = saved; return n;
}
int unlink(const char *path) { return unlinkat(AT_FDCWD, path, 0); }
