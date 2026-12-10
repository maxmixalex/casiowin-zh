// Emulator-only test adapter; not a physical calculator transport.
#include "emu98/machine.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>

std::vector<emu98::u8> load(const char* path) {
    std::ifstream f(path, std::ios::binary);
    if (!f)
        throw std::runtime_error("input file unavailable");
    return {std::istreambuf_iterator<char>(f), {}};
}

int main(int argc, char** argv) {
    try {
        if (argc != 5)
            throw std::runtime_error("usage: stage ROM RESOURCE OUT FACTORY_EXIT_0_OR_1");
        if (std::filesystem::exists(argv[3]))
            throw std::runtime_error("output exists");
        const std::string_view factory(argv[4]);
        if (factory != "0" && factory != "1")
            throw std::runtime_error("invalid factory option");
        const auto name = std::filesystem::path(argv[2]).filename().string();
        if (!name.ends_with(".G1N") && !name.ends_with(".G1L"))
            throw std::runtime_error("research adapter accepts native language resources only");
        auto rom = load(argv[1]);
        const std::array files{emu98::StorageFile{name, load(argv[2])}};
        auto out = emu98::Machine::stage_files_bfile(rom, files, {}, 128 * 1024,
                                                   emu98::gii_q0.id, factory == "1");
        std::ofstream f(argv[3], std::ios::binary);
        f.write(reinterpret_cast<const char*>(out.data()), out.size());
        if (!f)
            throw std::runtime_error("output write failed");
        std::cout << "verified staged file and cold readback\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
