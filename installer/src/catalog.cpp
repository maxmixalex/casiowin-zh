// SPDX-License-Identifier: GPL-3.0-only
#include "csw/catalog.hpp"
#include <algorithm>
namespace csw::catalog {
namespace {
constexpr Size record = 153, columns = 12, chunk = 1024;
Size number(const Byte* p, unsigned count = 3) {
    Size n = 0;
    for (unsigned i = 0; i < count; ++i)
        n = (n << 8) | p[i];
    return n;
}
// A slice may start inside a reference. Clip both ends before descending,
// so memory use is independent of the encoded length and the OS size.
bool expand(Bytes pool, Size pos, Size skip, Byte* dst, Size n, Size stride, unsigned depth = 0) {
    if (depth > 5)
        return false;
    while (n) {
        if (pos >= pool.size())
            return false;
        auto code = pool[pos++];
        bool copy = code > 127;
        Size len = copy ? code - 127 : code;
        Size payload = copy ? 4 : len;
        if (!len || payload > pool.size() - pos)
            return false;
        if (skip >= len)
            skip -= len;
        else {
            Size take = std::min(n, len - skip);
            if (copy) {
                Size ref = number(pool.data() + pos, 4);
                if ((ref >> 7) >= pos - 1 ||
                    !expand(pool, ref >> 7, (ref & 127) + skip, dst, take, stride, depth + 1))
                    return false;
            } else
                for (Size j = 0; j < take; ++j)
                    dst[j * stride] = pool[pos + skip + j];
            n -= take;
            if (n)
                dst += take * stride;
            skip = 0;
        }
        pos += payload;
    }
    return true;
}
} // namespace
bool Entry::matches(unsigned index, const Digest& digest) const {
    return row && index < 4 && std::equal(digest.begin(), digest.end(), row + index * 32);
}
Entry lookup(Bytes data, const Digest& os) {
    if (data.size() < 8 || number(data.data(), 4) != 0x435a3337)
        return {};
    Size count = number(data.data() + 4, 4);
    if (count > (data.size() - 8) / record)
        return {};
    for (Size i = 0; i < count; ++i) {
        Entry e{data, data.data() + 8 + record * i};
        e.mode = e.matches(0, os)   ? Mode::stock
                 : e.matches(1, os) ? Mode::localized
                                    : Mode::unknown;
        if (e.mode == Mode::unknown)
            continue;
        if (!e.row[128] || e.row[128] > 6)
            return {};
        for (bool reverse : {false, true}) {
            auto list = e.order(reverse);
            if (list.back() != 36)
                return {};
            for (auto s : list)
                if (!s || s > 36 || std::count(list.begin(), list.end(), s) != 1 ||
                    std::count(e.order().begin(), e.order().end(), s) != 1)
                    return {};
        }
        auto spans = number(e.row + 147);
        if (spans < 12 || spans > data.size())
            return {};
        for (unsigned j = 0; j < e.row[128]; ++j) {
            auto p = data.data() + spans - 12 + j * 2;
            if (p[0] > p[1] || p[1] > 64)
                return {};
        }
        return e;
    }
    return {};
}
Bytes Entry::order(bool reverse) const {
    return {row + (reverse ? 135 : 129), row[128]};
}
// The first block identifies the original system. Each remaining block
// belongs to a contiguous, non-erased extent in one of the modified sectors.
Size Entry::backup_size() const {
    auto* sizes = data.data() + number(row + 147) - 12;
    Size total = 1024;
    for (unsigned j = 0; j < row[128]; ++j)
        total += (sizes[2 * j + 1] - sizes[2 * j]) * 1024;
    return total;
}
Size Entry::source_at(Size offset) const {
    auto* part = data.data() + number(row + 147) - 12;
    if (offset < 1024)
        return 0;
    offset -= 1024;
    for (auto s : order()) {
        Size size = (part[1] - part[0]) * 1024;
        if (offset < size)
            return s * sector + part[0] * 1024 + offset;
        offset -= size;
        part += 2;
    }
    return 0;
}
Size Entry::backup_at(Size address) const {
    auto* part = data.data() + number(row + 147) - 12;
    Size offset = 1024;
    for (auto s : order()) {
        Size start = s * sector + part[0] * 1024;
        Size size = (part[1] - part[0]) * 1024;
        if (address >= start && address - start < size)
            return offset + (address - start);
        offset += size;
        part += 2;
    }
    return 0;
}
Size Entry::length(unsigned file) const {
    if (file >= 2)
        return 0;
    auto p = number(row + 141 + 3 * file);
    return p + 2 <= data.size() ? number(data.data() + p, 2) : 0;
}
bool Entry::resource(unsigned file, Size offset, Buffer output) const {
    Size n = length(file);
    if (!n || offset > n || output.size() > n - offset)
        return false;
    while (!output.empty()) {
        auto p = number(row + 141 + 3 * file) + 2 + 3 * (offset / chunk);
        auto count = std::min<Size>(chunk - offset % chunk, output.size());
        if (p + 3 > data.size() ||
            !expand(data, number(data.data() + p), offset % chunk, output.data(), count, 1))
            return false;
        offset += count;
        output = output.subspan(count);
    }
    return true;
}
bool Entry::overlay(Size address, Buffer output) const {
    if (address < sector || address >= end || output.size() > end - address)
        return false;
    auto index = number(row + 147), count = number(row + 150, 2);
    if (index + count * 8 > data.size())
        return false;
    for (Size i = 0; i < count; ++i) {
        const auto* item = data.data() + index + i * 8;
        Size start = number(item), len = number(item + 3, 2) & 0x7fff, pos = number(item + 5);
        if (start >= address + output.size())
            break;
        if (start + len <= address)
            continue;
        Size skip = address > start ? address - start : 0;
        Size base = start + skip - address;
        Size n = std::min<Size>(output.size() - base, len - skip);
        auto* dst = output.data() + base;
        if (!(item[3] & 128)) {
            if (!expand(data, pos, skip, dst, n, 1))
                return false;
            continue;
        }
        for (Size j = 0; j < std::min(columns, n); ++j) {
            Size idx = skip + j, col = idx % columns;
            Size at = col * (len / columns) + std::min(col, len % columns) + idx / columns;
            if (!expand(data, pos, at, dst + j, 1 + (n - j - 1) / columns, columns))
                return false;
        }
    }
    return true;
}
} // namespace csw::catalog
