/* Host-side helper so Python ctypes can allocate ctrl_t and boost_t. */
#include <stddef.h>
#include "boost.h"
#include "controllers.h"

size_t ctrl_sizeof(void) { return sizeof(ctrl_t); }
size_t boost_sizeof(void) { return sizeof(boost_t); }
