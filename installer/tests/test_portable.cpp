// SPDX-License-Identifier: GPL-3.0-only
#include "portable_fixture.hpp"
#include "csw/portable_runtime.hpp"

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

void inspect_single_live_pass() {
    Fixture fixture(6);
    csw::portable::Transaction transaction;
    require(transaction.open(reader(fixture.plan), reader(fixture.packed)) == csw::Error::ok,
            "single-pass descriptor");
    struct Observed {
        const Bytes* bytes;
        std::uint32_t next = os_start;
        bool failed = false;
    };
    for (const auto* image : {&fixture.stock, &fixture.localized}) {
        Observed observed{image};
        csw::Reader raw{&observed, rom_size,
                        [](void* context, std::uint32_t offset, std::span<std::uint8_t> out) {
                            auto& state = *static_cast<Observed*>(context);
                            if (offset != state.next || out.size() > os_end - offset) {
                                state.failed = true;
                                return false;
                            }
                            std::copy_n(state.bytes->begin() + offset, out.size(), out.begin());
                            state.next += static_cast<std::uint32_t>(out.size());
                            return true;
                        }};
        csw::Mode mode = csw::Mode::unknown;
        require(transaction.inspect(raw, mode) == csw::Error::ok && !observed.failed &&
                    observed.next == os_end &&
                    mode == (image == &fixture.stock ? csw::Mode::stock : csw::Mode::localized),
                "inspection must read every live OS byte exactly once");
    }
    auto damaged = fixture.stock;
    damaged[fixture.sectors[0] + 0x100] ^= 0x80;
    csw::Mode mode = csw::Mode::stock;
    require(transaction.inspect(reader(damaged), mode) == csw::Error::ok &&
                mode == csw::Mode::unknown,
            "single-pass inspection must not identify a damaged touched sector");
    damaged[6 * sector_size + 0x100] ^= 1;
    require(transaction.inspect(reader(damaged), mode) != csw::Error::ok &&
                mode == csw::Mode::unknown,
            "single-pass inspection must reject unrelated OS damage");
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
    // Fail after the archive is authenticated, as the first destination
    // sector's pages are being assembled. A caller-owned output must not
    // expose even a partially populated plan on error.
    struct ReadFault {
        Bytes* image;
        std::uint32_t offset;
        unsigned reads{};
    } fault{&live, accepted.sectors.front().pages.front()};
    const csw::Reader failing{
        &fault, rom_size, [](void* opaque, std::uint32_t offset, std::span<std::uint8_t> out) {
            auto& state = *static_cast<ReadFault*>(opaque);
            if (offset == state.offset && out.size() == page_size && ++state.reads == 2) {
                return false;
            }
            std::copy_n(state.image->begin() + offset, out.size(), out.begin());
            return true;
        }};
    require(tx.prepare_mapped(failing, reader(fixture.language), reader(fixture.menu),
                              csw::Mode::localized, false, workspace, plan) == csw::Error::io &&
                fault.reads == 2 && plan == csw::portable::MappedPlan{},
            "partial mapped plan retained after IO failure");
    require(prepare(csw::Mode::localized) == csw::Error::ok && plan == accepted,
            "retry after incomplete mapping failed");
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

struct SessionProbe {
    Bytes* live{};
    const Bytes* expected{};
    std::uint32_t calls{}, written{}, verified{}, expected_total{};
    bool fail{}, no_write{}, corrupt_outside{};
};

csw::Error mock_page(void* opaque, const csw::SectorSource& sector, std::uint32_t page) {
    auto& state = *static_cast<SessionProbe*>(opaque);
    ++state.calls;
    if (state.fail) {
        return csw::Error::target;
    }
    if (state.no_write) {
        return csw::Error::ok;
    }
    auto& live = *state.live;
    if (page == 0 && sector.erase) {
        std::fill_n(live.begin() + sector.offset, sector_size, 0xff);
    }
    const auto offset = sector.offset + page * page_size;
    std::copy_n(live.begin() + sector.pages[page], page_size, live.begin() + offset);
    if (state.corrupt_outside) {
        live[0x80] ^= 1;
        state.corrupt_outside = false;
    }
    return csw::Error::ok;
}

void observe(void* opaque, csw::portable::Stage stage, std::uint32_t done, std::uint32_t total) {
    auto& state = *static_cast<SessionProbe*>(opaque);
    if (stage == csw::portable::Stage::verifying) {
        require(total == os_end - os_start && done >= state.verified && done <= total &&
                    state.written == state.expected_total,
                "invalid verification progress");
        if (done == total) {
            require(*state.live == *state.expected, "premature completed verification");
        }
        state.verified = done;
    } else {
        require(total == state.expected_total && done >= state.written && done <= total &&
                    done % page_size == 0 && done == state.calls * page_size,
                "progress ahead of verified pages");
        state.written = done;
    }
}

void session_roundtrip(std::uint32_t count) {
    Fixture fixture(count);
    auto live = fixture.stock;
    constexpr auto base = os_end + 2;
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + base);
    const auto stock = live;
    auto localized = fixture.localized;
    std::copy(live.begin() + os_end, live.end(), localized.begin() + os_end);
    csw::portable::Session session;
    csw::portable::Transaction scratch;
    std::array<std::uint8_t, page_size> workspace{};
    const auto prepare = [&] {
        return session.prepare(reader(live), reader(fixture.plan), reader(fixture.packed),
                               reader(fixture.language), reader(fixture.menu), workspace, scratch);
    };
    SessionProbe probe{&live, &localized, 0, 0, 0, count * sector_size};
    const auto executor = csw::portable::PageExecutor{&probe, mock_page, observe};
    require(prepare() == csw::Error::ok && session.mapping().source == csw::Mode::stock &&
                session.mapping().count == count && scratch.sector_count() == 0,
            "session auto-install releases the temporary parser");
    session.cancel();
    require(session.execute(reader(live), executor) != csw::Error::ok && probe.calls == 0,
            "cancelled session accepted");
    for (const auto address : {0u, os_start, base + 16, base + page_size, rom_size - 1}) {
        require(prepare() == csw::Error::ok, "session prepare for stale-source test");
        live[address] ^= 1;
        require(session.execute(reader(live), executor) == csw::Error::source && probe.calls == 0 &&
                    session.mapping().count == 0,
                "changed live image reached writer");
        live[address] ^= 1;
    }
    // The first target page containing data can differ, so a lying executor
    // must not advance past it or report final success.
    require(prepare() == csw::Error::ok, "session prepare for false readback");
    probe.no_write = true;
    require(session.execute(reader(live), executor) == csw::Error::target &&
                probe.written < probe.expected_total && probe.verified == 0 && live == stock,
            "false page acknowledgement advanced verification");
    probe = {&live, &localized, 0, 0, 0, count * sector_size};
    require(prepare() == csw::Error::ok, "session prepare for failure");
    probe.fail = true;
    require(session.execute(reader(live), executor) == csw::Error::target && probe.calls == 1 &&
                probe.written == 0 && probe.verified == 0 && live == stock,
            "failure advanced page cursor");
    probe = {&live, &localized, 0, 0, 0, count * sector_size};
    require(prepare() == csw::Error::ok, "session prepare normal install");
    // Inputs may be destroyed after preparation. Execution uses only live
    // flash, not the original Bfile-like callbacks or the descriptor object.
    const auto descriptor = fixture.plan;
    const auto archive = fixture.packed;
    fixture.plan.clear();
    fixture.packed.clear();
    require(session.execute(reader(live), executor) == csw::Error::ok && live == localized &&
                probe.written == probe.expected_total && probe.verified == os_end - os_start,
            "closed-file session install");
    require(session.execute(reader(live), executor) != csw::Error::ok,
            "consumed session executed again");
    fixture.plan = descriptor;
    fixture.packed = archive;
    // An invalid new preparation must invalidate the previous successful
    // parser state; restoring the files permits a completely fresh attempt.
    fixture.plan[0] ^= 1;
    require(prepare() == csw::Error::packet && session.mapping() == csw::portable::MappedPlan{} &&
                session.execute(reader(live), executor) != csw::Error::ok,
            "failed preparation retained a usable session");
    fixture.plan[0] ^= 1;
    probe = {&live, &stock, 0, 0, 0, count * sector_size};
    require(prepare() == csw::Error::ok && session.mapping().source == csw::Mode::localized &&
                session.execute(reader(live), executor) == csw::Error::ok && live == stock &&
                probe.verified == os_end - os_start,
            "session auto-uninstall");
    probe = {&live, &localized, 0, 0, 0, count * sector_size};
    probe.corrupt_outside = true;
    require(prepare() == csw::Error::ok &&
                session.execute(reader(live), executor) == csw::Error::target &&
                probe.verified < os_end - os_start,
            "outside-OS mutation reported success");
}

void uninstall_preserves_live_storage() {
    Fixture fixture(6);
    auto live = fixture.localized;
    constexpr auto base = os_end + 2;
    std::copy(fixture.packed.begin(), fixture.packed.end(), live.begin() + base);
    // This represents user data created or changed *after* installation.
    // Neither the stock OS digest nor the recovery archive binds old storage.
    std::fill_n(live.end() - 4096, 4096, 0x5a);
    auto expected = live;
    std::copy(fixture.stock.begin() + os_start, fixture.stock.begin() + os_end,
              expected.begin() + os_start);
    csw::portable::Session session;
    csw::portable::Transaction scratch;
    std::array<std::uint8_t, page_size> workspace{};
    // Uninstall must not read the optional translations at all. On a real
    // device, missing language files produce an empty reader.
    unsigned language_reads = 0;
    const csw::Reader inaccessible{&language_reads, 3,
                                   [](void* context, std::uint32_t, std::span<std::uint8_t>) {
                                       ++*static_cast<unsigned*>(context);
                                       return false;
                                   }};
    const auto prepare = [&] {
        return session.prepare(reader(live), reader(fixture.plan), reader(fixture.packed),
                               inaccessible, inaccessible, workspace, scratch);
    };
    SessionProbe probe{&live, &expected, 0, 0, 0, 6 * sector_size};
    const auto executor = csw::portable::PageExecutor{&probe, mock_page, observe};
    const auto localized = live;
    // A missing archive still blocks uninstall, without a write callback.
    std::fill_n(live.begin() + base, fixture.packed.size(), 0xff);
    require(prepare() == csw::Error::source && session.mapping().count == 0 &&
                session.execute(reader(live), executor) != csw::Error::ok && probe.calls == 0,
            "uninstall without a mapped recovery archive must reject");
    live = localized;
    require(prepare() == csw::Error::ok && session.mapping().target == csw::Mode::stock &&
                language_reads == 0,
            "uninstall must not require language resources");
    require(session.execute(reader(live), executor) == csw::Error::ok && live == expected &&
                probe.verified == os_end - os_start && language_reads == 0,
            "uninstall must preserve storage created after install");
    require(prepare() == csw::Error::resource && language_reads == 1 &&
                session.mapping().count == 0,
            "reinstallation without language resources must reject");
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
        session_roundtrip(count);
    }
    inspect_single_live_pass();
    uninstall_preserves_live_storage();
    reject_invalid();
    std::cout << "Portable transaction tests passed\n";
}
