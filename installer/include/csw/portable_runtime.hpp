// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/portable.hpp"

namespace csw::portable {
// An execution session with no retained file handles. These checks establish
// transaction consistency only, never physical-device or NOR admission.
enum class Stage { preparing, writing, verifying };
struct PageExecutor {
    void* context{};
    // Return only in read-array mode; Error::ok means the requested page and,
    // on the last page, the complete sector have been read back successfully.
    Error (*write)(void*, const SectorSource&, std::uint32_t){};
    void (*progress)(void*, Stage, std::uint32_t, std::uint32_t){};
};

class Session {
  public:
    Session() = default;
    Session(const Session&) = delete;
    Session& operator=(const Session&) = delete;
    void cancel();
    [[nodiscard]] Error prepare(Reader raw, Reader descriptor, Reader archive, Reader language,
                                Reader menu, std::span<std::uint8_t> workspace);
    [[nodiscard]] const MappedPlan& mapping() const {
        return plan_;
    }
    // A single attempt, after confirmation. All reads use the live raw view;
    // no filesystem/OS-world callbacks are permitted during this call.
    [[nodiscard]] Error execute(Reader raw, PageExecutor executor);

  private:
    MappedPlan plan_{};
    // The device owns Session in static RAM. Keep the bounded parser there,
    // not nested inside the OS-world callback's limited SH stack. The
    // borrowed file reader is explicitly released before prepare returns.
    Transaction scratch_{};
    Digest boot_{}, os_{}, storage_{}, target_{};
    bool ready_{};
};
} // namespace csw::portable
