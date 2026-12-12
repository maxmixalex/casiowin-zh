// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "csw/portable.hpp"

#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <string_view>
#include <vector>

namespace csw_test {
using Bytes = std::vector<std::uint8_t>;
constexpr std::uint32_t rom_size = csw::profile::rom_size;
constexpr std::uint32_t os_start = csw::profile::os_start;
constexpr std::uint32_t os_end = csw::profile::firmware_size;
constexpr std::uint32_t sector_size = csw::profile::sector_size;
constexpr std::uint32_t page_size = csw::page_size;
constexpr std::uint32_t checksum = csw::profile::checksum_offset;
constexpr std::uint32_t plan_header = csw::portable::plan_header_size;

inline void require(bool condition, std::string_view message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}

inline csw::Reader reader(Bytes& data) {
    return {&data, static_cast<std::uint32_t>(data.size()),
            [](void* context, std::uint32_t offset, std::span<std::uint8_t> out) {
                const auto& bytes = *static_cast<Bytes*>(context);
                std::copy_n(bytes.begin() + offset, out.size(), out.begin());
                return true;
            }};
}

inline void put32(Bytes& data, std::uint32_t offset, std::uint32_t value) {
    for (std::uint32_t i = 0; i < 4; ++i) {
        data[offset + i] = static_cast<std::uint8_t>(value >> (24 - 8 * i));
    }
}

inline void checksum_image(Bytes& image) {
    std::uint32_t sum = 0;
    for (auto i = os_start; i < checksum; ++i) {
        sum += image[i];
    }
    put32(image, checksum, sum);
}

inline void put_digest(Bytes& data, std::uint32_t offset, std::span<const std::uint8_t> bytes) {
    csw::Sha256 hash;
    hash.update(bytes);
    const auto digest = hash.finish();
    std::copy(digest.begin(), digest.end(), data.begin() + offset);
}

struct Fixture {
    Bytes stock = Bytes(rom_size, 0xff);
    Bytes localized, packed, plan;
    Bytes language{1, 2, 3}, menu{4, 5, 6};
    std::vector<std::uint32_t> sectors;

    explicit Fixture(std::uint32_t count) {
        constexpr std::string_view signature = "CASIOWIN";
        std::copy(signature.begin(), signature.end(), stock.begin() + os_start);
        checksum_image(stock);
        localized = stock;
        for (std::uint32_t i = 1; i < count; ++i) {
            sectors.push_back(i * sector_size);
            localized[i * sector_size + 0x100] = static_cast<std::uint8_t>(i);
        }
        sectors.push_back(os_end - sector_size);
        checksum_image(localized);
        encode();
    }

    void encode() {
        const auto count = static_cast<std::uint32_t>(sectors.size());
        packed = Bytes(page_size, 0);
        constexpr std::string_view page_magic = "CSWPAGE1";
        std::copy(page_magic.begin(), page_magic.end(), packed.begin());
        put32(packed, 8, count * 32);
        std::uint32_t logical = 0, unique = 0;
        for (const auto sector : sectors) {
            for (const auto* endpoint : {&stock, &localized}) {
                for (std::uint32_t pos = 0; pos < sector_size; pos += page_size) {
                    const auto first = endpoint->begin() + sector + pos;
                    std::uint32_t index = 0;
                    for (; index < unique; ++index) {
                        if (std::equal(first, first + page_size,
                                       packed.begin() + page_size * (index + 1))) {
                            break;
                        }
                    }
                    if (index == unique) {
                        packed.insert(packed.end(), first, first + page_size);
                        ++unique;
                    }
                    packed[16 + 2 * logical] = static_cast<std::uint8_t>(index >> 8);
                    packed[17 + 2 * logical] = static_cast<std::uint8_t>(index);
                    ++logical;
                }
            }
        }
        put32(packed, 12, unique);
        plan = Bytes(plan_header + count * 8, 0);
        constexpr std::string_view plan_magic = "CSWOFF01";
        std::copy(plan_magic.begin(), plan_magic.end(), plan.begin());
        put32(plan, 8, count);
        put32(plan, 12, os_end - sector_size);
        put32(plan, 16, static_cast<std::uint32_t>(packed.size()));
        put32(plan, 20, static_cast<std::uint32_t>(language.size()));
        put32(plan, 24, static_cast<std::uint32_t>(menu.size()));
        put_digest(plan, 28, std::span(stock).subspan(os_start, os_end - os_start));
        put_digest(plan, 60, std::span(localized).subspan(os_start, os_end - os_start));
        put_digest(plan, 92, packed);
        put_digest(plan, 124, language);
        put_digest(plan, 156, menu);
        for (std::uint32_t i = 0; i < count; ++i) {
            put32(plan, plan_header + i * 4, sectors[i]);
            const auto reverse = i == count - 1 ? i : count - i - 2;
            put32(plan, plan_header + (count + i) * 4, sectors[reverse]);
        }
    }
};

} // namespace csw_test
