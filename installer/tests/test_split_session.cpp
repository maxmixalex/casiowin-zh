// SPDX-License-Identifier: GPL-3.0-only
#include "csw/split_session.hpp"
#include "portable_fixture.hpp"

namespace {
using namespace csw_test;
using csw::Error;
using csw::Mode;
namespace codec = csw::compression;
void put16(Bytes& b, std::size_t p, std::size_t value) {
    b[p] = static_cast<std::uint8_t>(value >> 8);
    b[p + 1] = static_cast<std::uint8_t>(value);
}
struct Writer {
    Bytes& live;
    unsigned calls{};
    std::uint32_t done{}, verified{};
    bool verifying{};
    static void progress(void* context, bool verify, std::uint32_t done, std::uint32_t total) {
        auto& self = *static_cast<Writer*>(context);
        require(done <= total, "progress overflow");
        if (verify) {
            require(total == os_end - os_start && done >= self.verified,
                    "verification progress regressed");
            self.verifying = true;
            self.verified = done;
        } else {
            require(!self.verifying && done >= self.done && done % page_size == 0,
                    "write progress invalid");
            self.done = done;
        }
    }
    static Error page(void* context, std::uint32_t sector, std::uint32_t index, bool erase,
                      std::span<const std::uint8_t, codec::page_bytes> bytes) {
        auto& self = *static_cast<Writer*>(context);
        require(sector >= os_start && sector < os_end && sector % sector_size == 0 && index < 16 &&
                    (!erase || index == 0),
                "invalid write boundary");
        if (erase)
            std::fill_n(self.live.begin() + sector, sector_size, 0xff);
        const auto pos = sector + index * page_size;
        for (std::size_t i = 0; i < bytes.size(); ++i) {
            require((self.live[pos + i] & bytes[i]) == bytes[i], "missing erase");
            self.live[pos + i] = bytes[i];
        }
        ++self.calls;
        return Error::ok;
    }
};
void run() {
    Fixture f(6);
    const auto count = f.sectors.size() * 16;
    const codec::PageSource source{&f, [](void* c, std::size_t i) {
                                       const auto& fixture = *static_cast<const Fixture*>(c);
                                       return std::span<const std::uint8_t>(fixture.stock)
                                           .subspan(fixture.sectors[i / 16] + (i % 16) * page_size,
                                                    page_size);
                                   }};
    codec::BackupLayout layout;
    std::array<std::uint8_t, codec::page_bytes> scratch{};
    std::array<std::uint16_t, codec::hash_slots> table{};
    struct Meter {
        std::uint32_t done{}, total{}, calls{};
        static void report(void* context, std::uint32_t done, std::uint32_t total) {
            auto& m = *static_cast<Meter*>(context);
            require(done >= m.done && done <= total && (!m.calls || m.total == total),
                    "invalid preparation progress");
            m.done = done;
            m.total = total;
            ++m.calls;
        }
    } measure;
    require(
        codec::measure_backup(source, count, layout, scratch, table, {&measure, Meter::report}) &&
            measure.done == count * codec::page_bytes && measure.calls == count + 1,
        "measure progress");
    Bytes backup;
    require(codec::write_backup(source, layout,
                                {&backup,
                                 [](void* c, std::span<const std::uint8_t> b) {
                                     auto& out = *static_cast<Bytes*>(c);
                                     out.insert(out.end(), b.begin(), b.end());
                                     return true;
                                 },
                                 layout.size},
                                scratch, table),
            "write backup");
    Bytes diff(16 + 6 * count, 0);
    constexpr std::string_view magic = "CSWDIF02";
    std::copy(magic.begin(), magic.end(), diff.begin());
    put16(diff, 8, count);
    for (std::size_t i = 0; i < count; ++i) {
        const auto start = f.sectors[i / 16] + (i % 16) * page_size;
        Bytes runs;
        for (std::size_t p = 0; p < page_size; ++p) {
            if (f.stock[start + p] != f.localized[start + p]) {
                const auto old = runs.size();
                runs.resize(old + 5);
                put16(runs, old, p);
                put16(runs, old + 2, 1);
                runs.back() = f.localized[start + p];
            }
        }
        if (!runs.empty()) {
            put16(diff, 16 + 6 * i, 1);
            put16(diff, 18 + 6 * i, runs.size());
            put16(diff, 20 + 6 * i, runs.size());
            diff.insert(diff.end(), runs.begin(), runs.end());
        }
    }
    put32(diff, 12, static_cast<std::uint32_t>(diff.size()));
    auto descriptor = f.plan;
    constexpr std::string_view desc_magic = "CSWSPL02";
    std::copy(desc_magic.begin(), desc_magic.end(), descriptor.begin());
    put32(descriptor, 16, static_cast<std::uint32_t>(diff.size()));
    put_digest(descriptor, 92, diff);
    Bytes bundle = descriptor;
    bundle.insert(bundle.end(), diff.begin(), diff.end());
    codec::PatchFile patch;
    codec::SplitPlan parsed;
    require(patch.open(reader(bundle)) == Error::ok &&
                patch.forward_offset() == descriptor.size() &&
                parsed.open(patch.descriptor()) == Error::ok &&
                parsed.verify_forward(patch.forward()) == Error::ok,
            "merged patch rejected");
    auto malformed = bundle;
    malformed.pop_back();
    require(patch.open(reader(malformed)) != Error::ok && patch.forward().size == 0,
            "truncated bundle accepted or stale reader retained");
    malformed = bundle;
    malformed[11] = 0xff;
    require(patch.open(reader(malformed)) != Error::ok, "invalid count accepted");
    malformed = bundle;
    malformed[descriptor.size()] ^= 1;
    require(patch.open(reader(malformed)) != Error::ok, "wrong payload header accepted");
    malformed = bundle;
    malformed.back() ^= 1;
    require(patch.open(reader(malformed)) == Error::ok &&
                parsed.open(patch.descriptor()) == Error::ok &&
                parsed.verify_forward(patch.forward()) != Error::ok,
            "corrupted forward payload authenticated");
    if (bundle.size() % 2) {
        malformed = bundle;
        malformed.push_back(0xff);
        require(patch.open(reader(malformed)) == Error::ok &&
                    parsed.verify_forward(patch.forward()) == Error::ok,
                "valid physical padding rejected");
        malformed.back() = 0;
        require(patch.open(reader(malformed)) != Error::ok, "noncanonical padding accepted");
    }
    malformed = bundle;
    malformed.insert(malformed.end(), {0xff, 0xff});
    require(patch.open(reader(malformed)) != Error::ok, "trailing data accepted");
    // Emulate even-length allocations, preserving the encoded logical size.
    if (backup.size() % 2)
        backup.push_back(0xff);
    if (diff.size() % 2)
        diff.push_back(0xff);
    auto live = f.stock;
    const auto a = os_end + 0x200, b = os_end + 0x20000;
    std::copy(backup.begin(), backup.end(), live.begin() + a);
    std::copy(descriptor.begin(), descriptor.end(), live.begin() + b);
    const auto forward_base = b + static_cast<std::uint32_t>(descriptor.size());
    std::copy(diff.begin(), diff.end(), live.begin() + forward_base);
    const auto original = live;
    auto localized = live;
    std::copy(f.localized.begin() + os_start, f.localized.begin() + os_end,
              localized.begin() + os_start);
    codec::ProjectionWorkspace workspace;
    codec::SplitSession session;
    const auto stock = [&] {
        return codec::MappedFile{a, std::span(live).subspan(a, backup.size())};
    };
    const auto forward = [&] {
        return codec::MappedFile{forward_base, std::span(live).subspan(forward_base, diff.size())};
    };
    Meter verification;
    const auto prepare = [&](Mode target = Mode::unknown, bool recovery = false) {
        verification = {};
        struct ReadCount {
            csw::Reader reader;
            std::uint32_t boot{}, os{};
        } reads{reader(live)};
        csw::Reader observed{&reads, rom_size,
                             [](void* c, std::uint32_t pos, std::span<std::uint8_t> out) {
                                 auto& r = *static_cast<ReadCount*>(c);
                                 const auto end = pos + static_cast<std::uint32_t>(out.size());
                                 const auto overlap = [&](std::uint32_t low, std::uint32_t high) {
                                     return std::min(end, high) > std::max(pos, low)
                                                ? std::min(end, high) - std::max(pos, low)
                                                : 0u;
                                 };
                                 r.boot += overlap(0, os_start);
                                 r.os += overlap(os_start, os_end);
                                 return r.reader.read(pos, out);
                             }};
        const auto error =
            session.prepare(observed, reader(descriptor), stock(), forward(),
                            target == Mode::stock ? csw::Reader{} : reader(f.language),
                            target == Mode::stock ? csw::Reader{} : reader(f.menu), workspace,
                            target, recovery, {&verification, Meter::report});
        if (error == Error::ok) {
            require(verification.done == codec::preparation_scan_bytes(recovery) &&
                        verification.total == verification.done && verification.calls > 2,
                    "preparation progress did not account for complete scans");
            require(reads.boot == os_start &&
                        reads.os == (recovery ? 2u : 1u) * (os_end - os_start),
                    "preparation re-read an already authenticated OS or boot region");
        }
        return error;
    };
    Writer writer{live};
    const auto execute = [&] {
        writer.done = writer.verified = 0;
        writer.verifying = false;
        return session.execute(reader(live), stock(), forward(), workspace,
                               {&writer, Writer::page, Writer::progress});
    };
    require(prepare(static_cast<Mode>(123)) == Error::packet, "invalid target accepted");
    require(prepare() == Error::ok && session.target() == Mode::localized, "prepare install");
    session.cancel();
    require(execute() != Error::ok && writer.calls == 0, "cancel wrote");
    // The retained pre-write guard must reject drift anywhere, including a
    // changed mapped archive whose span points at the modified live bytes.
    for (auto address : {0u, os_start + 0x100u, a + 24u, b + 24u, rom_size - 1u}) {
        require(prepare() == Error::ok, "prepare drift");
        live[address] ^= 1;
        require(execute() != Error::ok && writer.calls == 0, "drift wrote");
        live = original;
    }
    // Model a native file that has been split across physical allocations:
    // the logical BFile data is exact but no contiguous raw copy exists.
    const auto moved = a + static_cast<std::uint32_t>(backup.size() / 2);
    live[moved] ^= 1;
    require(session.prepare(reader(live), reader(descriptor), {a, backup}, forward(),
                            reader(f.language), reader(f.menu), workspace) == Error::source &&
                execute() != Error::ok && writer.calls == 0,
            "fragmented mapping admitted");
    live = original;
    require(prepare() == Error::ok && execute() == Error::ok && live == localized &&
                writer.done == f.sectors.size() * sector_size &&
                writer.verified == os_end - os_start,
            "install endpoint or verified progress");
    require(prepare(Mode::stock) == Error::ok && execute() == Error::ok && live == original,
            "uninstall endpoint");
    std::fill_n(live.begin() + f.sectors.front(), sector_size, 0xff);
    require(prepare() != Error::ok, "ordinary operation accepted damaged OS");
    require(prepare(Mode::stock, true) == Error::ok, "prepare explicit recovery");
    const auto calls_before = writer.calls;
    live[f.sectors.front() + 0x100] ^= 1;
    require(execute() != Error::ok && writer.calls == calls_before,
            "damaged OS changed after recovery preparation");
    live[f.sectors.front() + 0x100] ^= 1;
    require(prepare(Mode::stock, true) == Error::ok && execute() == Error::ok && live == original,
            "explicit recovery");
    live[a + 24] ^= 1;
    require(prepare() != Error::ok, "bad archive accepted");
}
} // namespace
int main() {
    run();
}
