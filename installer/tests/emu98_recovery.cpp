// SPDX-License-Identifier: GPL-3.0-only
// All operations below target private vectors in Emu98's TimedNor model.
#include "csw/image.hpp"
#include "csw/recovery.hpp"
#include "emu98/nor.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
using Bytes = std::vector<std::uint8_t>;
using Word = std::uint16_t;
using Offset = std::uint32_t;
using Cycle = std::uint64_t;
constexpr auto sector_size = csw::profile::sector_size;

void require(bool ok, const char* message) {
    if (!ok) {
        throw std::runtime_error(message);
    }
}

Bytes load(const std::filesystem::path& path, std::uint32_t size) {
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    require(input && input.tellg() == static_cast<std::streamoff>(size), "wrong input size");
    Bytes result(size);
    input.seekg(0);
    require(static_cast<bool>(input.read(reinterpret_cast<char*>(result.data()), size)),
            "input read failed");
    return result;
}

bool read(void* context, Offset offset, std::span<std::uint8_t> output) {
    const auto& data = *static_cast<const Bytes*>(context);
    std::copy_n(data.begin() + offset, output.size(), output.begin());
    return true;
}
csw::Reader view(Bytes& data) {
    return {&data, static_cast<Offset>(data.size()), read};
}

struct Operation {
    Offset offset;
    Word word;
    bool erase;
};

Word word_at(const Bytes& bytes, Offset offset) {
    return static_cast<Word>((static_cast<Word>(bytes[offset]) << 8) | bytes[offset + 1]);
}

std::vector<Operation> operations(const Bytes& source, const Bytes& target, Offset sector) {
    const auto first = source.begin() + sector;
    const auto last = first + sector_size;
    const bool erase =
        !std::equal(first, last, target.begin() + sector,
                    [](auto before, auto after) { return !csw::needs_erase(before, after); });
    std::vector<Operation> result;
    if (erase) {
        result.push_back({sector, 0xffff, true});
    }
    for (Offset offset = sector; offset < sector + sector_size; offset += 2) {
        const Word before = erase ? Word{0xffff} : word_at(source, offset);
        const Word after = word_at(target, offset);
        if (before != after) {
            result.push_back({offset, after, false});
        }
    }
    return result;
}

void issue(emu98::TimedNor& nor, Bytes& image, const Operation& op, Cycle now) {
    // Transactions to the virtual model only, not a physical flash driver.
    const auto unlock = [&] {
        nor.write(image, 0xaaa, 2, 0xaa, now);
        nor.write(image, 0x554, 2, 0x55, now);
    };
    unlock();
    nor.write(image, 0xaaa, 2, op.erase ? 0x80 : 0xa0, now);
    if (op.erase) {
        unlock();
    }
    nor.write(image, op.offset, 2, op.erase ? 0x30 : op.word, now);
    require(nor.status(now).busy, "NOR did not enter busy state");
}

void finish(emu98::TimedNor& nor, Bytes& image, Cycle& now) {
    now = nor.deadline();
    nor.advance(image, now);
    const auto status = nor.status(now);
    require(!status.busy && status.rejected == 0, "NOR completion failed");
}

unsigned cut_matrix(Bytes& source, Bytes& target, Bytes& archive, csw::Mode mode) {
    auto live = source;
    const auto& order =
        mode == csw::Mode::stock ? csw::profile::install_order : csw::profile::uninstall_order;
    emu98::TimedNor nor(emu98::NorProfile{});
    Cycle now = 0;
    unsigned cases = 0;
    for (const auto sector : order) {
        const auto ops = operations(live, target, sector);
        require(!ops.empty(), "empty sector transaction");
        const std::size_t first_program = ops.front().erase ? 1 : 0;
        for (std::size_t i = 0; i < ops.size(); ++i) {
            const bool cut_here = ops[i].erase || i == first_program ||
                                  i == first_program + (ops.size() - first_program) / 2 ||
                                  i + 1 == ops.size();
            if (cut_here) {
                for (const auto outcome : {emu98::CutOutcome::unchanged, emu98::CutOutcome::partial,
                                           emu98::CutOutcome::complete}) {
                    auto damaged = live;
                    emu98::TimedNor interrupted(emu98::NorProfile{});
                    issue(interrupted, damaged, ops[i], 0);
                    interrupted.cut(damaged, 1, outcome);
                    require(!interrupted.status(1).busy, "cut did not stop NOR");
                    Bytes output(source.size());
                    require(csw::recover_image(view(damaged), view(archive), mode, output) ==
                                    csw::Error::ok &&
                                output == source,
                            "rollback after power cut failed");
                    const auto other =
                        mode == csw::Mode::stock ? csw::Mode::localized : csw::Mode::stock;
                    require(csw::recover_image(view(damaged), view(archive), other, output) ==
                                    csw::Error::ok &&
                                output == target,
                            "roll-forward after power cut failed");
                    ++cases;
                }
            }
            issue(nor, live, ops[i], now);
            finish(nor, live, now);
        }
        require(std::equal(live.begin() + sector, live.begin() + sector + sector_size,
                           target.begin() + sector),
                "timed NOR sector readback failed");
    }
    require(live == target, "full timed NOR transaction mismatch");
    const auto status = nor.status(now);
    std::cout << (mode == csw::Mode::stock ? "install" : "uninstall") << ": " << cases
              << " power cuts, " << status.erases << " erases, " << status.programs
              << " word programs, no rejected commands\n";
    return cases;
}

void rejection_tests(Bytes& stock, Bytes& archive) {
    Bytes output(stock.size(), 0x5a);
    const auto sentinel = output;
    auto damaged = archive;
    damaged[csw::recovery_header_size + 1024] ^= 1;
    require(csw::recover_image(view(stock), view(damaged), csw::Mode::stock, output) !=
                    csw::Error::ok &&
                output == sentinel,
            "corrupt archive accepted or output modified");
    damaged = archive;
    damaged[0] ^= 1;
    require(csw::verify_recovery(view(stock), view(damaged)) == csw::Error::packet,
            "invalid header accepted");
    auto unrelated = stock;
    unrelated[0x1000] ^= 1;
    require(csw::recover_image(view(unrelated), view(archive), csw::Mode::stock, output) ==
                    csw::Error::ok &&
                output == unrelated,
            "Distinct Bootcode was not preserved");
    unrelated = stock;
    unrelated[0x20000] ^= 1;
    require(csw::verify_recovery(view(unrelated), view(archive)) != csw::Error::ok,
            "unrelated OS corruption accepted");
    damaged.pop_back();
    require(csw::verify_recovery(view(stock), view(damaged)) == csw::Error::packet,
            "truncated archive accepted");
    unrelated = stock;
    unrelated[csw::profile::firmware_size + 3] ^= 1;
    require(csw::recover_image(view(unrelated), view(archive), csw::Mode::stock, output) ==
                    csw::Error::ok &&
                output == unrelated,
            "current storage was not preserved");
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 3, "usage: emu98-recovery-tests OWNED_ROM RESOURCES");
        const std::filesystem::path resources(argv[2]);
        auto stock = load(argv[1], csw::profile::rom_size);
        auto language = load(resources / "ZH_CN.G1L", csw::profile::language_size);
        auto menu = load(resources / "ZH_MENU.G1N", csw::profile::menu_size);
        auto patch = load(resources / "ZH_PATCH.BIN", csw::profile::patch_size);
        Bytes localized(stock.size());
        require(csw::rehearse_image(view(stock), view(language), view(menu), view(patch),
                                    csw::Mode::stock, localized)
                        .error == csw::Error::ok,
                "initial localization failed");
        Bytes archive(csw::recovery_size), reverse(csw::recovery_size);
        require(csw::create_recovery(view(stock), view(language), view(menu), view(patch),
                                     archive) == csw::Error::ok &&
                    csw::create_recovery(view(localized), {}, {}, view(patch), reverse) ==
                        csw::Error::ok &&
                    archive == reverse,
                "archive not canonical");
        // The exact same reversible patch and archive must work for another
        // Product ID, without replacing any of that calculator's boot bytes.
        auto other = stock;
        for (std::uint32_t i = 0; i < csw::profile::device_id_size; ++i) {
            other[csw::profile::device_id_offset + i] ^= 0x5a;
        }
        other[0x1000] ^= 1;
        Bytes other_localized(other.size()), restored(other.size());
        require(csw::rehearse_image(view(other), view(language), view(menu), view(patch),
                                    csw::Mode::stock, other_localized)
                        .error == csw::Error::ok,
                "Another Product ID could not install");
        require(std::equal(other.begin(), other.begin() + sector_size, other_localized.begin()),
                "Installation modified another device's bootcode");
        require(csw::recover_image(view(other_localized), view(archive), csw::Mode::stock,
                                   restored) == csw::Error::ok &&
                    restored == other,
                "Recovery replaced another device's identity");
        require(csw::rehearse_image(view(other_localized), {}, {}, view(patch),
                                    csw::Mode::localized, restored)
                            .error == csw::Error::ok &&
                    restored == other,
                "Uninstall did not preserve another device's entire image");
        std::cout << "PASS: distinct Product ID, identical patch, exact restore\n";
        rejection_tests(stock, archive);
        const auto forward = cut_matrix(stock, localized, archive, csw::Mode::stock);
        const auto backward = cut_matrix(localized, stock, archive, csw::Mode::localized);
        require(load(argv[1], csw::profile::rom_size) == stock, "input ROM changed");
        std::cout << forward + backward << " interruption cases, " << 2 * (forward + backward)
                  << " exact complete-image recoveries\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
