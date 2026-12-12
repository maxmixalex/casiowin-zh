// SPDX-License-Identifier: GPL-3.0-only
#include "portable_fixture.hpp"

namespace {
using namespace csw_test;

void roundtrip(std::uint32_t count) {
    Fixture fixture(count);
    csw::portable::Transaction transaction;
    require(transaction.open(reader(fixture.plan), reader(fixture.packed)) == csw::Error::ok,
            "dynamic descriptor");
    require(transaction.sector_count() == count, "dynamic sector count");
    require(transaction.verify_resources(reader(fixture.language), reader(fixture.menu)) ==
                csw::Error::ok,
            "language digests");
    fixture.language[0] ^= 1;
    require(transaction.verify_resources(reader(fixture.language), reader(fixture.menu)) ==
                csw::Error::resource,
            "corrupt language rejected");
    csw::Mode mode{};
    Bytes result(rom_size);
    require(transaction.inspect(reader(fixture.stock), mode) == csw::Error::ok &&
                mode == csw::Mode::stock,
            "stock detection");
    require(transaction.restore(reader(fixture.stock), csw::Mode::localized, result) ==
                    csw::Error::ok &&
                result == fixture.localized,
            "exact forward composition");
    require(transaction.inspect(reader(result), mode) == csw::Error::ok &&
                mode == csw::Mode::localized,
            "localized detection");
    require(transaction.restore(reader(fixture.localized), csw::Mode::stock, result) ==
                    csw::Error::ok &&
                result == fixture.stock,
            "exact inverse");
    auto interrupted = fixture.stock;
    for (const auto sector : fixture.sectors) {
        std::fill_n(interrupted.begin() + sector, sector_size, 0xff);
        interrupted[sector] = 0x12;
    }
    interrupted[10] = 0x88;
    interrupted[os_end + 10] = 0x99;
    require(transaction.inspect(reader(interrupted), mode) == csw::Error::ok &&
                mode == csw::Mode::unknown,
            "interrupted detection");
    for (const auto target : {csw::Mode::stock, csw::Mode::localized}) {
        auto expected = target == csw::Mode::stock ? fixture.stock : fixture.localized;
        expected[10] = 0x88;
        expected[os_end + 10] = 0x99;
        require(transaction.restore(reader(interrupted), target, result) == csw::Error::ok &&
                    result == expected,
                "recover both endpoints without replacing Bootcode or storage");
    }
    if (count < csw::portable::max_sectors) {
        interrupted[count * sector_size + 1] ^= 1;
        const auto previous = result;
        require(transaction.restore(reader(interrupted), csw::Mode::stock, result) !=
                        csw::Error::ok &&
                    result == previous,
                "unrelated OS damage rejected before output mutation");
    }
}

void mapped_roundtrip(std::uint32_t count) {
    Fixture fixture(count);
    csw::portable::Transaction tx;
    require(tx.open(reader(fixture.plan), reader(fixture.packed)) == csw::Error::ok,
            "mapped descriptor");
    std::array<std::uint8_t, page_size> workspace{};
    csw::portable::MappedPlan plan;
    auto live = fixture.stock;
    const auto base = os_end + 2;
    const auto prepare = [&](csw::Mode target, bool recovery = false) {
        return tx.prepare_mapped(reader(live), reader(fixture.language), reader(fixture.menu),
                                 target, recovery, workspace, plan);
    };
    require(prepare(csw::Mode::localized) == csw::Error::source && plan.count == 0,
            "missing archive rejected");
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + base);
    require(prepare(csw::Mode::localized) == csw::Error::ok && plan.base == base &&
                plan.count == count && plan.source == csw::Mode::stock &&
                plan.target == csw::Mode::localized && plan.length == fixture.packed.size(),
            "dynamic archive mapping");
    const auto accepted = plan;
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto& sector = plan.sectors[i];
        require(sector.offset == fixture.sectors[i], "install order differs");
        for (std::uint32_t p = 0; p < csw::pages_per_sector; ++p) {
            const auto start = sector.offset + p * page_size;
            require(sector.pages[p] >= base + page_size &&
                        sector.pages[p] + page_size <= base + plan.length &&
                        std::equal(live.begin() + sector.pages[p],
                                   live.begin() + sector.pages[p] + page_size,
                                   fixture.localized.begin() + start),
                    "mapped target page differs");
        }
    }
    require(prepare(csw::Mode::localized) == csw::Error::ok && plan == accepted,
            "confirmation recheck changed plan");
    // Detect a mutated map even if all mapped page payloads remain identical.
    fixture.packed[16] ^= 1;
    require(prepare(csw::Mode::localized) == csw::Error::packet && plan.count == 0,
            "archive mutated after open");
    fixture.packed[16] ^= 1;
    live[base + page_size] ^= 1;
    require(prepare(csw::Mode::localized) == csw::Error::source && plan.count == 0,
            "damaged live archive rejected");
    live[base + page_size] ^= 1;
    const auto duplicate = base + static_cast<std::uint32_t>(fixture.packed.size()) + 2;
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + duplicate);
    require(prepare(csw::Mode::localized) == csw::Error::source && plan.count == 0,
            "ambiguous live archive rejected");
    std::fill_n(live.begin() + duplicate, fixture.packed.size(), 0xff);
    // A split file is not safe to use as a contiguous raw-page mapping.
    const auto half = fixture.packed.size() / 2;
    std::fill_n(live.begin() + base + static_cast<std::ptrdiff_t>(half), half, 0xff);
    std::copy(fixture.packed.begin() + static_cast<std::ptrdiff_t>(half), fixture.packed.end(),
              live.begin() + duplicate);
    require(prepare(csw::Mode::localized) == csw::Error::source && plan.count == 0,
            "fragmented live archive rejected");
    std::fill_n(live.begin() + duplicate, half, 0xff);
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + base);
    // A whole exact archive at an odd physical offset is not a NOR source.
    std::fill_n(live.begin() + base, fixture.packed.size(), 0xff);
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + base + 1);
    require(prepare(csw::Mode::localized) == csw::Error::source && plan.count == 0,
            "odd archive rejected");
    std::fill_n(live.begin() + base + 1, fixture.packed.size(), 0xff);
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + base);
    // Resources are mandatory before restoring the localized endpoint.
    fixture.language[0] ^= 1;
    require(prepare(csw::Mode::localized) == csw::Error::resource && plan.count == 0,
            "corrupt language rejected before mapping");
    fixture.language[0] ^= 1;
    std::copy_n(fixture.localized.begin() + os_start, os_end - os_start, live.begin() + os_start);
    require(prepare(csw::Mode::localized) == csw::Error::firmware && plan.count == 0,
            "normal install rejects already localized source");
    require(prepare(csw::Mode::stock) == csw::Error::ok && plan.source == csw::Mode::localized,
            "dynamic uninstall mapping");
    for (std::uint32_t i = 0; i < count; ++i) {
        const auto reverse = i == count - 1 ? i : count - i - 2;
        require(plan.sectors[i].offset == fixture.sectors[reverse], "uninstall order differs");
    }
    live[fixture.sectors[0] + 0x100] ^= 1;
    require(prepare(csw::Mode::stock) == csw::Error::firmware && plan.count == 0,
            "normal uninstall rejects interrupted source");
    require(prepare(csw::Mode::stock, true) == csw::Error::ok && plan.source == csw::Mode::unknown,
            "explicit recovery accepts interrupted source");
    if (count < csw::portable::max_sectors) {
        live[count * sector_size + 1] ^= 1;
        require(prepare(csw::Mode::stock, true) != csw::Error::ok && plan.count == 0,
                "unrelated corruption rejected before mapping");
    }
}

void reject_invalid() {
    Fixture fixture(5);
    csw::portable::Transaction transaction;
    const auto original = fixture.plan;
    const auto reject = [&] {
        require(transaction.open(reader(fixture.plan), reader(fixture.packed)) != csw::Error::ok &&
                    transaction.sector_count() == 0,
                "malformed descriptor rejected");
        fixture.plan = original;
    };
    put32(fixture.plan, 8, 37);
    reject();
    put32(fixture.plan, 12, os_end);
    reject();
    put32(fixture.plan, plan_header, 0);
    reject();
    put32(fixture.plan, plan_header, os_end);
    reject();
    put32(fixture.plan, plan_header + 4, os_start);
    reject();
    put32(fixture.plan, plan_header + 5 * 4, 0x80000);
    reject();
    fixture.plan.pop_back();
    reject();
    // Rehash intentionally malformed compact maps; structural checks must
    // reject them independently of the descriptor's archive digest.
    const auto packed = fixture.packed;
    fixture.packed[17] = 1;
    put_digest(fixture.plan, 92, fixture.packed);
    reject();
    fixture.packed = packed;
    fixture.packed[page_size - 1] = 1;
    put_digest(fixture.plan, 92, fixture.packed);
    reject();
    fixture.packed = packed;
    // A locally forged pair of valid-checksum endpoints still cannot change
    // protected bytes; hashes alone do not authorize those differences.
    fixture.localized[os_end - sector_size + 128] ^= 1;
    checksum_image(fixture.localized);
    fixture.encode();
    require(transaction.open(reader(fixture.plan), reader(fixture.packed)) == csw::Error::ok,
            "well-formed but prohibited archive");
    csw::Mode mode{};
    require(transaction.inspect(reader(fixture.stock), mode) == csw::Error::packet,
            "protected OS tail difference rejected");
    fixture.localized[os_end - sector_size + 128] ^= 1;
    checksum_image(fixture.localized);
    fixture.localized[checksum] ^= 1;
    fixture.encode();
    require(transaction.open(reader(fixture.plan), reader(fixture.packed)) == csw::Error::ok &&
                transaction.inspect(reader(fixture.stock), mode) == csw::Error::target,
            "invalid projected OS checksum rejected despite matching digest");
}
} // namespace

int main() {
    for (const auto count : {2u, 5u, 6u, 10u, 36u}) {
        roundtrip(count);
        mapped_roundtrip(count);
    }
    reject_invalid();
    std::cout << "Portable transaction tests passed\n";
}
