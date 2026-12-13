// SPDX-License-Identifier: GPL-3.0-only
#include "csw/split_plan.hpp"
#include <algorithm>

namespace csw::compression {
namespace {
static_assert(profile::rom_size == 0x400000 && profile::firmware_size == 0x250000 &&
              profile::sector_size == 0x10000 && profile::checksum_offset == 0x24fff8);
constexpr auto checksum_sector = profile::firmware_size - profile::sector_size;
constexpr std::array<std::uint8_t, 8> magic{'C', 'S', 'W', 'S', 'P', 'L', '0', '2'};
constexpr std::array<std::uint8_t, 8> os_magic{'C', 'A', 'S', 'I', 'O', 'W', 'I', 'N'};
std::uint32_t word(std::span<const std::uint8_t> b, std::size_t p) {
    return (std::uint32_t{b[p]} << 24) | (std::uint32_t{b[p + 1]} << 16) |
           (std::uint32_t{b[p + 2]} << 8) | b[p + 3];
}
Digest digest_at(std::span<const std::uint8_t> b, std::size_t p) {
    Digest result{};
    std::copy_n(b.begin() + static_cast<std::ptrdiff_t>(p), result.size(), result.begin());
    return result;
}
bool exact(Reader reader, std::uint32_t size, const Digest& expected) {
    Digest actual{};
    return reader.size == size && hash(reader, size, actual) && actual == expected;
}
bool exact_span(std::span<const std::uint8_t> b, std::uint32_t size, const Digest& expected) {
    Sha256 hash;
    hash.update(b);
    return b.size() == size && hash.finish() == expected;
}
} // namespace

std::span<const std::uint8_t> logical_file(std::span<const std::uint8_t> physical) {
    if (physical.size() < 16)
        return {};
    const auto n = word(physical, 12);
    if (n < 16 || n > physical.size())
        return {};
    if (n != physical.size() && (n % 2 == 0 || physical.size() - n != 1 || physical[n] != 0xff))
        return {};
    return physical.first(n);
}

Error PatchFile::open(Reader file) {
    file_ = {};
    descriptor_size_ = forward_size_ = 0;
    std::array<std::uint8_t, 20> header{};
    if (!file.read(0, header) || !std::equal(magic.begin(), magic.end(), header.begin()))
        return Error::packet;
    const auto count = word(header, 8), forward = word(header, 16);
    if (count == 0 || count > split_max_sectors || forward < 16 ||
        forward > profile::rom_size - profile::firmware_size)
        return Error::packet;
    const auto descriptor = split_header_size + 8 * count;
    const auto size = descriptor + forward;
    if (file.size != size) {
        std::array<std::uint8_t, 1> pad{};
        if (size % 2 == 0 || file.size != size + 1 || !file.read(size, pad) || pad[0] != 0xff)
            return Error::packet;
    }
    std::array<std::uint8_t, 16> inner{};
    constexpr std::array<std::uint8_t, 8> forward_magic{'C', 'S', 'W', 'D', 'I', 'F', '0', '2'};
    if (!file.read(descriptor, inner) ||
        !std::equal(forward_magic.begin(), forward_magic.end(), inner.begin()) ||
        word(inner, 12) != forward)
        return Error::packet;
    file_ = file;
    descriptor_size_ = descriptor;
    forward_size_ = forward;
    return Error::ok;
}
Reader PatchFile::descriptor() {
    return {this, descriptor_size_, [](void* c, std::uint32_t p, std::span<std::uint8_t> b) {
                return static_cast<PatchFile*>(c)->file_.read(p, b);
            }};
}
Reader PatchFile::forward() {
    return {this, forward_size_, [](void* c, std::uint32_t p, std::span<std::uint8_t> b) {
                auto& f = *static_cast<PatchFile*>(c);
                return f.file_.read(f.descriptor_size_ + p, b);
            }};
}

Error SplitPlan::open(Reader descriptor) {
    count_ = 0;
    std::array<std::uint8_t, split_header_size + 8 * split_max_sectors> b{};
    if (descriptor.size < split_header_size || descriptor.size > b.size() ||
        !descriptor.read(0, std::span(b).first(descriptor.size)) ||
        !std::equal(magic.begin(), magic.end(), b.begin()))
        return Error::packet;
    const auto count = word(b, 8), boundary = word(b, 12), forward = word(b, 16),
               language = word(b, 20), menu = word(b, 24);
    if (count == 0 || count > split_max_sectors ||
        descriptor.size != split_header_size + 8 * count || boundary <= profile::os_start ||
        boundary > checksum_sector || forward < 16 ||
        forward > profile::rom_size - profile::firmware_size || language == 0 || menu == 0 ||
        language > profile::rom_size || menu > profile::rom_size ||
        digest_at(b, 28) == digest_at(b, 60))
        return Error::packet;
    std::uint64_t a_mask = 0, b_mask = 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto a = word(b, split_header_size + i * 4);
        const auto z = word(b, split_header_size + (count + i) * 4);
        for (auto s : {a, z}) {
            if (s < profile::os_start || s > checksum_sector || s % profile::sector_size != 0 ||
                (s == checksum_sector) != (i == count - 1))
                return Error::packet;
        }
        const auto am = std::uint64_t{1} << (a / profile::sector_size);
        const auto bm = std::uint64_t{1} << (z / profile::sector_size);
        if ((am & a_mask) || (bm & b_mask))
            return Error::packet;
        a_mask |= am;
        b_mask |= bm;
        order_[i] = a;
        reverse_[i] = z;
    }
    if (a_mask != b_mask)
        return Error::packet;
    boundary_ = boundary;
    forward_size_ = forward;
    language_size_ = language;
    menu_size_ = menu;
    stock_ = digest_at(b, 28);
    localized_ = digest_at(b, 60);
    forward_ = digest_at(b, 92);
    language_ = digest_at(b, 124);
    menu_ = digest_at(b, 156);
    count_ = count;
    return Error::ok;
}
Error SplitPlan::verify_stock(Reader raw) const {
    Digest actual{};
    return count_ && hash_firmware(raw, actual) && actual == stock_ ? Error::ok : Error::firmware;
}
Error SplitPlan::verify_forward(Reader forward) const {
    return count_ && exact(forward, forward_size_, forward_) ? Error::ok : Error::resource;
}
Error SplitPlan::verify_resources(Reader language, Reader menu) const {
    return count_ && exact(language, language_size_, language_) && exact(menu, menu_size_, menu_)
               ? Error::ok
               : Error::resource;
}
std::span<const std::uint32_t> SplitPlan::order(Mode mode) const {
    if (mode != Mode::stock && mode != Mode::localized)
        return {};
    return std::span(mode == Mode::stock ? reverse_ : order_).first(count_);
}
std::size_t SplitPlan::page_index(std::uint32_t sector, std::uint32_t page) const {
    if (page >= 16)
        return max_pages;
    const auto o = order(Mode::localized);
    const auto it = std::find(o.begin(), o.end(), sector);
    return it == o.end() ? max_pages : std::size_t(it - o.begin()) * 16 + page;
}
Digest SplitPlan::endpoint(Mode mode) const {
    return mode == Mode::stock ? stock_ : localized_;
}
Error SplitPlan::inspect(Reader raw, std::span<const std::uint8_t> stock,
                         std::span<const std::uint8_t> forward, ProjectionWorkspace& w, Mode& mode,
                         WorkProgress progress) const {
    mode = Mode::unknown;
    stock = logical_file(stock);
    forward = logical_file(forward);
    SplitRecovery source;
    if (!count_ || raw.size != profile::rom_size || !exact_span(forward, forward_size_, forward_) ||
        !source.open(stock, forward) || source.page_count() != count_ * 16)
        return Error::packet;
    progress.report(0, profile::os_size);
    Sha256 a, b;
    std::uint32_t a_sum = 0, b_sum = 0, a_check = 0, b_check = 0;
    bool matches_a = true, matches_b = true;
    std::array<std::uint8_t, 256> live{};
    for (std::uint32_t s = profile::os_start; s < profile::firmware_size;
         s += profile::sector_size) {
        for (std::uint32_t p = 0; p < 16; ++p) {
            const auto index = page_index(s, p);
            const auto address = s + p * static_cast<std::uint32_t>(page_bytes);
            if (index != max_pages) {
                if (!source.page(index, false, w.stock, w.delta) ||
                    !source.page(index, true, w.localized, w.delta))
                    return Error::packet;
                for (std::uint32_t pos = 0; pos < page_bytes;
                     pos += static_cast<std::uint32_t>(live.size())) {
                    if (!raw.read(address + pos, live))
                        return Error::io;
                    matches_a &= std::equal(live.begin(), live.end(), w.stock.begin() + pos);
                    matches_b &= std::equal(live.begin(), live.end(), w.localized.begin() + pos);
                }
            } else {
                if (!raw.read(address, w.stock))
                    return Error::io;
                w.localized = w.stock;
            }
            if (address == profile::os_start &&
                (!std::equal(os_magic.begin(), os_magic.end(), w.stock.begin()) ||
                 !std::equal(os_magic.begin(), os_magic.end(), w.localized.begin())))
                return Error::firmware;
            a.update(w.stock);
            b.update(w.localized);
            for (std::uint32_t i = 0; i < page_bytes; ++i) {
                const auto pos = address + i;
                if (pos < profile::checksum_offset) {
                    a_sum += w.stock[i];
                    b_sum += w.localized[i];
                }
                if (pos == profile::checksum_offset) {
                    a_check = word(w.stock, i);
                    b_check = word(w.localized, i);
                }
                if (pos >= boundary_ &&
                    !(pos >= profile::checksum_offset && pos < profile::checksum_offset + 4) &&
                    w.stock[i] != w.localized[i])
                    return Error::packet;
            }
            const auto done = address + static_cast<std::uint32_t>(page_bytes) - profile::os_start;
            if (done % (32 * 1024u) == 0 || done == profile::os_size)
                progress.report(done, profile::os_size);
        }
    }
    if (a.finish() != stock_ || b.finish() != localized_ || a_sum != a_check || b_sum != b_check)
        return Error::target;
    if (matches_a)
        mode = Mode::stock;
    else if (matches_b)
        mode = Mode::localized;
    return Error::ok;
}
} // namespace csw::compression
