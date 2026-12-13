// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/split_plan.hpp"

namespace csw::compression {
// Storage spans are direct immutable mapped views, not BFile handles. The
// callback may erase/program only the requested page/sector and MUST return
// with the NOR in array mode. The decoder always runs outside busy intervals.
struct MappedFile {
    std::uint32_t base{};
    std::span<const std::uint8_t> bytes{};
};
struct SplitExecutor {
    void* context{};
    Error (*page)(void*, std::uint32_t sector, std::uint32_t index, bool erase,
                  std::span<const std::uint8_t, page_bytes> data){};
    // Called only after independent readback, and during final OS hashing.
    void (*progress)(void*, bool verifying, std::uint32_t done, std::uint32_t total){};
};
// Normal projection already proves the live OS is byte-identical to an
// authenticated endpoint. Only explicit recovery (possibly damaged OS) needs
// a separate live OS digest for the stale-plan guard.
constexpr std::uint32_t preparation_scan_bytes(bool recovery = false) {
    return profile::rom_size + (recovery ? profile::os_size : 0u);
}
// Experimental shared host/virtual session. Explicit recovery may rebuild
// either endpoint after interruption; no authorization or physical writer.
class SplitSession {
  public:
    void cancel();
    [[nodiscard]] Error prepare(Reader raw, Reader descriptor, MappedFile stock, MappedFile forward,
                                Reader language, Reader menu, ProjectionWorkspace& work,
                                Mode target = Mode::unknown, bool recovery = false,
                                WorkProgress progress = {});
    [[nodiscard]] Error execute(Reader raw, MappedFile stock, MappedFile forward,
                                ProjectionWorkspace& work, SplitExecutor executor);
    [[nodiscard]] Mode source() const {
        return ready_ ? source_ : Mode::unknown;
    }
    [[nodiscard]] Mode target() const {
        return ready_ ? target_ : Mode::unknown;
    }

    [[nodiscard]] std::uint32_t count() const {
        return ready_ ? plan_.count() : 0;
    }

  private:
    SplitPlan plan_{};
    Digest boot_{}, os_{}, storage_{};
    std::uint32_t stock_base_{}, stock_size_{}, forward_base_{}, forward_size_{};
    Mode source_{Mode::unknown}, target_{Mode::unknown};
    bool ready_{};
};
} // namespace csw::compression
