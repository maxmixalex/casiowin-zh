// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/runtime.hpp"

namespace csw::ui {
struct PlanSummary {
    std::uint32_t changed_bytes{};
    unsigned erase_count{};
};

[[nodiscard]] constexpr PlanSummary summarize(const RuntimePlan& plan) {
    PlanSummary summary;
    for (const auto& sector : plan.sectors) {
        summary.changed_bytes += sector.changed;
        summary.erase_count += static_cast<unsigned>(sector.erase);
    }
    return summary;
}

void home(bool virtual_only);
enum class CheckStage { files, simulation, recheck };
void checking(CheckStage stage);
void confirm(Mode mode, bool virtual_only, PlanSummary summary);
void checked(Mode mode, PlanSummary summary);
void progress(Mode mode, unsigned completed);
void verifying(Mode mode);
void finished(Mode mode, bool success);
void rejected(Error error);
void unsupported();
void unarmed();
void hardware_rejected();
} // namespace csw::ui
