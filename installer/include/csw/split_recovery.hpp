// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/page_codec.hpp"
#include <array>

namespace csw::compression {
inline constexpr std::size_t max_pages = 36 * 16;

// Stock backup creation before any firmware write. The source returns exactly
// one immutable original 4 KiB page (e.g. from an authenticated local OS).
// The sink writes a NEW private file, never a firmware sector. Caller verifies
// the OS identity, closes/reopens the file and verifies full endpoint digests.
struct PageSource {
    void* context{};
    std::span<const std::uint8_t> (*read)(void*, std::size_t){};
};
struct BackupSink {
    void* context{};
    bool (*append)(void*, std::span<const std::uint8_t>){};
    std::uint32_t capacity{};
};
// Optional progress reports only completed units, never estimated elapsed time.
struct WorkProgress {
    void* context{};
    void (*update)(void*, std::uint32_t, std::uint32_t){};
    void report(std::uint32_t done, std::uint32_t total) const {
        if (update)
            update(context, done, total);
    }
};
struct BackupLayout {
    std::uint32_t size{};
    std::uint16_t count{}, unique{};
    std::array<std::uint16_t, max_pages> indices{}, first{}, lengths{};
};
// First pass gives exact allocation size; second pass emits the file with one
// reused page buffer and hash table. No expanded archive is ever stored.
[[nodiscard]] bool measure_backup(PageSource source, std::size_t count, BackupLayout& layout,
                                  std::span<std::uint8_t, page_bytes> output,
                                  std::span<std::uint16_t, hash_slots> table,
                                  WorkProgress progress = {});
[[nodiscard]] bool write_backup(PageSource source, const BackupLayout& layout, BackupSink sink,
                                std::span<std::uint8_t, page_bytes> output,
                                std::span<std::uint16_t, hash_slots> table);

// Experimental, read-only accessor over two immutable contiguous storage
// files. The caller MUST authenticate both files and the reconstructed OS
// endpoints before allowing a write. This is not a NOR writer or admission.
// No expanded archive and no heap allocation are required. The raw spans
// must remain mapped and immutable for the lifetime of this accessor.
class SplitRecovery {
  public:
    [[nodiscard]] bool open(std::span<const std::uint8_t> stock,
                            std::span<const std::uint8_t> forward);
    [[nodiscard]] std::size_t page_count() const {
        return count_;
    }
    [[nodiscard]] bool page(std::size_t index, bool localized,
                            std::span<std::uint8_t, page_bytes> output,
                            std::span<std::uint8_t, max_block> delta_scratch) const;

  private:
    std::span<const std::uint8_t> stock_{};
    std::span<const std::uint8_t> forward_{};
    std::size_t count_{}, unique_{};
};
} // namespace csw::compression
