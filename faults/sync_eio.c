#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

/* Test-only Linux interposer. It is never installed or loaded globally. */
static int (*next_fsync)(int);
static int (*next_fdatasync)(int);
static pthread_once_t symbols_once = PTHREAD_ONCE_INIT;

static void resolve_symbols(void) {
    next_fsync = (int (*)(int))dlsym(RTLD_NEXT, "fsync");
    next_fdatasync = (int (*)(int))dlsym(RTLD_NEXT, "fdatasync");
}

static int inject_for_fd(int fd, const char *operation) {
    const char *root = getenv("OPSIM_SYNC_ROOT");
    const char *armed = getenv("OPSIM_SYNC_ARMED");
    const char *audit = getenv("OPSIM_SYNC_AUDIT");
    const char *mode = getenv("OPSIM_SYNC_MODE");
    if (!root || !armed || !audit || root[0] != '/' || access(armed, F_OK) != 0)
        return 0;
    char descriptor[64], path[PATH_MAX];
    int n = snprintf(descriptor, sizeof descriptor, "/proc/self/fd/%d", fd);
    if (n <= 0 || (size_t)n >= sizeof descriptor)
        return 0;
    ssize_t length = readlink(descriptor, path, sizeof path - 1);
    if (length < 0)
        return 0;
    path[length] = '\0';
    size_t root_length = strlen(root);
    int directory = mode && strcmp(mode, "directory") == 0;
    int scoped = directory ? strcmp(path, root) == 0 :
        ((size_t)length > root_length && strncmp(path, root, root_length) == 0 && path[root_length] == '/');
    if (!scoped)
        return 0;
    int log_fd = open(audit, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
    if (log_fd >= 0) {
        char line[PATH_MAX + 100];
        int count = snprintf(line, sizeof line, "%s fd=%d path=%s errno=EIO\n", operation, fd, path);
        if (count > 0 && (size_t)count < sizeof line)
            (void)syscall(SYS_write, log_fd, line, (size_t)count);
        (void)syscall(SYS_close, log_fd);
    }
    return 1;
}

int fsync(int fd) {
    pthread_once(&symbols_once, resolve_symbols);
    if (inject_for_fd(fd, "fsync")) {
        errno = EIO;
        return -1;
    }
    if (!next_fsync) {
        errno = ENOSYS;
        return -1;
    }
    return next_fsync(fd);
}

int fdatasync(int fd) {
    pthread_once(&symbols_once, resolve_symbols);
    if (inject_for_fd(fd, "fdatasync")) {
        errno = EIO;
        return -1;
    }
    if (!next_fdatasync) {
        errno = ENOSYS;
        return -1;
    }
    return next_fdatasync(fd);
}
