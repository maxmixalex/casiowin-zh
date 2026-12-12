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

void MappedPlan::clear() {
    source = target = Mode::unknown;
    base = length = count = 0;
    packed_digest.fill(0);
    sectors.fill(SectorSource{});
}

void Transaction::close() {
    packed_ = {};
    count_ = 0;
}

Error Transaction::open(Reader plan, Reader packed) {
    close();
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
        reverse_[i] = b;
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
    packed_digest_ = digest_at(bytes, 92);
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

Error Transaction::verify_projection(Reader current, Mode* mode) const {
    if (mode != nullptr) {
        *mode = Mode::unknown;
    }
    if (count_ == 0 || current.size != profile::rom_size) {
        return Error::packet;
    }
    // The caller-owned archive can change after open(). Do not trust a cached
    // page map unless the entire borrowed source still has the accepted digest.
    if (!exact(packed_, packed_.size, packed_digest_)) {
        return Error::packet;
    }
    Sha256 stock, localized;
    std::uint32_t stock_sum = 0, localized_sum = 0, stock_checksum = 0, localized_checksum = 0;
    bool stock_matches = true, localized_matches = true;
    std::array<std::uint8_t, 1024> a{}, b{};
    std::array<std::uint8_t, 256> live{};
    const auto order = std::span(order_).first(count_);
    for (std::uint32_t sector = profile::os_start; sector < profile::firmware_size;
         sector += profile::sector_size) {
        const bool touched = std::find(order.begin(), order.end(), sector) != order.end();
        for (std::uint32_t pos = 0; pos < profile::sector_size; pos += a.size()) {
            if (touched) {
                if (!read_sector(current, sector, Mode::stock, pos, a) ||
                    !read_sector(current, sector, Mode::localized, pos, b)) {
                    return Error::io;
                }
                // Unmodified sectors enter both projected hashes directly
                // from live Flash. On modified sectors, compare the actual
                // bytes to each archived endpoint. Together these prove exact
                // endpoint equality without a third full SHA-256 pass.
                if (mode != nullptr) {
                    for (std::uint32_t i = 0; i < a.size(); i += live.size()) {
                        if (!current.read(sector + pos + i, live)) {
                            return Error::io;
                        }
                        stock_matches &= std::equal(live.begin(), live.end(), a.begin() + i);
                        localized_matches &= std::equal(live.begin(), live.end(), b.begin() + i);
                    }
                }
            } else {
                if (!current.read(sector + pos, a)) {
                    return Error::io;
                }
                b = a;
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
    if (stock.finish() != stock_ || localized.finish() != localized_ ||
        stock_sum != stock_checksum || localized_sum != localized_checksum) {
        return Error::target;
    }
    if (mode != nullptr) {
        if (stock_matches) {
            *mode = Mode::stock;
        } else if (localized_matches) {
            *mode = Mode::localized;
        }
    }
    return Error::ok;
}

Error Transaction::inspect(Reader current, Mode& mode) const {
    return verify_projection(current, &mode);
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
Error Transaction::prepare_mapped(Reader current, Reader language, Reader menu, Mode target,
                                  bool recovery, std::span<std::uint8_t> workspace,
                                  MappedPlan& plan) const {
    if (target != Mode::stock && target != Mode::localized) {
        plan.clear();
        return Error::packet;
    }
    return prepare_impl(current, language, menu, target, recovery, workspace, plan);
}

Error Transaction::prepare_normal(Reader current, Reader language, Reader menu,
                                  std::span<std::uint8_t> workspace, MappedPlan& plan) const {
    return prepare_impl(current, language, menu, Mode::unknown, false, workspace, plan);
}

Error Transaction::prepare_impl(Reader current, Reader language, Reader menu, Mode target,
                                bool recovery, std::span<std::uint8_t> workspace,
                                MappedPlan& plan) const {
    plan.clear();
    // Construct directly in the caller-owned plan. The final count is the
    // commit marker: any early return clears the partially populated result.
    struct ClearOnFailure {
        MappedPlan& plan;
        ~ClearOnFailure() {
            if (plan.count == 0) {
                plan.clear();
            }
        }
    } guard{plan};
    if (workspace.size() != page_size) {
        return Error::packet;
    }
    auto error = inspect(current, plan.source);
    if (error != Error::ok) {
        return error;
    }
    if (target == Mode::unknown && plan.source != Mode::unknown) {
        target = plan.source == Mode::stock ? Mode::localized : Mode::stock;
    }
    if (!recovery && (plan.source == Mode::unknown || plan.source == target)) {
        return Error::firmware;
    }
    if (target == Mode::localized && verify_resources(language, menu) != Error::ok) {
        return Error::resource;
    }
    // open() checked the canonical map; inspect() authenticated the archive.
    // Do not parse a second max-sector map into the limited device stack.
    error = locate_compact_exact(current, packed_, plan.base);
    if (error != Error::ok) {
        return error;
    }
    // Authenticate the complete live archive, including its header and map.
    // Equality to the original digest binds the retained indices as well as
    // the payloads, even if the file-backed source changed during mapping.
    Sha256 live_hash;
    for (std::uint32_t pos = 0; pos < packed_.size; pos += page_size) {
        if (!current.read(plan.base + pos, workspace)) {
            return Error::io;
        }
        live_hash.update(workspace);
    }
    if (live_hash.finish() != packed_digest_) {
        return Error::source;
    }
    plan.target = target;
    plan.length = packed_.size;
    plan.packed_digest = packed_digest_;
    const auto& order = target == Mode::localized ? order_ : reverse_;
    std::array<std::uint8_t, 256> before{};
    for (std::uint32_t i = 0; i < count_; ++i) {
        auto& sector = plan.sectors[i];
        sector.offset = order[i];
        const auto found = std::find(order_.begin(), order_.begin() + count_, sector.offset);
        const auto bank = 2 * static_cast<std::uint32_t>(found - order_.begin()) +
                          (target == Mode::stock ? 0u : 1u);
        for (std::uint32_t p = 0; p < pages_per_sector; ++p) {
            sector.pages[p] =
                plan.base + compact_header_size + indices_[bank * pages_per_sector + p] * page_size;
            if (!current.read(sector.pages[p], workspace)) {
                return Error::io;
            }
            for (std::uint32_t pos = 0; pos < page_size; pos += before.size()) {
                if (!current.read(sector.offset + p * page_size + pos, before)) {
                    return Error::io;
                }
                for (std::size_t j = 0; j < before.size(); ++j) {
                    sector.changed += static_cast<std::uint32_t>(before[j] != workspace[pos + j]);
                    sector.erase |= needs_erase(before[j], workspace[pos + j]);
                }
            }
        }
    }
    plan.count = count_;
    return Error::ok;
}
} // namespace csw::portable
