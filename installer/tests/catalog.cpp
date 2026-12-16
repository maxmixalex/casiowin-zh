// SPDX-License-Identifier: GPL-3.0-only
#include "csw/catalog.hpp"
#include <fstream>
#include <stdexcept>
#include <iterator>
#include <vector>
#include <filesystem>
#include <algorithm>
#include <iostream>
using namespace csw::catalog;
namespace fs = std::filesystem;
auto read_file(fs::path path) {
    std::ifstream f(path, std::ios::binary);
    if (!f)
        throw std::runtime_error(path.string());
    return std::vector<Byte>(std::istreambuf_iterator<char>(f), {});
}
csw::Digest hash_bytes(Bytes bytes) {
    csw::Sha256 sha;
    sha.update(bytes);
    return sha.finish();
}
int main(int argc, char** argv) {
    if (argc < 2 || argc > 3)
        return 1;
    auto data = read_file(argv[1]);
    unsigned cases = 0;
    for (Size pos = 8; pos + 153 <= data.size() && cases < data.at(7); pos += 153) {
        csw::Digest hash;
        std::copy_n(data.data() + pos, 32, hash.begin());
        auto e = lookup(data, hash);
        if (e.mode != csw::Mode::stock)
            return 1;
        for (unsigned f = 0; f < 2; f++) {
            std::vector<Byte> out(e.length(f));
            if (out.empty() || e.resource(f, e.length(f), Buffer(out).first(1)))
                return 12;
            for (Size p = 0; p < out.size(); p += page) {
                if (!e.resource(f, p,
                                Buffer(out).subspan(p, std::min<size_t>(page, out.size() - p))))
                    return 2;
            }
            if (!e.matches(f + 2, hash_bytes(out)))
                return 3;
        }
        std::array<Byte, page> buf{};
        if (e.overlay(0, buf) || e.overlay(end - page + 1, buf) || e.resource(2, 0, buf))
            return 13;
        // Refuse duplicate sectors, bootcode, storage and wrong checksum order.
        auto original = data[pos + 129];
        for (Byte invalid : {Byte{0}, Byte{37}, data[pos + 130], Byte{36}}) {
            data[pos + 129] = invalid;
            if (lookup(data, hash).row)
                return 14;
        }
        data[pos + 129] = original;
        ++cases;
    }
    if (cases != 51 || lookup(Bytes(data).first(50), {}).row)
        return 4;
    if (argc == 3) {
        cases = 0;
        std::vector<csw::Digest> seen;
        for (const auto& dir : fs::directory_iterator(argv[2])) {
            auto stock = read_file(dir.path() / "stock.bin");
            auto local = read_file(dir.path() / "localized.bin");
            if (stock.size() != 0x400000 || local.size() != stock.size())
                return 15;
            auto digest = [](const auto& x) {
                return hash_bytes(Bytes(x).subspan(sector, end - sector));
            };
            auto current = digest(stock);
            if (std::find(seen.begin(), seen.end(), current) != seen.end())
                return 16;
            seen.push_back(current);
            auto e = lookup(data, current);
            if (e.mode != csw::Mode::stock || lookup(data, digest(local)).row != e.row)
                return 5;
            std::vector<Byte> backup(e.backup_size());
            for (Size p = 1024; p < backup.size(); p += 1024) {
                auto src = e.source_at(p);
                if (!src || e.backup_at(src) != p)
                    return 10;
                std::copy_n(stock.data() + src, 1024, backup.data() + p);
            }
            auto image = stock;
            for (auto s : e.order())
                for (Size p = s * sector; p < (s + 1) * sector; p += page) {
                    auto src = e.backup_at(p);
                    if (src)
                        std::copy_n(backup.data() + src, page, image.data() + p);
                    else
                        std::fill_n(image.data() + p, page, 255);
                    if (!std::equal(image.data() + p, image.data() + p + page, stock.data() + p))
                        return 11;
                    if (!e.overlay(p, Buffer(image).subspan(p, page)))
                        return 6;
                }
            if (!std::equal(image.begin(), image.begin() + end, local.begin()))
                return 7;
            auto restore = lookup(data, digest(image));
            if (restore.mode != csw::Mode::localized)
                return 17;
            for (auto s : restore.order(true)) {
                for (Size p = s * sector; p < (s + 1) * sector; p += page) {
                    auto src = restore.backup_at(p);
                    if (src)
                        std::copy_n(backup.data() + src, page, image.data() + p);
                    else
                        std::fill_n(image.data() + p, page, 255);
                }
            }
            if (image != stock)
                return 8;
            ++cases;
        }
        if (cases != 51)
            return 9;
    }
    std::cout << cases << " profiles passed\n";
}
