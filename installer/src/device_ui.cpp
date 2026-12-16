// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include "csw/ram_worker.hpp"
#include "csw/portable.hpp"
#include "ui_glyphs.hpp"
#include "ui_strings.hpp"
#include "ui_latin.hpp"

#include <gint/display.h>

#include <algorithm>
#include <array>
#ifdef CSW_UI_LAYOUT_TEST
#include <cstdlib>
#endif
#include <iterator>
#include <string_view>

namespace csw::ui {
namespace {
constexpr int screen_width = 128;
constexpr int footer_y = 56;
static_assert(ram::sector_size == 65536);

int width(std::u32string_view value) {
    int result = 0;
    for (const auto ch : value) {
        result += ch == U' ' ? 4 : ch < 128 ? 6 : 8;
    }
    return result;
}

// Native-size 7x7 Chinese and 5x7 Latin glyphs; no doubled text.
void text(int x, int y, std::u32string_view value, color_t color = C_BLACK) {
#ifdef CSW_UI_LAYOUT_TEST
    if (x < 0 || x + width(value) > screen_width || y < 0 || y + 7 > 64) {
        std::abort();
    }
#endif
    for (const auto ch : value) {
        if (ch == U' ') {
            x += 4;
            continue;
        }
        const auto n = ch < 128 ? 6 : 8;
        if (x < 0 || x + n > screen_width || y < 0 || y + 7 > 64) {
            return;
        }
        if (ch < 128) {
            const auto* it = std::find_if(std::begin(latin), std::end(latin),
                                          [ch](const auto& g) { return g.character == ch; });
            if (it != std::end(latin)) {
                for (int row = 0; row < 7; ++row) {
                    for (int col = 0; col < 5; ++col) {
                        if ((it->rows[static_cast<std::size_t>(row)] & (16u >> col)) != 0) {
                            dpixel(x + col, y + row, color);
                        }
                    }
                }
            } else {
#ifdef CSW_UI_LAYOUT_TEST
                std::abort();
#endif
                drect(x, y, x + 4, y + 6, color);
            }
        } else {
            const auto it = std::find_if(glyphs.begin(), glyphs.end(),
                                         [ch](const auto& g) { return g.character == ch; });
            if (it == glyphs.end()) {
#ifdef CSW_UI_LAYOUT_TEST
                std::abort();
#endif
                drect(x, y, x + 6, y + 6, color);
            } else {
                for (int row = 0; row < 7; ++row) {
                    for (int col = 0; col < 7; ++col) {
                        if ((it->rows[static_cast<std::size_t>(row)] & (0x80u >> col)) != 0) {
                            dpixel(x + col, y + row, color);
                        }
                    }
                }
            }
        }
        x += n;
    }
}

void centered(int y, std::u32string_view value, color_t color = C_BLACK) {
    text((screen_width - width(value) + 1) / 2, y, value, color);
}

void right(int y, std::u32string_view value) {
    text(124 - width(value), y, value);
}

void divider(int y) {
    drect(4, y, 123, y, C_BLACK);
}

void outline(int x, int y, int w, int h) {
    drect(x + 1, y, x + w - 2, y, C_BLACK);
    drect(x + 1, y + h - 1, x + w - 2, y + h - 1, C_BLACK);
    drect(x, y + 1, x, y + h - 2, C_BLACK);
    drect(x + w - 1, y + 1, x + w - 1, y + h - 2, C_BLACK);
}

// Status icons, rather than enlarged text, establish the visual hierarchy.
void checkmark(int x, int y, color_t color) {
    constexpr std::array<int, 7> rows{2, 3, 4, 3, 2, 1, 0};
    for (int i = 0; i < 7; ++i) {
        dpixel(x + i, y + rows[static_cast<std::size_t>(i)], color);
    }
}

void bold_check(int x, int y) {
    // Original compact 16x13 check silhouette, with a heavier rising stroke.
    constexpr std::array<std::uint16_t, 13> mask{0x0003, 0x0007, 0x000f, 0x001e, 0x003c,
                                                 0xc078, 0xe0f0, 0xf1e0, 0x7fc0, 0x3f80,
                                                 0x1f00, 0x0e00, 0x0400};
    for (int row = 0; row < 13; ++row) {
        for (int col = 0; col < 16; ++col) {
            if ((mask[static_cast<std::size_t>(row)] & (0x8000u >> col)) != 0) {
                dpixel(x + col, y + row, C_BLACK);
            }
        }
    }
}

void brand() {
    drect(4, 4, 19, 19, C_BLACK);
    text(9, 9, labels_zh::middle, C_WHITE);
}

// Filled/checkmarked = finished, outlined with dot = active, empty = pending.
void step(int cx, int y, unsigned state) {
    outline(cx - 4, y, 9, 9);
    if (state == 2) {
        drect(cx - 3, y + 1, cx + 3, y + 7, C_BLACK);
        checkmark(cx - 3, y + 2, C_WHITE);
    } else if (state == 1) {
        drect(cx - 1, y + 3, cx + 1, y + 5, C_BLACK);
    }
}

void phase(unsigned active) {
    constexpr std::array<int, 3> centers{16, 64, 112};
    constexpr std::array<std::u32string_view, 3> labels{labels_zh::check, labels_zh::write,
                                                        labels_zh::verify};
    for (unsigned i = 0; i < centers.size(); ++i) {
        const int x = centers[i];
        if (i + 1 < centers.size()) {
            if (i < active) {
                drect(x + 5, 18, centers[i + 1] - 5, 18, C_BLACK);
            } else {
                for (int dot = x + 6; dot < centers[i + 1] - 4; dot += 3) {
                    dpixel(dot, 18, C_BLACK);
                }
            }
        }
        step(x, 14, i < active ? 2u : i == active ? 1u : 0u);
        text(x - width(labels[i]) / 2, 25, labels[i]);
    }
}

void warning(int x, int y) {
    // A 15x13 pictogram, shared only by warning/error panels.
    for (int row = 0; row < 13; ++row) {
        const int half = row * 7 / 12;
        drect(x + 7 - half, y + row, x + 7 + half, y + row, C_BLACK);
    }
    drect(x + 7, y + 4, x + 7, y + 8, C_WHITE);
    dpixel(x + 7, y + 10, C_WHITE);
}

// This band is a passive instruction, never a softkey or a restart action.
void instruction(std::u32string_view value) {
    drect(0, 54, 127, 63, C_BLACK);
    centered(56, value, C_WHITE);
}

void error_title(std::u32string_view title) {
    warning(5, 4);
    text(25, 7, title);
    drect(5, 20, 122, 20, C_BLACK);
}

// Stock CASIOWIN menu slots: x=2+21*n, 19 pixels wide, y=56..63.
void key(unsigned index, std::u32string_view value) {
    const int x = static_cast<int>(index * 21u) + 2;
    constexpr int w = 19;
    drect(x, footer_y, x + w - 1, 63, C_BLACK);
    text(x + (w - width(value) + 1) / 2, footer_y + 1, value, C_WHITE);
}

void status_icon(int x, int y, bool compatible) {
    if (compatible) {
        checkmark(x, y + 1, C_BLACK);
    } else {
        for (int i = 0; i < 7; ++i) {
            dpixel(x + i, y + i, C_BLACK);
            dpixel(x + 6 - i, y + i, C_BLACK);
        }
    }
}

void status_field(int y, std::u32string_view label, std::u32string_view value, bool compatible) {
    text(4, y, label);
    text(112 - width(value), y, value);
    status_icon(117, y, compatible);
}

void magnifier() {
    // Two-pixel stroke, drawn at native LCD resolution.
    for (int y = -10; y <= 10; ++y) {
        for (int x = -10; x <= 10; ++x) {
            const int radius = x * x + y * y;
            if (radius >= 72 && radius <= 108) {
                dpixel(61 + x, 19 + y, C_BLACK);
            }
        }
    }
    for (int i = 0; i < 9; ++i) {
        drect(68 + i, 26 + i, 70 + i, 28 + i, C_BLACK);
    }
}

void failure_title() {
    error_title(labels_zh::check_failed);
}

std::u32string_view action(Mode mode) {
    return mode == Mode::stock ? labels_zh::installing : labels_zh::removing;
}

// Retain the original 120-pixel bar, including the exact five-sector raster.
// For large plans group progress into at most 12 visible cells rather than
// draw unreadable one-pixel segments. Counters always use the real total.
constexpr unsigned bar_width = 120;
constexpr unsigned max_segments = 12;
unsigned segments(unsigned sectors) {
    return std::min(sectors, max_segments);
}
unsigned bar_columns(unsigned sectors) {
    const auto cells = segments(sectors);
    return cells == 0 ? 0 : bar_width - 6u * cells;
}
void progress_bar(unsigned sectors, unsigned written, unsigned hashed) {
    const auto cells = segments(sectors);
    unsigned position = 0;
    for (unsigned i = 0; i < cells; ++i) {
        const auto begin = i * bar_width / cells;
        const auto end = (i + 1) * bar_width / cells;
        const auto w = end - begin - 2;
        const int x = 4 + static_cast<int>(begin);
        outline(x, 45, static_cast<int>(w), 8);
        for (unsigned col = 0; col < w - 4; ++col, ++position) {
            for (int y = 47; y <= 50; ++y) {
                if (position < hashed ||
                    (position < written && (static_cast<unsigned>(y) + col) % 2u == 0)) {
                    dpixel(x + 2 + static_cast<int>(col), y, C_BLACK);
                }
            }
        }
    }
}

std::uint32_t write_bytes(unsigned sector, unsigned pages, unsigned sectors) {
    return std::min(std::min(sector, sectors) * ram::page_count +
                        std::min<unsigned>(pages, ram::page_count),
                    sectors * ram::page_count) *
           ram::page_size;
}

void counter(std::uint32_t value, std::uint32_t total, std::u32string_view unit) {
    std::array<char32_t, 24> buffer{};
    auto pos = buffer.size() - unit.size();
    std::copy(unit.begin(), unit.end(), buffer.begin() + static_cast<std::ptrdiff_t>(pos));
    const auto digits = [&](std::uint32_t number) {
        do {
            buffer[--pos] = U'0' + number % 10u;
            number /= 10u;
        } while (number != 0);
    };
    digits(total);
    buffer[--pos] = U'/';
    digits(value);
    right(36, {buffer.data() + pos, buffer.size() - pos});
}

} // namespace

void home(bool virtual_only, Mode mode, bool sh3, bool hardware_supported, OsVersion version,
          bool restart_required, bool settings_available) {
    dclear(C_WHITE);
    brand();
    text(26, 4, labels_zh::family);
    text(26, 14, labels_zh::title);
    if (virtual_only) {
        // Preserve the simulation-only distinction without crowding the title.
        right(4, labels_zh::simulation);
    }
    divider(23);
    // Known endpoint hashes establish the exact version even if a read-only
    // query failed; unknown endpoints may report a version but are not admitted.
    if (!version.valid && mode != Mode::unknown && settings_available) {
        version = {0x02, 0x05, 0x0201, true};
    }
    std::array<char32_t, 10> number{};
    const auto digit = [&version](unsigned value) {
        if (value > 9) {
            version.valid = false;
        }
        return U'0' + value;
    };
    number = {digit(version.major >> 4u),
              digit(version.major & 15u),
              U'.',
              digit(version.minor >> 4u),
              digit(version.minor & 15u),
              U'.',
              digit(version.release >> 12u),
              digit((version.release >> 8u) & 15u),
              digit((version.release >> 4u) & 15u),
              digit(version.release & 15u)};
    status_field(26, labels_zh::os,
                 version.valid ? std::u32string_view(number.data(), number.size())
                               : labels_zh::unknown,
                 mode != Mode::unknown);
    status_field(35, labels_zh::cpu, sh3 ? labels_zh::sh3 : labels_zh::sh4a, hardware_supported);
    const auto status = restart_required          ? labels_zh::restart_needed
                        : mode == Mode::stock     ? labels_zh::stock
                        : mode == Mode::localized ? labels_zh::localized
                                                  : labels_zh::unknown;
    text(4, 44, labels_zh::status);
    text(112 - width(status), 44, status);
    if (restart_required) {
        outline(117, 44, 7, 7);
        drect(120, 45, 120, 47, C_BLACK);
        dpixel(120, 49, C_BLACK);
    } else if (mode == Mode::stock) {
        outline(117, 44, 7, 7);
    } else {
        status_icon(117, 44, mode == Mode::localized);
    }
    if (restart_required) {
        instruction(labels_zh::restart);
    } else {
        if (hardware_supported && mode != Mode::unknown) {
            key(0, mode == Mode::stock ? labels_zh::install : labels_zh::uninstall);
            if (settings_available) {
                key(1, labels_zh::settings);
            }
        }
        key(5, labels_zh::help);
    }
    dupdate();
}

void checking(unsigned frame) {
    dclear(C_WHITE);
    magnifier();
    constexpr std::u32string_view label = labels_zh::checking;
    // Keep the text anchor fixed while the ellipsis advances.
    text((screen_width - width(label) + 1) / 2, 44, label.substr(0, 3u + frame % 4u));
    dupdate();
}

void checked(Mode mode, bool quick) {
    dclear(C_WHITE);
    bold_check(5, 4);
    text(25, 7, quick ? labels_zh::ready : labels_zh::checked);
    divider(20);
    centered(28, mode == Mode::stock ? labels_zh::install_prompt : labels_zh::uninstall_prompt);
    centered(40, labels_zh::power_warning);
    key(0, labels_zh::confirm);
    key(5, labels_zh::cancel);
    dupdate();
}

void backup_progress(Mode mode, BackupStage stage, std::uint32_t done, std::uint32_t total) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(0);
    const auto label = stage == BackupStage::system    ? labels_zh::verify_system
                       : stage == BackupStage::measure ? labels_zh::prepare_backup
                       : stage == BackupStage::write   ? labels_zh::backup_running
                                                       : labels_zh::verify_backup;
    text(4, 36, label);
    done = std::min(done, total);
    // Keep exact byte counts for small files; all scan totals are page-aligned.
    if (total < 1000000)
        counter(done, total, labels_zh::bytes);
    else
        counter(done / 1024u, total / 1024u, labels_zh::kib);
    const auto columns = total == 0 ? 0u : done * bar_columns(1) / total;
    progress_bar(1, columns,
                 stage == BackupStage::verify || stage == BackupStage::system ? columns : 0);
    centered(56, labels_zh::power_warning);
    dupdate();
}

void progress(Mode mode, unsigned sector, unsigned completed_pages, bool preparing,
              unsigned sectors) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(1);
    text(4, 36, labels_zh::writing);
    const auto count = std::min<unsigned>(sectors, portable::max_sectors);
    const auto bytes = write_bytes(sector, completed_pages, count);
    const auto total = count * ram::sector_size;
    if (preparing) {
        right(36, labels_zh::preparing);
    } else if (total < 1000000) {
        counter(bytes, total, labels_zh::bytes);
    } else {
        // Every reported write boundary is a 4 KiB page. The conversion is
        // exact and keeps the label clear even at the largest supported plan.
        counter(bytes / 1024u, total / 1024u, labels_zh::kib);
    }
    progress_bar(count, total == 0 ? 0 : bytes * bar_columns(count) / total, 0);
    centered(56, labels_zh::power_warning);
    dupdate();
}

void verifying(Mode mode, std::uint32_t hashed_bytes, unsigned sectors) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(2);
    text(4, 36, labels_zh::verifying);
    const auto bytes = std::min(hashed_bytes, profile::os_size);
    const auto count = std::min<unsigned>(sectors, portable::max_sectors);
    const auto columns = bar_columns(count);
    counter(bytes / 1024u, profile::os_size / 1024u, labels_zh::kib);
    progress_bar(count, columns, bytes * columns / profile::os_size);
    centered(56, labels_zh::power_warning);
    dupdate();
}

void finished(Mode mode, bool success) {
    dclear(C_WHITE);
    if (success) {
        bold_check(56, 5);
        centered(24, mode == Mode::stock ? labels_zh::installed : labels_zh::removed);
        centered(34, labels_zh::verified);
        if (mode == Mode::stock) {
            centered(45, labels_zh::choose_chinese);
        }
        instruction(labels_zh::restart);
    } else {
        error_title(labels_zh::stopped);
        centered(28, labels_zh::incomplete);
        centered(40, labels_zh::save_backup);
        instruction(labels_zh::power_warning);
    }
    dupdate();
}

namespace {
std::u32string_view language_name(Language language) {
    switch (language) {
    case Language::english:
        return labels_zh::english;
    case Language::chinese:
        return labels_zh::chinese;
    case Language::other:
        return labels_zh::other;
    default:
        return labels_zh::unknown;
    }
}

// Wrap text by glyph advance at compile time. Keep ASCII tokens together
// when they fit, and avoid beginning a line with Chinese closing punctuation.
struct HelpDocument {
    std::array<std::u32string_view, 64> lines{};
    unsigned count{};
};

constexpr int help_width = 120;
constexpr int advance(char32_t ch) {
    return ch == U' ' ? 4 : ch < 128 ? 6 : 8;
}

constexpr bool ascii_token(char32_t ch) {
    return ch < 128 && ch != U' ';
}

constexpr bool closing(char32_t ch) {
    return ch == U'。' || ch == U'，' || ch == U'、' || ch == U'！' || ch == U'？';
}

template <std::size_t N>
consteval HelpDocument wrap_help(const std::array<std::u32string_view, N>& paragraphs) {
    HelpDocument result;
    for (auto paragraph : paragraphs) {
        while (!paragraph.empty()) {
            unsigned count = 0;
            int used = 0;
            while (count < paragraph.size() && used + advance(paragraph[count]) <= help_width) {
                used += advance(paragraph[count++]);
            }
            if (count < paragraph.size() && count != 0) {
                if (ascii_token(paragraph[count - 1]) && ascii_token(paragraph[count])) {
                    auto split = count;
                    while (split != 0 && ascii_token(paragraph[split - 1])) {
                        --split;
                    }
                    if (split != 0) {
                        count = split;
                    }
                } else if (closing(paragraph[count]) && count > 1) {
                    --count;
                }
            }
            auto line = paragraph.substr(0, count);
            while (!line.empty() && line.back() == U' ') {
                line.remove_suffix(1);
            }
            result.lines[result.count++] = line;
            paragraph.remove_prefix(count);
            while (!paragraph.empty() && paragraph.front() == U' ') {
                paragraph.remove_prefix(1);
            }
        }
    }
    return result;
}

constexpr auto message_help = wrap_help(std::array<std::u32string_view, 6>{
    labels_zh::message_summary,
    labels_zh::message_contents,
    labels_zh::message_file,
    labels_zh::message_setup,
    labels_zh::message_only,
    labels_zh::message_missing,
});
constexpr auto menu_help = wrap_help(std::array<std::u32string_view, 6>{
    labels_zh::menu_summary,
    labels_zh::menu_file,
    labels_zh::menu_setup,
    labels_zh::menu_independent,
    labels_zh::menu_symbols,
    labels_zh::menu_restore,
});
constexpr auto patch_help = wrap_help(std::array<std::u32string_view, 6>{
    labels_zh::patch_summary,
    labels_zh::patch_protection,
    labels_zh::patch_preflight,
    labels_zh::patch_readback,
    labels_zh::patch_progress,
    labels_zh::patch_verification,
});
constexpr auto usage_help = wrap_help(std::array<std::u32string_view, 8>{
    labels_zh::guide_backup,
    labels_zh::guide_confirm,
    labels_zh::guide_restart,
    labels_zh::guide_settings,
    labels_zh::guide_uninstall,
    labels_zh::guide_cleanup,
    labels_zh::guide_recovery,
    labels_zh::guide_failure,
});

constexpr auto portable_usage_help = wrap_help(std::array<std::u32string_view, 8>{
    labels_zh::portable_backup,
    labels_zh::portable_files,
    labels_zh::guide_confirm,
    labels_zh::guide_restart,
    labels_zh::native_languages,
    labels_zh::guide_uninstall,
    labels_zh::guide_recovery,
    labels_zh::guide_failure,
});

constexpr auto compressed_usage_help = wrap_help(std::array<std::u32string_view, 12>{
    labels_zh::portable_backup,
    labels_zh::compressed_files,
    labels_zh::compressed_backup,
    labels_zh::compressed_space,
    labels_zh::compressed_warning,
    labels_zh::compressed_cleanup,
    labels_zh::keep_backup,
    labels_zh::keep_language,
    labels_zh::restore_files,
    labels_zh::restore_english,
    labels_zh::uninstall_cleanup,
    labels_zh::guide_failure,
});
std::span<const std::u32string_view> help_lines(unsigned topic, bool portable, bool compressed) {
    switch (topic) {
    case 0:
        return std::span(message_help.lines).first(message_help.count);
    case 1:
        return std::span(menu_help.lines).first(menu_help.count);
    case 2:
        return std::span(patch_help.lines).first(patch_help.count);
    default:
        if (compressed)
            return std::span(compressed_usage_help.lines).first(compressed_usage_help.count);
        return portable ? std::span(portable_usage_help.lines).first(portable_usage_help.count)
                        : std::span(usage_help.lines).first(usage_help.count);
    }
}
} // namespace

void settings(Mode mode, const Languages& languages, unsigned selected, bool failed) {
    dclear(C_WHITE);
    text(4, 4, labels_zh::language_settings);
    divider(15);
    selected = std::min(selected, 1u);
    constexpr std::array<std::u32string_view, 2> labels{labels_zh::messages, labels_zh::menus};
    for (unsigned i = 0; i < labels.size(); ++i) {
        const int y = 21 + static_cast<int>(i) * 14;
        const bool focus = i == selected;
        const auto color = focus ? C_WHITE : C_BLACK;
        if (focus) {
            drect(4, y - 2, 123, y + 9, C_BLACK);
        }
        text(8, y, labels[i], color);
        const auto value = language_name(languages.rows[i].current);
        text(120 - width(value), y, value, color);
    }
    if (failed) {
        centered(46, labels_zh::switch_failed);
    }
    if (mode == Mode::localized && languages.rows[selected].chinese_available) {
        key(0, labels_zh::zh);
    }
    if (languages.rows[selected].english_available) {
        key(1, labels_zh::en);
    }
    key(5, labels_zh::back);
    dupdate();
}

unsigned help_line_count(unsigned topic, bool portable, bool compressed) {
    return static_cast<unsigned>(
        help_lines(std::min(topic, help_topics - 1), portable, compressed).size());
}

void help(unsigned topic, unsigned offset, bool portable, bool compressed) {
    dclear(C_WHITE);
    topic = std::min(topic, help_topics - 1);
    text(4, 4, labels_zh::help_title);
    constexpr std::array<std::u32string_view, help_topics> titles{
        labels_zh::messages, labels_zh::menus, labels_zh::firmware_patch, labels_zh::guide};
    constexpr std::array<std::u32string_view, help_topics> tabs{
        labels_zh::message_tab, labels_zh::menu_tab, labels_zh::patch_tab, labels_zh::usage_tab};
    right(4, titles[topic]);
    divider(12);
    const auto lines = help_lines(topic, portable, compressed);
    const auto max_offset = lines.size() > help_visible_lines
                                ? static_cast<unsigned>(lines.size()) - help_visible_lines
                                : 0u;
    offset = std::min(offset, max_offset);
    for (unsigned i = 0; i < help_visible_lines && offset + i < lines.size(); ++i) {
        text(4, 14 + static_cast<int>(i) * 8, lines[offset + i]);
    }
    // A narrow track and thumb communicate that UP/DOWN scroll the document.
    constexpr int track = 39;
    const auto thumb = std::min(track, static_cast<int>(help_visible_lines * track / lines.size()));
    const auto top = max_offset == 0 ? 14
                                     : 14 + static_cast<int>(offset) * (track - thumb) /
                                                static_cast<int>(max_offset);
    for (int y = 14; y < 14 + track; y += 2) {
        dpixel(126, y, C_BLACK);
    }
    drect(125, top, 127, top + thumb - 1, C_BLACK);
    for (unsigned i = 0; i < help_topics; ++i) {
        key(i, tabs[i]);
    }
    key(5, labels_zh::back);
    dupdate();
}

void rejected(Error error, bool compressed) {
    dclear(C_WHITE);
    failure_title();
    switch (error) {
    case Error::firmware:
        centered(28, labels_zh::system_mismatch);
        centered(40, labels_zh::missing_patch);
        break;
    case Error::resource:
        centered(24, labels_zh::language_mismatch);
        centered(34, labels_zh::g1l);
        centered(44, labels_zh::g1n);
        break;
    case Error::io:
        centered(28, compressed ? labels_zh::io_error : labels_zh::read_error);
        centered(40, labels_zh::check_storage);
        break;
    case Error::source:
        centered(28, labels_zh::backup_mismatch);
        centered(40, compressed ? labels_zh::backup_name : labels_zh::page_name);
        break;
    default:
        centered(28, labels_zh::backup_failed);
        centered(40, compressed ? labels_zh::backup_name : labels_zh::page_name);
        break;
    }
    key(5, labels_zh::back);
    dupdate();
}

void unsupported() {
    dclear(C_WHITE);
    failure_title();
    centered(28, labels_zh::unsupported);
    centered(40, labels_zh::model_mismatch);
    key(5, labels_zh::back);
    dupdate();
}

void unarmed() {
    dclear(C_WHITE);
    failure_title();
    centered(28, labels_zh::disabled);
    centered(40, labels_zh::virtual_only);
    key(5, labels_zh::back);
    dupdate();
}

void hardware_rejected() {
    dclear(C_WHITE);
    failure_title();
    centered(28, labels_zh::hardware_failed);
    centered(40, labels_zh::chip_error);
    key(5, labels_zh::back);
    dupdate();
}
} // namespace csw::ui
