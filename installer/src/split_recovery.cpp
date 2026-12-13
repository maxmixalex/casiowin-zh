// SPDX-License-Identifier: GPL-3.0-only
#include "csw/split_recovery.hpp"

namespace csw::compression {
namespace {
constexpr std::size_t header = 16;
constexpr std::size_t record = 6;

std::size_t be16(std::span<const std::uint8_t> b, std::size_t pos) {
    return (std::size_t{b[pos]} << 8) | b[pos + 1];
}
std::uint32_t be32(std::span<const std::uint8_t> b, std::size_t pos) {
    return (std::uint32_t{b[pos]} << 24) | (std::uint32_t{b[pos + 1]} << 16) |
           (std::uint32_t{b[pos + 2]} << 8) | b[pos + 3];
}
bool magic(std::span<const std::uint8_t> data, const char* name) {
    if (data.size() < header || data.size() > header + max_pages * (max_block + record) ||
        be32(data, 12) != data.size()) {
        return false;
    }
    for (std::size_t i = 0; i < 8; ++i) {
        if (data[i] != static_cast<std::uint8_t>(name[i])) {
            return false;
        }
    }
    return true;
}
bool block(std::span<const std::uint8_t> source, std::span<std::uint8_t> output) {
    if (source.size() == output.size()) {
        for (std::size_t i = 0; i < source.size(); ++i) {
            output[i] = source[i];
        }
        return true;
    }
    return source.size() < output.size() && decode(source, output);
}
} // namespace

namespace {
bool same(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) {
    if (a.size() != page_bytes || b.size() != page_bytes) {
        return false;
    }
    for (std::size_t i = 0; i < page_bytes; ++i) {
        if (a[i] != b[i]) {
            return false;
        }
    }
    return true;
}
std::span<const std::uint8_t> compress(std::span<const std::uint8_t> page,
                                       std::span<std::uint8_t, page_bytes> output,
                                       std::span<std::uint16_t, hash_slots> table) {
    const auto n = encode(page, output, table);
    return n == 0 ? page : output.first(n);
}
} // namespace

bool measure_backup(PageSource source, std::size_t count, BackupLayout& layout,
                    std::span<std::uint8_t, page_bytes> output,
                    std::span<std::uint16_t, hash_slots> table, WorkProgress progress) {
    layout.size = 0;
    layout.count = layout.unique = 0;
    if (!source.read || count == 0 || count > max_pages || count % 16 != 0) {
        return false;
    }
    progress.report(0, static_cast<std::uint32_t>(count * page_bytes));
    std::size_t total = header + 2 * count;
    for (std::size_t i = 0; i < count; ++i) {
        const auto page = source.read(source.context, i);
        if (page.size() != page_bytes) {
            layout.size = 0;
            return false;
        }
        std::uint16_t index = 0;
        for (; index < layout.unique; ++index) {
            if (same(page, source.read(source.context, layout.first[index]))) {
                break;
            }
        }
        layout.indices[i] = index;
        if (index == layout.unique) {
            const auto encoded = compress(page, output, table);
            layout.first[index] = static_cast<std::uint16_t>(i);
            layout.lengths[index] = static_cast<std::uint16_t>(encoded.size());
            total += encoded.size() + 2;
            ++layout.unique;
        }
        progress.report(static_cast<std::uint32_t>((i + 1) * page_bytes),
                        static_cast<std::uint32_t>(count * page_bytes));
    }
    layout.count = static_cast<std::uint16_t>(count);
    layout.size = static_cast<std::uint32_t>(total);
    return true;
}

bool write_backup(PageSource source, const BackupLayout& layout, BackupSink sink,
                  std::span<std::uint8_t, page_bytes> output,
                  std::span<std::uint16_t, hash_slots> table) {
    if (!source.read || !sink.append || layout.size > sink.capacity || layout.count == 0 ||
        layout.count > max_pages || layout.count % 16 != 0 || layout.unique == 0 ||
        layout.unique > layout.count) {
        return false;
    }
    std::size_t size = header + 2 * (std::size_t{layout.count} + layout.unique), next = 0;
    for (std::size_t i = 0; i < layout.count; ++i) {
        const auto index = layout.indices[i];
        if (index >= layout.unique || index > next) {
            return false;
        }
        if (index == next) {
            if (layout.first[index] != i || layout.lengths[index] == 0 ||
                layout.lengths[index] > page_bytes) {
                return false;
            }
            size += layout.lengths[index];
            ++next;
        }
        // Reject changes to the dedup aliases before creating the header.
        if (!same(source.read(source.context, i),
                  source.read(source.context, layout.first[index]))) {
            return false;
        }
    }
    if (next != layout.unique || size != layout.size) {
        return false;
    }
    const std::uint8_t h[] = {'C',
                              'S',
                              'W',
                              'S',
                              'T',
                              'K',
                              '0',
                              '2',
                              static_cast<std::uint8_t>(layout.count >> 8),
                              static_cast<std::uint8_t>(layout.count),
                              static_cast<std::uint8_t>(layout.unique >> 8),
                              static_cast<std::uint8_t>(layout.unique),
                              static_cast<std::uint8_t>(layout.size >> 24),
                              static_cast<std::uint8_t>(layout.size >> 16),
                              static_cast<std::uint8_t>(layout.size >> 8),
                              static_cast<std::uint8_t>(layout.size)};
    if (!sink.append(sink.context, {h, sizeof(h)})) {
        return false;
    }
    const auto word = [&](std::uint16_t value) {
        const std::uint8_t bytes[] = {static_cast<std::uint8_t>(value >> 8),
                                      static_cast<std::uint8_t>(value)};
        return sink.append(sink.context, {bytes, sizeof(bytes)});
    };
    for (std::size_t i = 0; i < layout.count; ++i) {
        if (!word(layout.indices[i])) {
            return false;
        }
    }
    for (std::size_t i = 0; i < layout.unique; ++i) {
        if (!word(layout.lengths[i])) {
            return false;
        }
    }
    for (std::size_t i = 0; i < layout.unique; ++i) {
        const auto page = source.read(source.context, layout.first[i]);
        if (page.size() != page_bytes) {
            return false;
        }
        const auto encoded = compress(page, output, table);
        if (encoded.size() != layout.lengths[i] || !sink.append(sink.context, encoded)) {
            return false;
        }
    }
    return true;
}

bool SplitRecovery::open(std::span<const std::uint8_t> stock,
                         std::span<const std::uint8_t> forward) {
    count_ = unique_ = 0;
    stock_ = {};
    forward_ = {};
    if (!magic(stock, "CSWSTK02") || !magic(forward, "CSWDIF02")) {
        return false;
    }
    const auto count = be16(stock, 8);
    const auto unique = be16(stock, 10);
    if (count == 0 || count > max_pages || count % 16 != 0 || unique == 0 || unique > count ||
        be16(forward, 8) != count || be16(forward, 10) != 0 ||
        header + 2 * (count + unique) > stock.size() || header + record * count > forward.size()) {
        return false;
    }
    // Canonical map: first occurrence assigns the next unique record.
    std::size_t next = 0;
    for (std::size_t i = 0; i < count; ++i) {
        const auto index = be16(stock, header + 2 * i);
        if (index >= unique || index > next) {
            return false;
        }
        if (index == next) {
            ++next;
        }
    }
    if (next != unique) {
        return false;
    }
    std::size_t pos = header + 2 * (count + unique);
    for (std::size_t i = 0; i < unique; ++i) {
        const auto size = be16(stock, header + 2 * (count + i));
        if (size == 0 || size > page_bytes || size > stock.size() - pos) {
            return false;
        }
        pos += size;
    }
    if (pos != stock.size()) {
        return false;
    }
    pos = header + record * count;
    for (std::size_t i = 0; i < count; ++i) {
        const auto p = header + record * i;
        const auto kind = be16(forward, p);
        const auto raw = be16(forward, p + 2);
        const auto size = be16(forward, p + 4);
        if (kind > 2 || (kind == 0 ? raw != 0 || size != 0 : raw == 0 || size == 0) ||
            raw > max_block || size > raw || size > forward.size() - pos) {
            return false;
        }
        pos += size;
    }
    if (pos != forward.size()) {
        return false;
    }
    stock_ = stock;
    forward_ = forward;
    count_ = count;
    unique_ = unique;
    return true;
}

bool SplitRecovery::page(std::size_t index, bool localized,
                         std::span<std::uint8_t, page_bytes> output,
                         std::span<std::uint8_t, max_block> delta_scratch) const {
    if (index >= count_) {
        return false;
    }
    const auto stock_index = be16(stock_, header + 2 * index);
    if (stock_index >= unique_) {
        return false;
    }
    auto pos = header + 2 * (count_ + unique_);
    for (std::size_t i = 0; i < stock_index; ++i) {
        const auto size = be16(stock_, header + 2 * (count_ + i));
        if (size == 0 || size > page_bytes || size > stock_.size() - pos) {
            return false;
        }
        pos += size;
    }
    const auto size = be16(stock_, header + 2 * (count_ + stock_index));
    if (size == 0 || size > page_bytes || size > stock_.size() - pos ||
        !block(stock_.subspan(pos, size), output)) {
        return false;
    }
    if (!localized) {
        return true;
    }
    pos = header + record * count_;
    for (std::size_t i = 0; i < index; ++i) {
        const auto length = be16(forward_, header + record * i + 4);
        if (length > forward_.size() - pos) {
            return false;
        }
        pos += length;
    }
    const auto p = header + record * index;
    const auto kind = be16(forward_, p);
    const auto raw = be16(forward_, p + 2);
    const auto length = be16(forward_, p + 4);
    if (kind > 2 || raw > max_block || length > raw || length > forward_.size() - pos) {
        return false;
    }
    if (kind == 0) {
        return raw == 0 && length == 0;
    }
    if (raw == 0 || length == 0) {
        return false;
    }
    const auto encoded = forward_.subspan(pos, length);
    if (length == raw) {
        return apply_delta(output, static_cast<Delta>(kind), encoded);
    }
    const auto scratch = delta_scratch.first(raw);
    return decode(encoded, scratch) && apply_delta(output, static_cast<Delta>(kind), scratch);
}
} // namespace csw::compression
