/* Host-side helper so Python ctypes can allocate ctrl_t. */
#include <stddef.h>
#include "controllers.h"

size_t ctrl_sizeof(void) { return sizeof(ctrl_t); }
