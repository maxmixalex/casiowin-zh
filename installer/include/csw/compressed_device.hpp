// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "csw/installer.hpp"
#if !defined(CSW_COMPRESSED_VIRTUAL) || !defined(CSW_VIRTUAL_SDK_TEST) ||                          \
    defined(CSW_DEVICE_INSTALLER)
#error Compressed manager is virtual-only
#endif
namespace csw::compressed_device {
// The product's existing key/confirmation loop controls all calls here.
Mode inspect(bool& settings_available);
Error prepare();
Mode source();
Error execute();
void cancel();
bool started();
} // namespace csw::compressed_device
