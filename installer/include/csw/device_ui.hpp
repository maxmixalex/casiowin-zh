// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/runtime.hpp"

namespace csw::ui {
// A verified firmware digest determines OS compatibility and patch state;
// architecture and device admission are independent checks.
struct OsVersion {
    std::uint8_t major{};
    std::uint8_t minor{};
    std::uint16_t release{};
    bool valid{};
};
void home(bool virtual_only, Mode mode, bool sh3, bool hardware_supported, OsVersion version,
          bool restart_required = false, bool settings_available = true);
// Advance the ellipsis only from the ordinary UI context, never an ISR or OS world.
void checking(unsigned frame);
void checked(Mode mode, bool quick = false);
enum class BackupStage { system, measure, write, verify };
void backup_progress(Mode mode, BackupStage stage, std::uint32_t done, std::uint32_t total);
// completed_pages is measured in pages actually read back successfully.
void progress(Mode mode, unsigned sector, unsigned completed_pages, bool preparing = false,
              unsigned sectors = static_cast<unsigned>(profile::install_order.size()));
void verifying(Mode mode, std::uint32_t hashed_bytes,
               unsigned sectors = static_cast<unsigned>(profile::install_order.size()));
enum class Language { unknown, english, chinese, other };
struct LanguageRow {
    Language current{Language::unknown};
    bool english_available{};
    bool chinese_available{};
};
struct Languages {
    std::array<LanguageRow, 2> rows{};
};
void settings(Mode mode, const Languages& languages, unsigned selected, bool failed = false);
inline constexpr unsigned help_topics = 4;
inline constexpr unsigned help_visible_lines = 5;
[[nodiscard]] unsigned help_line_count(unsigned topic, bool portable = false,
                                       bool compressed = false);
void help(unsigned topic, unsigned offset = 0, bool portable = false, bool compressed = false);
void finished(Mode mode, bool success);
void rejected(Error error, bool compressed = false);
void unsupported();
void unarmed();
void hardware_rejected();
} // namespace csw::ui
