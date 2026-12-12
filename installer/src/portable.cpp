// SPDX-License-Identifier: GPL-3.0-only
#include "csw/portable.hpp"

#include <algorithm>

namespace csw::portable {
namespace {
static_assert(profile::rom_size == 0x400000 && profile::firmware_size == 0x250000 &&
              profile::sector_size == 0x10000 && profile::checksum_offset == 0x24fff8);
constexpr std::array<std::uint8_t, 8> magic{'C', 'S', 'W', 'O', 'F', 'F', '0', '1'};
constexpr std::array<std::uint8_t, 8> os_magic{'C', 'A', 'S', 'I', 'O', 'W', 'I', 'N'};
constexpr std::uint32_t checksum_sector = profile::firmware_size - profile::sector_size;

std::uint32_t be32(std::span<const std::uint8_t> bytes, std::size_t offset) {
    return (std::uint32_t{bytes[offset]} << 24) | (std::uint32_t{bytes[offset + 1]} << 16) |
           (std::uint32_t{bytes[offset + 2]} << 8) | bytes[offset + 3];
}

Digest digest_at(std::span<const std::uint8_t> bytes, std::size_t offset) {
    Digest result{};
    std::copy_n(bytes.begin() + static_cast<std::ptrdiff_t>(offset), result.size(), result.begin());
    return result;
}

bool exact(Reader reader, std::uint32_t size, const Digest& expected) {
    Digest actual{};
    return reader.size == size && hash(reader, size, actual) && actual == expected;
}
} // namespace

Error Transaction::open(Reader plan, Reader packed) {
    packed_ = {};
    count_ = 0;
    std::array<std::uint8_t, max_plan_size> bytes{};
    if (plan.size < plan_header_size || plan.size > bytes.size() ||
        !plan.read(0, std::span(bytes).first(plan.size)) ||
        !std::equal(magic.begin(), magic.end(), bytes.begin())) {
        return Error::packet;
    }
    const auto count = be32(bytes, 8);
    const auto boundary = be32(bytes, 12);
    const auto archive_size = be32(bytes, 16);
    const auto language_size = be32(bytes, 20);
    const auto menu_size = be32(bytes, 24);
    if (count == 0 || count > max_sectors || plan.size != plan_header_size + count * 8 ||
        boundary <= profile::os_start || boundary > checksum_sector || language_size == 0 ||
        menu_size == 0 || language_size > profile::rom_size || menu_size > profile::rom_size ||
        archive_size > max_archive_size || !exact(packed, archive_size, digest_at(bytes, 92))) {
        return Error::packet;
    }
    const auto stock = digest_at(bytes, 28);
    const auto localized = digest_at(bytes, 60);
    if (stock == localized) {
        return Error::packet;
    }
    // Both orders must be permutations of the same allowed OS sectors, with
    // checksum last. Never admit Bootcode or user-storage sectors.
    std::uint64_t forward = 0, reverse = 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto a = be32(bytes, plan_header_size + i * 4);
        const auto b = be32(bytes, plan_header_size + (count + i) * 4);
        for (const auto value : {a, b}) {
            if (value < profile::os_start || value > checksum_sector ||
                value % profile::sector_size != 0 ||
                (value == checksum_sector) != (i == count - 1)) {
                return Error::packet;
            }
        }
        const auto am = std::uint64_t{1} << (a / profile::sector_size);
        const auto bm = std::uint64_t{1} << (b / profile::sector_size);
        if ((forward & am) != 0 || (reverse & bm) != 0) {
            return Error::packet;
        }
        forward |= am;
        reverse |= bm;
        order_[i] = a;
    }
    if (forward != reverse) {
        return Error::packet;
    }
    std::uint32_t unique{};
    const auto error =
        read_compact_map(packed, std::span(indices_).first(count * 2 * pages_per_sector), unique);
    if (error != Error::ok) {
        return error;
    }
    packed_ = packed;
    count_ = count;
    boundary_ = boundary;
    stock_ = stock;
    localized_ = localized;
    language_size_ = language_size;
    menu_size_ = menu_size;
    language_ = digest_at(bytes, 124);
    menu_ = digest_at(bytes, 156);
    return Error::ok;
}

Error Transaction::verify_resources(Reader language, Reader menu) const {
    return count_ != 0 && exact(language, language_size_, language_) &&
                   exact(menu, menu_size_, menu_)
               ? Error::ok
               : Error::resource;
}

bool Transaction::read_sector(Reader current, std::uint32_t offset, Mode target,
                              std::uint32_t position, std::span<std::uint8_t> out) const {
    const auto order = std::span(order_).first(count_);
    const auto it = std::find(order.begin(), order.end(), offset);
    if (it == order.end()) {
        return current.read(offset + position, out);
    }
    // Internal callers read one page at a time (or a divisor thereof).
    const auto index = static_cast<std::uint32_t>(it - order.begin());
    const auto bank = index * 2 + (target == Mode::stock ? 0u : 1u);
    const auto page = indices_[bank * pages_per_sector + position / page_size];
    return position % page_size + out.size() <= page_size &&
           packed_.read(compact_header_size + page * page_size + position % page_size, out);
}

Error Transaction::verify_projection(Reader current) const {
    if (count_ == 0 || current.size != profile::rom_size) {
        return Error::packet;
    }
    Sha256 stock, localized;
    std::uint32_t stock_sum = 0, localized_sum = 0, stock_checksum = 0, localized_checksum = 0;
    std::array<std::uint8_t, 1024> a{}, b{};
    for (std::uint32_t sector = profile::os_start; sector < profile::firmware_size;
         sector += profile::sector_size) {
        for (std::uint32_t pos = 0; pos < profile::sector_size; pos += a.size()) {
            if (!read_sector(current, sector, Mode::stock, pos, a) ||
                !read_sector(current, sector, Mode::localized, pos, b)) {
                return Error::io;
            }
            const auto base = sector + pos;
            if (base == profile::os_start &&
                (!std::equal(os_magic.begin(), os_magic.end(), a.begin()) ||
                 !std::equal(os_magic.begin(), os_magic.end(), b.begin()))) {
                return Error::firmware;
            }
            stock.update(a);
            localized.update(b);
            for (std::uint32_t i = 0; i < a.size(); ++i) {
                const auto address = base + i;
                if (address < profile::checksum_offset) {
                    stock_sum += a[i];
                    localized_sum += b[i];
                }
                if (address == profile::checksum_offset) {
                    stock_checksum = be32(a, i);
                    localized_checksum = be32(b, i);
                }
                if (address >= boundary_ &&
                    !(address >= profile::checksum_offset &&
                      address < profile::checksum_offset + 4) &&
                    a[i] != b[i]) {
                    return Error::packet;
                }
            }
        }
    }
    return stock.finish() == stock_ && localized.finish() == localized_ &&
                   stock_sum == stock_checksum && localized_sum == localized_checksum
               ? Error::ok
               : Error::target;
}

Error Transaction::inspect(Reader current, Mode& mode) const {
    mode = Mode::unknown;
    const auto error = verify_projection(current);
    if (error != Error::ok) {
        return error;
    }
    Digest actual{};
    if (!hash_firmware(current, actual)) {
        return Error::io;
    }
    if (actual == stock_) {
        mode = Mode::stock;
    } else if (actual == localized_) {
        mode = Mode::localized;
    }
    return Error::ok;
}

Error Transaction::restore(Reader current, Mode target, std::span<std::uint8_t> output) const {
    if ((target != Mode::stock && target != Mode::localized) ||
        output.size() != profile::rom_size) {
        return Error::firmware;
    }
    const auto error = verify_projection(current);
    if (error != Error::ok) {
        return error;
    }
    for (std::uint32_t sector = 0; sector < profile::rom_size; sector += profile::sector_size) {
        for (std::uint32_t pos = 0; pos < profile::sector_size; pos += page_size) {
            if (!read_sector(current, sector, target, pos,
                             output.subspan(sector + pos, page_size))) {
                return Error::io;
            }
        }
    }
    Sha256 actual;
    actual.update(output.subspan(profile::os_start, profile::os_size));
    return actual.finish() == (target == Mode::stock ? stock_ : localized_) ? Error::ok
                                                                            : Error::target;
}
} // namespace csw::portable
