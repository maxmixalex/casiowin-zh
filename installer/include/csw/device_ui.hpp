// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/installer.hpp"

namespace csw::ui {
void home(bool virtual_only);
enum class CheckStage { files, simulation, recheck };
void checking(CheckStage stage);
void confirm(Mode mode, bool virtual_only);
void checked(Mode mode);
void progress(Mode mode, unsigned completed);
void verifying(Mode mode);
void finished(Mode mode, bool success);
void rejected(Error error);
void unsupported();
void unarmed();
void hardware_rejected();
} // namespace csw::ui
