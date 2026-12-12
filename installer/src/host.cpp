// SPDX-License-Identifier: GPL-3.0-only
#include "csw/image.hpp"
#include "csw/recovery.hpp"
#include "csw/compact.hpp"
#include "csw/portable.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace fs = std::filesystem;
namespace {
struct Buffer {
    std::vector<std::uint8_t> bytes;
    static bool read(void* context, std::uint32_t offset, std::span<std::uint8_t> output) {
        const auto& data = static_cast<const Buffer*>(context)->bytes;
        std::copy_n(data.begin() + offset, output.size(), output.begin());
        return true;
    }
    csw::Reader view() {
        return {this, static_cast<std::uint32_t>(bytes.size()), read};
    }
};

Buffer load(const fs::path& path, std::uint32_t size) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in || in.tellg() != static_cast<std::streamoff>(size)) {
        throw std::runtime_error("Unexpected file size or missing file: " + path.string());
    }
    Buffer buffer{std::vector<std::uint8_t>(size)};
    in.seekg(0);
    if (!in.read(reinterpret_cast<char*>(buffer.bytes.data()), size)) {
        throw std::runtime_error("Read failed: " + path.string());
    }
    return buffer;
}

Buffer optional_resource(const fs::path& path, std::uint32_t size) {
    // A missing/corrupt language file is allowed only when preflight determines
    // that the firmware is already localized. `preflight` enforces this rule.
    try {
        return load(path, size);
    } catch (const std::runtime_error&) {
        return {};
    }
}

void save_verified(const fs::path& path, std::span<const std::uint8_t> image) {
    std::ofstream out(path, std::ios::binary | std::ios::out);
    out.write(reinterpret_cast<const char*>(image.data()),
              static_cast<std::streamsize>(image.size()));
    out.close();
    if (!out) {
        throw std::runtime_error("Failed to save image");
    }
    const auto saved = load(path, static_cast<std::uint32_t>(image.size()));
    if (!std::equal(saved.bytes.begin(), saved.bytes.end(), image.begin(), image.end())) {
        throw std::runtime_error("Saved file readback mismatch");
    }
}

void save_new(const fs::path& directory, const char* name, std::span<const std::uint8_t> image) {
    if (!fs::create_directory(directory)) {
        throw std::runtime_error("Output directory must not exist");
    }
    try {
        save_verified(directory / name, image);
    } catch (...) {
        std::error_code ignored;
        fs::remove(directory / name, ignored);
        fs::remove(directory, ignored);
        throw;
    }
}

void package(const fs::path& output, const fs::path& addin_path, Buffer& rom, Buffer& language,
             Buffer& menu, Buffer& patch) {
    if (csw::profile::simulation_only) {
        throw std::runtime_error("Offline transaction profiles cannot package device Add-ins");
    }
    const auto name = addin_path.filename().string();
    if (name != "ZHINST.G1A" && name != "ZHUI.G1A") {
        throw std::runtime_error("Package requires a locally built ZHINST.G1A or ZHUI.G1A");
    }
    const auto size = fs::file_size(addin_path);
    if (size <= 512 || size > 128 * 1024) {
        throw std::runtime_error("Invalid Add-in size");
    }
    const auto addin = load(addin_path, static_cast<std::uint32_t>(size));
    const auto checked = csw::preflight(rom.view(), language.view(), menu.view(), patch.view());
    if (checked.error != csw::Error::ok || checked.plan.mode != csw::Mode::stock) {
        throw std::runtime_error("Package requires the audited stock ROM and complete resources");
    }
    std::vector<std::uint8_t> archive(csw::recovery_size);
    if (csw::create_recovery(rom.view(), language.view(), menu.view(), patch.view(), archive) !=
        csw::Error::ok) {
        throw std::runtime_error("Recovery archive verification failed");
    }
    Buffer packed{std::vector<std::uint8_t>(csw::compact_max_size)};
    std::uint32_t written{};
    if (csw::compact_recovery(archive, packed.bytes, written) != csw::Error::ok) {
        throw std::runtime_error("Compact archive generation failed");
    }
    packed.bytes.resize(written);
    csw::CompactRecovery decoded;
    if (decoded.open(packed.view()) != csw::Error::ok ||
        !csw::verify(packed.view(), csw::profile::packed_size, csw::profile::packed_sha256) ||
        csw::verify_recovery(rom.view(), decoded.reader()) != csw::Error::ok) {
        throw std::runtime_error("Compact archive verification failed");
    }
    if (!fs::create_directory(output)) {
        throw std::runtime_error("Output directory must not exist");
    }
    try {
        fs::create_directory(output / "device");
        fs::create_directory(output / "backup");
        save_verified(output / "device" / name, addin.bytes);
        save_verified(output / "device" / "ZH_CN.G1L", language.bytes);
        save_verified(output / "device" / "ZH_MENU.G1N", menu.bytes);
        save_verified(output / "device" / "ZH_PAGE.BIN", packed.bytes);
        save_verified(output / "backup" / "stock.bin", rom.bytes);
        save_verified(output / "backup" / "recovery.bin", archive);
    } catch (...) {
        std::error_code ignored;
        for (const auto& file :
             {output / "device" / name, output / "device" / "ZH_CN.G1L",
              output / "device" / "ZH_MENU.G1N", output / "device" / "ZH_PAGE.BIN",
              output / "backup" / "stock.bin", output / "backup" / "recovery.bin"}) {
            fs::remove(file, ignored);
        }
        fs::remove(output / "device", ignored);
        fs::remove(output / "backup", ignored);
        fs::remove(output, ignored);
        throw;
    }
    std::cout << "Four device files, separate complete local backup. "
              << "This is a private test package, not a physical-device release.\n";
}

const char* mode_name(csw::Mode mode) {
    return mode == csw::Mode::stock ? "stock" : "localized";
}

// Generic local transaction: no hardware writer, no fixed OS digest whitelist.
// The descriptor is generated alongside the private archive by portable_package.
Buffer load_bounded(const fs::path& path, std::uint32_t maximum) {
    const auto size = fs::file_size(path);
    if (size == 0 || size > maximum) {
        throw std::runtime_error("Invalid portable transaction file size: " + path.string());
    }
    return load(path, static_cast<std::uint32_t>(size));
}

int portable_run(std::string_view action, int argc, char** argv) {
    const bool check = action == "portable-check";
    const bool apply = action == "portable-apply";
    const bool undo = action == "portable-undo";
    const bool recover_stock = action == "portable-recover-stock";
    const bool recover_localized = action == "portable-recover-localized";
    if ((check && argc != 4) || (!check && argc != 5) ||
        !(check || apply || undo || recover_stock || recover_localized)) {
        throw std::runtime_error("Unknown portable command or wrong argument count");
    }
    const fs::path rom_path = argv[2];
    const fs::path folder = argv[3];
    auto current = load(rom_path, csw::profile::rom_size);
    auto plan = load_bounded(folder / "host-plan.bin", csw::portable::max_plan_size);
    auto packed = load_bounded(folder / "ZH_PAGE.BIN", csw::portable::max_archive_size);
    csw::portable::Transaction transaction;
    auto error = transaction.open(plan.view(), packed.view());
    csw::Mode mode = csw::Mode::unknown;
    if (error == csw::Error::ok) {
        error = transaction.inspect(current.view(), mode);
    }
    if (error != csw::Error::ok) {
        throw std::runtime_error(csw::message(error));
    }
    if (apply || recover_localized || (check && mode == csw::Mode::stock)) {
        auto language = load_bounded(folder / "ZH_CN.G1L", csw::profile::rom_size);
        auto menu = load_bounded(folder / "ZH_MENU.G1N", csw::profile::rom_size);
        if (transaction.verify_resources(language.view(), menu.view()) != csw::Error::ok) {
            throw std::runtime_error(csw::message(csw::Error::resource));
        }
    }
    if (check) {
        std::cout << "Offline portable transaction: "
                  << (mode == csw::Mode::unknown ? "recoverable" : mode_name(mode)) << ", "
                  << transaction.sector_count() << " sectors, " << transaction.archive_size()
                  << " bytes. No writes.\n";
        return 0;
    }
    if ((apply && mode != csw::Mode::stock) || (undo && mode != csw::Mode::localized)) {
        throw std::runtime_error(
            "Wrong source state; use explicit offline recovery if interrupted");
    }
    const auto target = apply || recover_localized ? csw::Mode::localized : csw::Mode::stock;
    std::vector<std::uint8_t> image(csw::profile::rom_size);
    error = transaction.restore(current.view(), target, image);
    if (error != csw::Error::ok) {
        throw std::runtime_error(csw::message(error));
    }
    if (load(rom_path, csw::profile::rom_size).bytes != current.bytes ||
        load(folder / "host-plan.bin", static_cast<std::uint32_t>(plan.bytes.size())).bytes !=
            plan.bytes ||
        load(folder / "ZH_PAGE.BIN", static_cast<std::uint32_t>(packed.bytes.size())).bytes !=
            packed.bytes) {
        throw std::runtime_error("Input changed during portable transaction");
    }
    save_new(argv[4], "flash.bin", image);
    std::cout << "Offline portable image verified: " << mode_name(target)
              << ". No physical device access.\n";
    return 0;
}

int run(int argc, char** argv) {
    if (argc < 4) {
        throw std::runtime_error(
            "Usage: casiowin-installer check ROM RESOURCES\n"
            "       casiowin-installer apply|undo|backup ROM RESOURCES NEW_DIRECTORY\n"
            "       casiowin-installer recover-stock|recover-localized ROM ARCHIVE NEW_DIRECTORY\n"
            "       casiowin-installer compact ROM ARCHIVE NEW_DIRECTORY\n"
            "       casiowin-installer package ROM RESOURCES ADDIN NEW_DIRECTORY\n"
            "       casiowin-installer portable-check ROM PACKAGE\n"
            "       casiowin-installer portable-apply|portable-undo ROM PACKAGE NEW_DIRECTORY\n"
            "       casiowin-installer portable-recover-stock|portable-recover-localized ROM "
            "PACKAGE NEW_DIRECTORY");
    }
    const std::string_view action = argv[1];
    if (action.starts_with("portable-")) {
        return portable_run(action, argc, argv);
    }
    const bool recover = action == "recover-stock" || action == "recover-localized";
    if (!((action == "package" && argc == 6) || (action == "check" && argc == 4) ||
          ((action == "apply" || action == "undo" || action == "backup" || action == "compact" ||
            recover) &&
           argc == 5))) {
        throw std::runtime_error("Unknown command or wrong argument count");
    }
    const fs::path rom_path = argv[2];
    const fs::path resources = argv[3];
    auto rom = load(rom_path, csw::profile::rom_size);
    if (action == "compact") {
        auto archive = load(resources, csw::recovery_size);
        const auto verified = csw::verify_recovery(rom.view(), archive.view());
        if (verified != csw::Error::ok) {
            throw std::runtime_error(csw::message(verified));
        }
        Buffer packed{std::vector<std::uint8_t>(csw::compact_max_size)};
        std::uint32_t written{};
        const auto encoded = csw::compact_recovery(archive.bytes, packed.bytes, written);
        if (encoded != csw::Error::ok) {
            throw std::runtime_error(csw::message(encoded));
        }
        packed.bytes.resize(written);
        csw::CompactRecovery decoded;
        if (decoded.open(packed.view()) != csw::Error::ok ||
            csw::verify_recovery(rom.view(), decoded.reader()) != csw::Error::ok) {
            throw std::runtime_error("Compact archive verification failed");
        }
        if (load(rom_path, csw::profile::rom_size).bytes != rom.bytes ||
            load(resources, csw::recovery_size).bytes != archive.bytes) {
            throw std::runtime_error("Input changed during archive compaction");
        }
        save_new(argv[4], "ZH_PAGE.BIN", packed.bytes);
        std::cout << "Private compact recovery: " << decoded.unique_pages() << "/"
                  << csw::logical_pages << " pages, " << written << " bytes.\n";
        return 0;
    }
    if (recover) {
        const auto archive_size = fs::file_size(resources);
        if (archive_size != csw::recovery_size &&
            (archive_size < csw::compact_header_size + csw::page_size ||
             archive_size > csw::compact_max_size)) {
            throw std::runtime_error("Invalid recovery archive size");
        }
        auto archive = load(resources, static_cast<std::uint32_t>(archive_size));
        auto reader = archive.view();
        csw::CompactRecovery decoded;
        if (archive_size != csw::recovery_size) {
            if (decoded.open(reader) != csw::Error::ok) {
                throw std::runtime_error("Invalid compact recovery archive");
            }
            reader = decoded.reader();
        }
        std::vector<std::uint8_t> image(csw::profile::rom_size);
        const auto target = action == "recover-stock" ? csw::Mode::stock : csw::Mode::localized;
        const auto result = csw::recover_image(rom.view(), reader, target, image);
        if (result != csw::Error::ok) {
            throw std::runtime_error(csw::message(result));
        }
        if (load(rom_path, csw::profile::rom_size).bytes != rom.bytes ||
            load(resources, static_cast<std::uint32_t>(archive_size)).bytes != archive.bytes) {
            throw std::runtime_error("Input changed during recovery");
        }
        save_new(argv[4], "flash.bin", image);
        std::cout << "Offline recovery verified: " << mode_name(target)
                  << " firmware. No physical device access.\n";
        return 0;
    }
    auto language = optional_resource(resources / "ZH_CN.G1L", csw::profile::language_size);
    auto menu = optional_resource(resources / "ZH_MENU.G1N", csw::profile::menu_size);
    auto patch = load(resources / "ZH_PATCH.BIN", csw::profile::patch_size);
    if (action == "package") {
        package(argv[5], argv[4], rom, language, menu, patch);
        return 0;
    }
    if (action == "check") {
        const auto result = csw::preflight(rom.view(), language.view(), menu.view(), patch.view());
        if (result.error != csw::Error::ok) {
            throw std::runtime_error(csw::message(result.error));
        }
        std::cout << "Verified: " << mode_name(result.plan.mode) << " firmware; no writes\n";
        return 0;
    }
    if (action == "backup") {
        std::vector<std::uint8_t> archive(csw::recovery_size);
        const auto result =
            csw::create_recovery(rom.view(), language.view(), menu.view(), patch.view(), archive);
        if (result != csw::Error::ok) {
            throw std::runtime_error(csw::message(result));
        }
        if (load(rom_path, csw::profile::rom_size).bytes != rom.bytes) {
            throw std::runtime_error("Input changed during archive creation");
        }
        save_new(argv[4], "recovery.bin", archive);
        std::cout << "Local sector archive verified against both firmware endpoints; "
                     "keep it private.\n";
        return 0;
    }
    std::vector<std::uint8_t> image(csw::profile::rom_size);
    const auto expected = action == "apply" ? csw::Mode::stock : csw::Mode::localized;
    const auto result = csw::rehearse_image(rom.view(), language.view(), menu.view(), patch.view(),
                                            expected, image);
    if (result.error != csw::Error::ok) {
        throw std::runtime_error(csw::message(result.error));
    }
    if (load(rom_path, csw::profile::rom_size).bytes != rom.bytes) {
        throw std::runtime_error("Input changed during the transaction");
    }
    save_new(argv[4], "flash.bin", image);
    std::cout << "Offline image verified: " << result.sectors << " sectors, " << result.erased
              << " simulated erases. No physical device access.\n";
    return 0;
}
} // namespace

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception& error) {
        std::cerr << "casiowin-installer: " << error.what() << '\n';
        return 1;
    }
}
