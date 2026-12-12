// SPDX-License-Identifier: GPL-3.0-only
#include "csw/portable_runtime.hpp"

#include <algorithm>

namespace csw::portable {
namespace {
bool digest_region(Reader raw, std::uint32_t base, std::uint32_t size, Digest& result,
                   PageExecutor executor = {}) {
    if (raw.size != profile::rom_size || base > raw.size || size > raw.size - base) {
        return false;
    }
    std::array<std::uint8_t, 1024> buffer{};
    Sha256 hash;
    for (std::uint32_t pos = 0; pos < size;) {
        const auto count = std::min(size - pos, static_cast<std::uint32_t>(buffer.size()));
        auto bytes = std::span(buffer).first(count);
        if (!raw.read(base + pos, bytes)) {
            return false;
        }
        hash.update(bytes);
        pos += count;
        if (executor.progress && pos < size && pos % (32u * 1024u) == 0) {
            executor.progress(executor.context, Stage::verifying, pos, size);
        }
    }
    result = hash.finish();
    return true;
}

bool same_page(Reader raw, std::uint32_t a, std::uint32_t b) {
    std::array<std::uint8_t, 256> x{}, y{};
    for (std::uint32_t pos = 0; pos < page_size; pos += x.size()) {
        if (!raw.read(a + pos, x) || !raw.read(b + pos, y) || x != y) {
            return false;
        }
    }
    return true;
}

void notify(PageExecutor executor, Stage stage, std::uint32_t done, std::uint32_t total) {
    if (executor.progress) {
        executor.progress(executor.context, stage, done, total);
    }
}
} // namespace

void Session::cancel() {
    ready_ = false;
    plan_.clear();
}

Error Session::prepare(Reader raw, Reader descriptor, Reader archive, Reader language, Reader menu,
                       std::span<std::uint8_t> workspace, Transaction& scratch) {
    cancel();
    scratch.close();
    struct CloseScratch {
        Transaction& transaction;
        ~CloseScratch() {
            transaction.close();
        }
    } close{scratch};
    // Bind all live bytes before opening the file-backed descriptor. In
    // particular, close-induced or confirmation-time storage changes must
    // never leave an apparently accepted stale physical mapping.
    if (!digest_region(raw, 0, profile::os_start, boot_) ||
        !digest_region(raw, profile::os_start, profile::os_size, os_) ||
        !digest_region(raw, profile::firmware_size, profile::rom_size - profile::firmware_size,
                       storage_)) {
        return Error::io;
    }
    auto error = scratch.open(descriptor, archive);
    if (error == Error::ok) {
        error = scratch.prepare_normal(raw, language, menu, workspace, plan_);
    }
    if (error != Error::ok) {
        cancel();
        return error;
    }
    if (scratch.endpoint_digest(plan_.source) != os_) {
        cancel();
        return Error::source;
    }
    target_ = scratch.endpoint_digest(plan_.target);
    ready_ = true;
    return Error::ok;
}

Error Session::execute(Reader raw, PageExecutor executor) {
    if (!ready_ || executor.write == nullptr) {
        cancel();
        return Error::packet;
    }
    // Consume the session even on a failed precondition; never retry a stale
    // cursor after a write failure or a reset.
    ready_ = false;
    Digest boot{}, os{}, storage{};
    const auto outside_unchanged = [&] {
        return digest_region(raw, 0, profile::os_start, boot) && boot == boot_ &&
               digest_region(raw, profile::firmware_size,
                             profile::rom_size - profile::firmware_size, storage) &&
               storage == storage_;
    };
    if (!outside_unchanged() || !digest_region(raw, profile::os_start, profile::os_size, os) ||
        os != os_) {
        cancel();
        return Error::source;
    }
    const auto total = plan_.count * profile::sector_size;
    std::uint32_t done = 0;
    for (std::uint32_t i = 0; i < plan_.count; ++i) {
        const auto& sector = plan_.sectors[i];
        notify(executor, sector.erase ? Stage::preparing : Stage::writing, done, total);
        for (std::uint32_t page = 0; page < pages_per_sector; ++page) {
            const auto error = executor.write(executor.context, sector, page);
            if (error != Error::ok ||
                !same_page(raw, sector.offset + page * page_size, sector.pages[page])) {
                cancel();
                return error != Error::ok ? error : Error::target;
            }
            done += page_size;
            notify(executor, Stage::writing, done, total);
        }
    }
    notify(executor, Stage::verifying, 0, profile::os_size);
    const bool verified = digest_region(raw, profile::os_start, profile::os_size, os, executor) &&
                          os == target_ && outside_unchanged();
    if (verified) {
        notify(executor, Stage::verifying, profile::os_size, profile::os_size);
    }
    cancel();
    return verified ? Error::ok : Error::target;
}
} // namespace csw::portable
