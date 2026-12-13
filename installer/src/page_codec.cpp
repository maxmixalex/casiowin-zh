// SPDX-License-Identifier: GPL-3.0-only
#include "csw/page_codec.hpp"

namespace csw::compression {
namespace {
constexpr std::size_t min_match = 4;
constexpr std::size_t last_literals = 5;
constexpr std::size_t match_limit = 12;
constexpr std::uint16_t empty_slot = 0xffff;

std::size_t key(std::span<const std::uint8_t> in, std::size_t p) {
    const auto word = (std::uint32_t{in[p]} << 24) | (std::uint32_t{in[p + 1]} << 16) |
                      (std::uint32_t{in[p + 2]} << 8) | in[p + 3];
    return (word * 2654435761u) >> 22;
}

struct Output {
    std::span<std::uint8_t> data;
    std::size_t pos{};
    bool byte(std::uint8_t value) {
        if (pos == data.size()) {
            return false;
        }
        data[pos++] = value;
        return true;
    }
    bool extension(std::size_t length) {
        if (length < 15) {
            return true;
        }
        length -= 15;
        while (length >= 255) {
            if (!byte(255)) {
                return false;
            }
            length -= 255;
        }
        return byte(static_cast<std::uint8_t>(length));
    }
    bool sequence(std::span<const std::uint8_t> literals, std::size_t distance, std::size_t match) {
        const auto lit = literals.size() < 15 ? literals.size() : 15;
        const auto m = match < 15 ? match : 15;
        if (!byte(static_cast<std::uint8_t>((lit << 4) | m)) || !extension(literals.size())) {
            return false;
        }
        for (const auto value : literals) {
            if (!byte(value)) {
                return false;
            }
        }
        if (distance == 0) {
            return true;
        }
        return byte(static_cast<std::uint8_t>(distance & 255)) &&
               byte(static_cast<std::uint8_t>(distance >> 8)) && extension(match);
    }
};

bool extended(std::span<const std::uint8_t> input, std::size_t& pos, std::size_t& length) {
    if (length != 15) {
        return true;
    }
    while (pos < input.size()) {
        const auto value = input[pos++];
        if (value > max_block - length) {
            return false;
        }
        length += value;
        if (value != 255) {
            return true;
        }
    }
    return false;
}

std::size_t be16(std::span<const std::uint8_t> in, std::size_t pos) {
    return (std::size_t{in[pos]} << 8) | in[pos + 1];
}
} // namespace

std::size_t encode(std::span<const std::uint8_t> input, std::span<std::uint8_t> output,
                   std::span<std::uint16_t, hash_slots> scratch) {
    if (input.empty() || input.size() > max_block || output.empty()) {
        return 0;
    }
    for (auto& slot : scratch) {
        slot = empty_slot;
    }
    const auto capacity = output.size() < input.size() ? output.size() : input.size() - 1;
    Output out{output.first(capacity)};
    std::size_t anchor = 0, pos = 0;
    while (input.size() - pos >= match_limit) {
        const auto h = key(input, pos);
        const std::size_t candidate = scratch[h];
        scratch[h] = static_cast<std::uint16_t>(pos);
        if (candidate == empty_slot || candidate >= pos || input[candidate] != input[pos] ||
            input[candidate + 1] != input[pos + 1] || input[candidate + 2] != input[pos + 2] ||
            input[candidate + 3] != input[pos + 3]) {
            ++pos;
            continue;
        }
        // Standard LZ4 block restrictions: keep five terminal literals and
        // never start the last match in the final twelve input bytes.
        const auto limit = input.size() - last_literals - pos;
        std::size_t length = min_match;
        while (length < limit && input[candidate + length] == input[pos + length]) {
            ++length;
        }
        if (!out.sequence(input.subspan(anchor, pos - anchor), pos - candidate,
                          length - min_match)) {
            return 0;
        }
        const auto end = pos + length;
        // Update only the last two positions of a long match. This keeps
        // encoder work bounded even for pages filled with erased bytes.
        for (auto i = end - 2; i < end && input.size() - i >= min_match; ++i) {
            scratch[key(input, i)] = static_cast<std::uint16_t>(i);
        }
        pos = anchor = end;
    }
    return out.sequence(input.subspan(anchor), 0, 0) ? out.pos : 0;
}

bool decode(std::span<const std::uint8_t> input, std::span<std::uint8_t> output) {
    if (input.empty() || input.size() > max_block || output.empty() || output.size() > max_block) {
        return false;
    }
    std::size_t pos = 0, written = 0;
    while (pos < input.size()) {
        const auto token = input[pos++];
        std::size_t literals = token >> 4;
        if (!extended(input, pos, literals) || literals > input.size() - pos ||
            literals > output.size() - written) {
            return false;
        }
        for (std::size_t i = 0; i < literals; ++i) {
            output[written++] = input[pos++];
        }
        if (pos == input.size()) {
            // Last sequence must consist of literals only. Do not accept an
            // empty trailing token following a complete output.
            return (token & 15) == 0 && literals != 0 && written == output.size();
        }
        if (input.size() - pos < 2 || written == output.size()) {
            return false;
        }
        const auto distance = std::size_t{input[pos]} | (std::size_t{input[pos + 1]} << 8);
        pos += 2;
        std::size_t match = token & 15;
        if (distance == 0 || distance > written || !extended(input, pos, match) ||
            match + min_match > output.size() - written) {
            return false;
        }
        match += min_match;
        for (std::size_t i = 0; i < match; ++i) {
            output[written] = output[written - distance];
            ++written;
        }
    }
    return false;
}

bool apply_delta(std::span<std::uint8_t, page_bytes> page, Delta kind,
                 std::span<const std::uint8_t> replacement) {
    if (kind == Delta::unchanged) {
        return replacement.empty();
    }
    if (replacement.empty() || replacement.size() > max_block) {
        return false;
    }
    if (kind == Delta::mask) {
        if (replacement.size() <= mask_bytes) {
            return false;
        }
        std::size_t count = 0;
        for (std::size_t i = 0; i < page_bytes; ++i) {
            count += (replacement[i / 8] >> (i % 8)) & 1u;
        }
        if (count == 0 || count != replacement.size() - mask_bytes) {
            return false;
        }
        std::size_t pos = mask_bytes;
        for (std::size_t i = 0; i < page_bytes; ++i) {
            if (((replacement[i / 8] >> (i % 8)) & 1u) != 0) {
                page[i] = replacement[pos++];
            }
        }
        return true;
    }
    if (kind != Delta::runs) {
        return false;
    }
    std::size_t pos = 0, end = 0;
    while (pos < replacement.size()) {
        if (replacement.size() - pos < 4) {
            return false;
        }
        const auto start = be16(replacement, pos);
        const auto length = be16(replacement, pos + 2);
        pos += 4;
        if (start < end || start >= page_bytes || length == 0 || length > page_bytes - start ||
            length > replacement.size() - pos) {
            return false;
        }
        end = start + length;
        pos += length;
    }
    pos = 0;
    while (pos < replacement.size()) {
        const auto start = be16(replacement, pos);
        const auto length = be16(replacement, pos + 2);
        pos += 4;
        for (std::size_t i = 0; i < length; ++i) {
            page[start + i] = replacement[pos++];
        }
    }
    return true;
}
} // namespace csw::compression
