// SPDX-License-Identifier: GPL-3.0-only
#include "csw/split_session.hpp"
#include "csw/compact.hpp"
#include <algorithm>

namespace csw::compression {
namespace {
Reader span_reader(std::span<const std::uint8_t>& bytes) {
    return {&bytes, static_cast<std::uint32_t>(bytes.size()),
            [](void* c, std::uint32_t p, std::span<std::uint8_t> out) {
                const auto src = *static_cast<std::span<const std::uint8_t>*>(c);
                std::copy_n(src.begin() + p, out.size(), out.begin());
                return true;
            }};
}
bool digest_region(Reader raw, std::uint32_t base, std::uint32_t count, Digest& digest) {
    if (raw.size != profile::rom_size || base > raw.size || count > raw.size - base)
        return false;
    std::array<std::uint8_t, 512> bytes{};
    Sha256 h;
    for (std::uint32_t p = 0; p < count;) {
        const auto n = std::min<std::uint32_t>(count - p, static_cast<std::uint32_t>(bytes.size()));
        auto chunk = std::span(bytes).first(n);
        if (!raw.read(base + p, chunk))
            return false;
        h.update(chunk);
        p += n;
    }
    digest = h.finish();
    return true;
}
bool equal_at(Reader raw, std::uint32_t base, std::span<const std::uint8_t> bytes) {
    if (base > raw.size || bytes.size() > raw.size - base)
        return false;
    std::array<std::uint8_t, 256> live{};
    for (std::size_t p = 0; p < bytes.size();) {
        const auto n = std::min(live.size(), bytes.size() - p);
        auto chunk = std::span(live).first(n);
        if (!raw.read(base + static_cast<std::uint32_t>(p), chunk) ||
            !std::equal(chunk.begin(), chunk.end(), bytes.begin() + static_cast<std::ptrdiff_t>(p)))
            return false;
        p += n;
    }
    return true;
}
bool valid_mapping(Reader raw, MappedFile f) {
    if (f.base < profile::firmware_size || f.base % 2 || f.base > raw.size ||
        f.bytes.size() > raw.size - f.base || f.bytes.size() < 16)
        return false;
    std::uint32_t located = 0;
    return locate_storage_file(raw, span_reader(f.bytes), located) == Error::ok &&
           located == f.base;
}
bool disjoint(MappedFile a, MappedFile b) {
    return a.base + a.bytes.size() <= b.base || b.base + b.bytes.size() <= a.base;
}
bool snapshot(Reader raw, Digest& boot, Digest& os, Digest& storage) {
    return digest_region(raw, 0, profile::os_start, boot) && hash_firmware(raw, os) &&
           digest_region(raw, profile::firmware_size, profile::rom_size - profile::firmware_size,
                         storage);
}
} // namespace
void SplitSession::cancel() {
    ready_ = false;
    source_ = target_ = Mode::unknown;
}
Error SplitSession::prepare(Reader raw, Reader descriptor, MappedFile stock, MappedFile forward,
                            Reader language, Reader menu, ProjectionWorkspace& w, Mode target,
                            bool recovery, WorkProgress progress) {
    cancel();
    if ((target != Mode::unknown && target != Mode::stock && target != Mode::localized) ||
        (recovery && target == Mode::unknown))
        return Error::packet;
    auto e = plan_.open(descriptor);
    if (e != Error::ok)
        return e;
    // Count one scan of the protected regions and one OS projection. Recovery
    // also hashes the potentially damaged live OS to bind its exact state.
    // Mapping searches are not assigned fictitious progress.
    struct PreparationProgress {
        Reader raw;
        WorkProgress output;
        std::uint32_t total{}, done{}, projected{};
        void advance(std::uint32_t bytes) {
            const auto previous = done;
            done += bytes;
            if (previous / (32 * 1024u) != done / (32 * 1024u) || done == total)
                output.report(done, total);
        }
    } tracker{raw, progress, preparation_scan_bytes(recovery)};
    progress.report(0, tracker.total);
    Reader observed{&tracker, raw.size, [](void* c, std::uint32_t p, std::span<std::uint8_t> out) {
                        auto& t = *static_cast<PreparationProgress*>(c);
                        if (!t.raw.read(p, out))
                            return false;
                        t.advance(static_cast<std::uint32_t>(out.size()));
                        return true;
                    }};
    if (!digest_region(observed, 0, profile::os_start, boot_) ||
        !digest_region(observed, profile::firmware_size, profile::rom_size - profile::firmware_size,
                       storage_) ||
        (recovery && !hash_firmware(observed, os_)) || !valid_mapping(raw, stock) ||
        !valid_mapping(raw, forward) || !disjoint(stock, forward))
        return Error::source;
    Mode source = Mode::unknown;
    e = plan_.inspect(raw, stock.bytes, forward.bytes, w, source,
                      {&tracker, [](void* c, std::uint32_t done, std::uint32_t) {
                           auto& t = *static_cast<PreparationProgress*>(c);
                           t.advance(done - t.projected);
                           t.projected = done;
                       }});
    if (e != Error::ok)
        return e;
    if (target == Mode::unknown && source != Mode::unknown)
        target = source == Mode::stock ? Mode::localized : Mode::stock;
    if (target == Mode::unknown || (!recovery && (source == Mode::unknown || target == source)))
        return Error::firmware;
    if (target == Mode::localized && plan_.verify_resources(language, menu) != Error::ok)
        return Error::resource;
    // inspect() checked both projected hashes and compared every live OS byte
    // with the chosen endpoint. Reuse that digest for a normal operation.
    // execute() rechecks the entire live Flash after closing all BFile handles
    // and before the first write, so a second snapshot here adds no guarantee.
    if (!recovery)
        os_ = plan_.endpoint(source);
    stock_base_ = stock.base;
    stock_size_ = static_cast<std::uint32_t>(stock.bytes.size());
    forward_base_ = forward.base;
    forward_size_ = static_cast<std::uint32_t>(forward.bytes.size());
    source_ = source;
    target_ = target;
    ready_ = true;
    return Error::ok;
}
Error SplitSession::execute(Reader raw, MappedFile stock, MappedFile forward,
                            ProjectionWorkspace& w, SplitExecutor executor) {
    if (!ready_ || !executor.page) {
        cancel();
        return Error::packet;
    }
    const auto target = target_;
    cancel();
    Digest boot, os, storage;
    if (stock.base != stock_base_ || stock.bytes.size() != stock_size_ ||
        forward.base != forward_base_ || forward.bytes.size() != forward_size_ ||
        !snapshot(raw, boot, os, storage) || boot != boot_ || os != os_ || storage != storage_ ||
        !equal_at(raw, stock.base, stock.bytes) || !equal_at(raw, forward.base, forward.bytes))
        return Error::source;
    SplitRecovery src;
    if (!src.open(logical_file(stock.bytes), logical_file(forward.bytes)) ||
        src.page_count() != plan_.count() * 16)
        return Error::packet;
    const bool localized = target == Mode::localized;
    std::uint32_t done = 0;
    const auto total = plan_.count() * profile::sector_size;
    for (auto sector : plan_.order(target)) {
        bool erase = false, changed = false;
        // All 16 pages must be reconstructable and legal before erasing.
        for (std::uint32_t p = 0; p < 16; ++p) {
            if (!src.page(plan_.page_index(sector, p), localized, w.localized, w.delta) ||
                !raw.read(sector + p * static_cast<std::uint32_t>(page_bytes), w.stock))
                return Error::source;
            for (std::size_t i = 0; i < page_bytes; ++i) {
                changed |= w.stock[i] != w.localized[i];
                erase |= needs_erase(w.stock[i], w.localized[i]);
            }
        }
        if (!changed) {
            done += profile::sector_size;
            if (executor.progress)
                executor.progress(executor.context, false, done, total);
            continue;
        }
        for (std::uint32_t p = 0; p < 16; ++p) {
            if (!src.page(plan_.page_index(sector, p), localized, w.localized, w.delta))
                return Error::source;
            const auto e = executor.page(executor.context, sector, p, erase && p == 0, w.localized);
            if (e != Error::ok)
                return e;
            if (!equal_at(raw, sector + p * static_cast<std::uint32_t>(page_bytes), w.localized))
                return Error::target;
            done += static_cast<std::uint32_t>(page_bytes);
            if (executor.progress)
                executor.progress(executor.context, false, done, total);
        }
    }
    if (executor.progress)
        executor.progress(executor.context, true, 0, profile::os_size);
    // Hash the OS with bounded progress at safe read boundaries. The boot and
    // storage digests must still match before declaring final success.
    struct VerifyContext {
        Reader raw;
        SplitExecutor executor;
    } context{raw, executor};
    Reader firmware{&context, raw.size, [](void* c, std::uint32_t p, std::span<std::uint8_t> out) {
                        auto& ctx = *static_cast<VerifyContext*>(c);
                        if (ctx.executor.progress && p > profile::os_start && p % (32 * 1024u) == 0)
                            ctx.executor.progress(ctx.executor.context, true, p - profile::os_start,
                                                  profile::os_size);
                        return ctx.raw.read(p, out);
                    }};
    if (!digest_region(raw, 0, profile::os_start, boot) || !hash_firmware(firmware, os) ||
        !digest_region(raw, profile::firmware_size, profile::rom_size - profile::firmware_size,
                       storage) ||
        boot != boot_ || storage != storage_ || os != plan_.endpoint(target))
        return Error::target;
    if (executor.progress)
        executor.progress(executor.context, true, profile::os_size, profile::os_size);
    return Error::ok;
}
} // namespace csw::compression
