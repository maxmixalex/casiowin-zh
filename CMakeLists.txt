# SPDX-License-Identifier: GPL-3.0-only
cmake_minimum_required(VERSION 3.20)
project(casiowin-zh LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
if(MSVC)
    add_compile_options($<$<COMPILE_LANGUAGE:CXX>:/utf-8>)
endif()

set(PROFILE_FILE "${CMAKE_CURRENT_SOURCE_DIR}/python/src/casiowin_zh/data/targets/roadstar-installer.json" CACHE FILEPATH "Audited firmware target profile")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${PROFILE_FILE}")
file(READ "${PROFILE_FILE}" PROFILE_JSON)
string(JSON HOST_ONLY ERROR_VARIABLE HOST_ONLY_ERROR GET "${PROFILE_JSON}" simulation_only)
set(SIMULATION_ONLY false)
if(NOT HOST_ONLY_ERROR AND HOST_ONLY)
    set(SIMULATION_ONLY true)
    if(CMAKE_CROSSCOMPILING OR FXSDK_PLATFORM STREQUAL "fx")
        message(FATAL_ERROR "Offline relocation transaction profiles are host-only")
    endif()
endif()
foreach(KEY rom_size firmware_size sector_size device_id_offset device_id_size language_size menu_size patch_size range_count
            protected_start checksum_offset stock_firmware_sha256 patched_firmware_sha256
            language_sha256 menu_sha256 manifest_sha256 patch_sha256 packed_size packed_sha256)
    string(JSON ${KEY} GET "${PROFILE_JSON}" "${KEY}")
endforeach()
foreach(KEY install_order uninstall_order)
    string(JSON ${KEY}_count LENGTH "${PROFILE_JSON}" "${KEY}")
    math(EXPR LAST "${${KEY}_count} - 1")
    set(VALUES "")
    foreach(I RANGE ${LAST})
        string(JSON VALUE GET "${PROFILE_JSON}" "${KEY}" ${I})
        list(APPEND VALUES "${VALUE}")
    endforeach()
    list(JOIN VALUES ", " ${KEY})
endforeach()
configure_file(installer/cmake/profile.hpp.in generated/csw/profile.hpp @ONLY)

add_library(csw-installer STATIC installer/src/sha256.cpp installer/src/installer.cpp installer/src/sector.cpp
    installer/src/recovery.cpp installer/src/compact.cpp installer/src/runtime.cpp installer/src/portable.cpp
    installer/src/portable_runtime.cpp)
target_include_directories(csw-installer PUBLIC installer/include "${CMAKE_CURRENT_BINARY_DIR}/generated")
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(csw-installer PRIVATE -Wall -Wextra -Wconversion -Wshadow -Werror)
endif()

# Experimental compressed recovery. No physical writer or product UI links
# this target until integration and admission are independently qualified.
add_library(csw-compression STATIC installer/src/page_codec.cpp installer/src/split_recovery.cpp installer/src/split_plan.cpp installer/src/split_session.cpp)
target_include_directories(csw-compression PUBLIC installer/include)
target_link_libraries(csw-compression PUBLIC csw-installer)
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(csw-compression PRIVATE -Wall -Wextra -Wconversion -Wshadow -Werror)
endif()

if(FXSDK_PLATFORM STREQUAL "fx")
    # Cross compilation and container creation are the SDK's responsibility.
    include(GenerateG1A)
    find_package(Gint 2.9 REQUIRED)
    target_link_libraries(csw-installer PUBLIC Gint::Gint)
    enable_language(ASM)
    add_executable(zhchk installer/src/calculator.cpp installer/ram/probe.cpp installer/ram/probe_call.S)
    set_source_files_properties(installer/ram/probe.cpp PROPERTIES COMPILE_OPTIONS "-fno-jump-tables;-fno-stack-protector;-fno-builtin")
    target_link_libraries(zhchk PRIVATE csw-installer Gint::Gint)
    target_compile_options(zhchk PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-O2;-Wall;-Wextra;-Werror;-fno-exceptions;-fno-rtti>)
    target_compile_options(csw-installer PRIVATE -O2 -fno-exceptions -fno-rtti)
    generate_g1a(TARGET zhchk OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/ZHCHK.G1A"
                 NAME "ZH Check" INTERNAL "@ZHCHK" VERSION "00.37.0000"
                 ICON "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/icon.png")
    option(CSW_BUILD_VIRTUAL_ADDIN "Build a harness-armed Emu98 Add-in test only" OFF)
    if(CSW_BUILD_VIRTUAL_ADDIN)
        add_executable(zhvm installer/src/calculator.cpp installer/ram/probe.cpp
            installer/ram/probe_call.S installer/ram/worker.cpp)
        target_compile_definitions(zhvm PRIVATE CSW_VIRTUAL_SDK_TEST=1)
        target_link_libraries(zhvm PRIVATE csw-installer Gint::Gint)
        target_compile_options(zhvm PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-O2;-Wall;-Wextra;-Werror;-fno-exceptions;-fno-rtti;-fno-jump-tables;-fno-stack-protector>)
        generate_g1a(TARGET zhvm OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/ZHVM.G1A"
            NAME "ZH VM Test" INTERNAL "@ZHVM" VERSION "00.37.0000"
            ICON "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/icon.png")
    endif()
    option(CSW_BUILD_INSTALLER "Build the standalone CASIOWIN-ZH installer" ON)
    function(csw_product target output name definition)
        add_executable(${target} installer/src/calculator.cpp installer/src/device_ui.cpp
            installer/src/os_version.S
            installer/ram/probe.cpp installer/ram/probe_call.S installer/ram/worker.cpp ${ARGN})
        target_compile_definitions(${target} PRIVATE CSW_PRODUCT_UI=1 ${definition}=1)
        target_include_directories(${target} PRIVATE installer/assets)
        target_link_libraries(${target} PRIVATE csw-installer Gint::Gint)
        target_compile_options(${target} PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-O2;-Wall;-Wextra;-Werror;-fno-exceptions;-fno-rtti;-fno-jump-tables;-fno-stack-protector;-fno-builtin>)
        generate_g1a(TARGET ${target} OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/${output}.G1A"
            NAME "${name}" INTERNAL "@${output}" VERSION "00.37.0000"
            ICON "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/icon.png")
    endfunction()
    if(CSW_BUILD_VIRTUAL_ADDIN)
        csw_product(zhui ZHUI "ZH UI Test" CSW_VIRTUAL_SDK_TEST)
        csw_product(zhport ZHPORT "ZH Port Test" CSW_VIRTUAL_SDK_TEST)
        target_compile_definitions(zhport PRIVATE CSW_PORTABLE_VIRTUAL=1)
    endif()
    option(CSW_BUILD_COMPRESSED_ADDIN "Build harness-armed compressed UI integration (SH4A only)" OFF)
    if(CSW_BUILD_COMPRESSED_ADDIN)
        add_executable(zhcmp installer/src/calculator.cpp installer/src/device_ui.cpp
            installer/src/compressed_device.cpp installer/src/os_version.S
            installer/ram/probe_call.S installer/ram/split_sdk.cpp)
        target_compile_definitions(zhcmp PRIVATE CSW_PRODUCT_UI=1 CSW_VIRTUAL_SDK_TEST=1 CSW_COMPRESSED_VIRTUAL=1)
        target_include_directories(zhcmp PRIVATE installer/assets)
        target_link_libraries(zhcmp PRIVATE csw-compression Gint::Gint)
        target_compile_options(zhcmp PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-O2;-Wall;-Wextra;-Werror;-fno-exceptions;-fno-rtti;-fno-jump-tables;-fno-stack-protector;-fno-builtin>)
        target_compile_options(csw-compression PRIVATE -O2 -fno-exceptions -fno-rtti)
        generate_g1a(TARGET zhcmp OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/ZHCMP.G1A"
            NAME "ZH Compress Test" INTERNAL "@ZHCMP" VERSION "00.37.0000"
            ICON "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/icon.png")
    endif()
    if(CSW_BUILD_INSTALLER)
        set(CATALOG "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/catalog.dat")
        configure_file(installer/cmake/catalog.S.in catalog.S @ONLY)
        set_source_files_properties("${CMAKE_CURRENT_BINARY_DIR}/catalog.S" PROPERTIES OBJECT_DEPENDS "${CATALOG}")
        add_executable(zhinst installer/src/standalone.cpp installer/src/catalog.cpp
            installer/src/device_ui.cpp installer/src/os_version.S installer/ram/page_job.cpp
            installer/ram/probe_call.S "${CMAKE_CURRENT_BINARY_DIR}/catalog.S")
        target_link_libraries(zhinst PRIVATE csw-installer Gint::Gint)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CATALOG}")
        file(SHA256 "${CATALOG}" CATALOG_SHA256)
        target_compile_definitions(zhinst PRIVATE CSW_UNIVERSAL=1 CSW_CATALOG_SHA256="${CATALOG_SHA256}")
        # Keep the dictionary outside the SH3 startup code and its TLB warm-up.
        target_link_options(zhinst PRIVATE -Wl,--section-start=.catalog=0x00310000)
        target_include_directories(zhinst PRIVATE installer/assets)
        target_compile_options(zhinst PRIVATE $<$<COMPILE_LANGUAGE:CXX>:-O2;-Wall;-Wextra;-Werror;-fno-exceptions;-fno-rtti;-fno-jump-tables;-fno-stack-protector;-fno-builtin;-fstack-usage>)
        generate_g1a(TARGET zhinst OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/ZHINST.G1A"
            NAME "ZH Install" INTERNAL "@ZHINST" VERSION "00.37.0000"
            ICON "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/icon.png")
    endif()
    option(CSW_BUILD_BACKUP_TEST "Build harness-armed storage-only compressed backup test" OFF)
    if(CSW_BUILD_BACKUP_TEST)
        add_executable(zhbk installer/src/backup_test.cpp)
        target_compile_definitions(zhbk PRIVATE CSW_BACKUP_VIRTUAL=1)
        target_link_libraries(zhbk PRIVATE csw-compression Gint::Gint)
        target_compile_options(zhbk PRIVATE -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti)
        generate_g1a(TARGET zhbk OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/ZHBK.G1A"
            NAME "ZH Backup Test" INTERNAL "@ZHBK" VERSION "00.37.0000"
            ICON "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/icon.png")
    endif()
    option(CSW_BUILD_VIRTUAL_WORKER "Build freestanding worker for Emu98 tests only" OFF)
    if(CSW_BUILD_VIRTUAL_WORKER)
        function(csw_virtual_worker name)
            add_custom_command(
                OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/${name}.bin"
                BYPRODUCTS "${CMAKE_CURRENT_BINARY_DIR}/${name}.elf"
                COMMAND "${CMAKE_CXX_COMPILER}" -std=c++20 -m4-nofpu -mb -Os -ffreestanding
                        -fno-exceptions -fno-rtti -fno-pic -fno-stack-protector -fno-unwind-tables
                        -fno-asynchronous-unwind-tables -fno-builtin -fno-jump-tables
                        -Wall -Wextra -Werror -nostdlib -I${CMAKE_CURRENT_SOURCE_DIR}/installer/include
                        -I${CMAKE_CURRENT_BINARY_DIR}/generated ${ARGN}
                        -T${CMAKE_CURRENT_SOURCE_DIR}/installer/ram/worker.ld
                        "${CMAKE_CURRENT_SOURCE_DIR}/installer/ram/worker.cpp"
                        -o "${CMAKE_CURRENT_BINARY_DIR}/${name}.elf"
                COMMAND "${CMAKE_OBJCOPY}" -O binary -j .worker
                        "${CMAKE_CURRENT_BINARY_DIR}/${name}.elf"
                        "${CMAKE_CURRENT_BINARY_DIR}/${name}.bin"
                DEPENDS installer/ram/worker.cpp installer/ram/worker.ld installer/include/csw/ram_worker.hpp
                        "${CMAKE_CURRENT_BINARY_DIR}/generated/csw/profile.hpp"
                VERBATIM)
            add_custom_target(${name} ALL DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/${name}.bin")
        endfunction()
        csw_virtual_worker(csw-ram-worker)
        csw_virtual_worker(csw-portable-worker -DCSW_PORTABLE_VIRTUAL=1 -DCSW_PORTABLE_FREESTANDING=1)
        foreach(ARCH m3 m4-nofpu)
            set(NAME csw-split-${ARCH}-worker)
            add_custom_command(
                OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/${NAME}.bin"
                BYPRODUCTS "${CMAKE_CURRENT_BINARY_DIR}/${NAME}.elf"
                COMMAND "${CMAKE_CXX_COMPILER}" -std=c++20 -${ARCH} -mb -Os -ffreestanding
                        -fno-exceptions -fno-rtti -fno-pic -fno-stack-protector -fno-unwind-tables
                        -fno-asynchronous-unwind-tables -fno-builtin -fno-jump-tables
                        -Wall -Wextra -Werror -nostdlib -DCSW_SPLIT_FREESTANDING=1
                        -I${CMAKE_CURRENT_SOURCE_DIR}/installer/include
                        -I${CMAKE_CURRENT_BINARY_DIR}/generated
                        -T${CMAKE_CURRENT_SOURCE_DIR}/installer/ram/worker.ld
                        ${CMAKE_CURRENT_SOURCE_DIR}/installer/ram/split_worker.cpp
                        ${CMAKE_CURRENT_SOURCE_DIR}/installer/src/page_codec.cpp
                        ${CMAKE_CURRENT_SOURCE_DIR}/installer/src/split_recovery.cpp
                        -o "${CMAKE_CURRENT_BINARY_DIR}/${NAME}.elf"
                COMMAND "${CMAKE_OBJCOPY}" -O binary -j .worker
                        "${CMAKE_CURRENT_BINARY_DIR}/${NAME}.elf"
                        "${CMAKE_CURRENT_BINARY_DIR}/${NAME}.bin"
                DEPENDS installer/ram/split_worker.cpp installer/ram/worker.ld
                        installer/src/page_codec.cpp installer/src/split_recovery.cpp
                        installer/include/csw/page_codec.hpp installer/include/csw/split_recovery.hpp
                        installer/include/csw/ram_worker.hpp
                VERBATIM)
            add_custom_target(${NAME} ALL DEPENDS "${CMAKE_CURRENT_BINARY_DIR}/${NAME}.bin")
        endforeach()
    endif()
elseif(CMAKE_CROSSCOMPILING)
    message(FATAL_ERROR "Only fxSDK's fx-9860G cross target is supported")
else()
    set_target_properties(csw-installer PROPERTIES CXX_EXTENSIONS OFF)
    set(CMAKE_CXX_EXTENSIONS OFF)
    target_sources(csw-installer PRIVATE installer/src/image.cpp)
    add_executable(casiowin-installer installer/src/host.cpp)
    target_link_libraries(casiowin-installer PRIVATE csw-installer)
    include(CTest)
    if(BUILD_TESTING)
        add_executable(compression-tests installer/tests/test_compression.cpp)
        target_link_libraries(compression-tests PRIVATE csw-compression)
        add_test(NAME compression-tests COMMAND compression-tests)
        add_executable(split-session-tests installer/tests/test_split_session.cpp)
        target_link_libraries(split-session-tests PRIVATE csw-compression)
        add_test(NAME split-session-tests COMMAND split-session-tests)
        add_executable(installer-tests installer/tests/test_installer.cpp)
        target_link_libraries(installer-tests PRIVATE csw-installer)
        add_executable(catalog-tests installer/tests/catalog.cpp installer/src/catalog.cpp)
        target_link_libraries(catalog-tests PRIVATE csw-installer)
        add_test(NAME catalog-tests COMMAND catalog-tests "${CMAKE_CURRENT_SOURCE_DIR}/installer/assets/catalog.dat")
        add_test(NAME installer-tests COMMAND installer-tests)
        add_executable(installer-portable-tests installer/tests/test_portable.cpp)
        target_link_libraries(installer-portable-tests PRIVATE csw-installer)
        add_test(NAME installer-portable-tests COMMAND installer-portable-tests)
        # Compile the real UI source against a pixel-accurate host display shim.
        # It exercises every screen, without linking any flash or device adapter.
        add_executable(installer-ui-tests installer/tests/test_ui.cpp installer/src/device_ui.cpp)
        target_compile_definitions(installer-ui-tests PRIVATE CSW_UI_LAYOUT_TEST=1)
        target_include_directories(installer-ui-tests PRIVATE installer/assets installer/tests/mock-gint)
        target_link_libraries(installer-ui-tests PRIVATE csw-installer)
        add_test(NAME installer-ui-tests COMMAND installer-ui-tests)
        set(CSW_EMU98_INCLUDE "" CACHE PATH "External Emu98 include directory")
        set(CSW_EMU98_CORE "" CACHE FILEPATH "External built Emu98 core library")
        set(CSW_TEST_ROM "" CACHE FILEPATH "Private owned ROM for NOR recovery tests")
        set(CSW_TEST_RESOURCES "" CACHE PATH "Local generated localization resources")
        set(CSW_TEST_RAM_WORKER "" CACHE FILEPATH "Cross-compiled virtual RAM test worker")
        set(CSW_TEST_PORTABLE_WORKER "" CACHE FILEPATH "Cross-compiled dynamic virtual RAM test worker")
        set(CSW_TEST_COMPACT "" CACHE FILEPATH "Private compact recovery stored in CSW_TEST_ROM")
        if(CSW_EMU98_INCLUDE AND CSW_EMU98_CORE)
            add_executable(emu98-split-guest-tests installer/tests/emu98_split_guest.cpp)
            target_include_directories(emu98-split-guest-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-split-guest-tests PRIVATE csw-compression "${CSW_EMU98_CORE}")
            add_executable(emu98-split-tests installer/tests/emu98_split.cpp)
            target_include_directories(emu98-split-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-split-tests PRIVATE csw-compression "${CSW_EMU98_CORE}")
            add_executable(emu98-compressed-sdk-tests installer/tests/emu98_compressed_sdk.cpp)
            target_include_directories(emu98-compressed-sdk-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-compressed-sdk-tests PRIVATE csw-compression "${CSW_EMU98_CORE}")
            add_executable(emu98-backup-tests installer/tests/emu98_backup.cpp)
            target_include_directories(emu98-backup-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-backup-tests PRIVATE csw-compression "${CSW_EMU98_CORE}")
            add_executable(emu98-compression-tests installer/tests/emu98_compression.cpp)
            target_include_directories(emu98-compression-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-compression-tests PRIVATE csw-compression "${CSW_EMU98_CORE}")
            add_executable(emu98-portable-tests installer/tests/emu98_portable.cpp)
            target_include_directories(emu98-portable-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-portable-tests PRIVATE csw-installer "${CSW_EMU98_CORE}")
            add_test(NAME emu98-portable-synthetic COMMAND emu98-portable-tests)
            set_tests_properties(emu98-portable-synthetic PROPERTIES TIMEOUT 180)
            add_executable(emu98-recovery-tests installer/tests/emu98_recovery.cpp)
            target_include_directories(emu98-recovery-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-recovery-tests PRIVATE csw-installer "${CSW_EMU98_CORE}")
            add_executable(emu98-ram-tests installer/tests/emu98_ram.cpp)
            target_include_directories(emu98-ram-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-ram-tests PRIVATE csw-installer "${CSW_EMU98_CORE}")
            add_executable(emu98-sdk-tests installer/tests/emu98_sdk.cpp)
            target_include_directories(emu98-sdk-tests PRIVATE "${CSW_EMU98_INCLUDE}")
            target_link_libraries(emu98-sdk-tests PRIVATE csw-installer "${CSW_EMU98_CORE}")
            if(CSW_TEST_PORTABLE_WORKER)
                add_test(NAME emu98-portable-guest-synthetic COMMAND emu98-ram-tests
                         "${CSW_TEST_PORTABLE_WORKER}" --portable)
                set_tests_properties(emu98-portable-guest-synthetic PROPERTIES TIMEOUT 300)
            endif()
            if(CSW_TEST_RAM_WORKER)
                add_test(NAME emu98-ram-synthetic COMMAND emu98-ram-tests "${CSW_TEST_RAM_WORKER}")
                if(CSW_TEST_ROM AND CSW_TEST_RESOURCES)
                    add_test(NAME emu98-ram-owned-rom COMMAND emu98-ram-tests
                             "${CSW_TEST_RAM_WORKER}" "${CSW_TEST_ROM}" "${CSW_TEST_RESOURCES}")
                    set_tests_properties(emu98-ram-owned-rom PROPERTIES TIMEOUT 300)
                    if(CSW_TEST_COMPACT)
                        add_test(NAME emu98-ram-compact-rom COMMAND emu98-ram-tests
                                 "${CSW_TEST_RAM_WORKER}" "${CSW_TEST_ROM}"
                                 "${CSW_TEST_RESOURCES}" "${CSW_TEST_COMPACT}")
                        set_tests_properties(emu98-ram-compact-rom PROPERTIES TIMEOUT 300)
                    endif()
                endif()
            endif()
            if(CSW_TEST_ROM AND CSW_TEST_RESOURCES)
                add_test(NAME emu98-nor-recovery COMMAND emu98-recovery-tests
                         "${CSW_TEST_ROM}" "${CSW_TEST_RESOURCES}")
                set_tests_properties(emu98-nor-recovery PROPERTIES TIMEOUT 300)
            endif()
        endif()
    endif()
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(casiowin-installer PRIVATE -Wall -Wextra -Wconversion -Wshadow -Werror)
        if(BUILD_TESTING)
            target_compile_options(installer-tests PRIVATE -Wall -Wextra -Wconversion -Wshadow -Werror)
            target_compile_options(installer-portable-tests PRIVATE -Wall -Wextra -Wconversion -Wshadow -Werror)
            target_compile_options(installer-ui-tests PRIVATE -Wall -Wextra -Wconversion -Wshadow -Werror)
        endif()
    endif()
endif()
