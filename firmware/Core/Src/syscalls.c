/* The rig never uses stdio; these stubs only keep newlib's reentrancy
 * wrappers from linking the noisy nosys versions. */
#include <errno.h>

int _close(int fd) { (void)fd; errno = EBADF; return -1; }
int _lseek(int fd, int off, int dir) { (void)fd; (void)off; (void)dir; errno = ESPIPE; return -1; }
int _read(int fd, char *p, int n) { (void)fd; (void)p; (void)n; errno = EBADF; return -1; }
int _write(int fd, const char *p, int n) { (void)fd; (void)p; (void)n; errno = EBADF; return -1; }
