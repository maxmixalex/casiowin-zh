// SPDX-License-Identifier: GPL-3.0-only
#include "csw/image.hpp"
#include "csw/recovery.hpp"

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

void save_new(const fs::path& directory, const char* name, std::span<const std::uint8_t> image) {
    if (!fs::create_directory(directory)) {
        throw std::runtime_error("Output directory must not exist");
    }
    const auto path = directory / name;
    try {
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
    } catch (...) {
        std::error_code ignored;
        fs::remove(path, ignored);
        fs::remove(directory, ignored);
        throw;
    }
}

const char* mode_name(csw::Mode mode) {
    return mode == csw::Mode::stock ? "stock" : "localized";
}

int run(int argc, char** argv) {
    if (argc < 4) {
        throw std::runtime_error(
            "Usage: casiowin-installer check ROM RESOURCES\n"
            "       casiowin-installer apply|undo|backup ROM RESOURCES NEW_DIRECTORY\n"
            "       casiowin-installer recover-stock|recover-localized ROM ARCHIVE NEW_DIRECTORY");
    }
    const std::string_view action = argv[1];
    const bool recover = action == "recover-stock" || action == "recover-localized";
    if (!((action == "check" && argc == 4) ||
          ((action == "apply" || action == "undo" || action == "backup" || recover) &&
           argc == 5))) {
        throw std::runtime_error("Unknown command or wrong argument count");
    }
    const fs::path rom_path = argv[2];
    const fs::path resources = argv[3];
    auto rom = load(rom_path, csw::profile::rom_size);
    if (recover) {
        auto archive = load(resources, csw::recovery_size);
        std::vector<std::uint8_t> image(csw::profile::rom_size);
        const auto target = action == "recover-stock" ? csw::Mode::stock : csw::Mode::localized;
        const auto result = csw::recover_image(rom.view(), archive.view(), target, image);
        if (result != csw::Error::ok) {
            throw std::runtime_error(csw::message(result));
        }
        if (load(rom_path, csw::profile::rom_size).bytes != rom.bytes ||
            load(resources, csw::recovery_size).bytes != archive.bytes) {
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
