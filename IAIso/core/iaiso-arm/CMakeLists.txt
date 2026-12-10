# iaiso-arm CMake build (battle 3, WIN-D01): native builds on Windows (Visual Studio 2019+ or MinGW-w64) and Linux.
# The Makefile stays the reference for Linux CI, QEMU, sanitizers and fuzzing; this file is for Windows machines.
#   cmake -S . -B build-cmake            (add -A x64 for Visual Studio)
#   cmake --build build-cmake --config Release
#   ctest --test-dir build-cmake -C Release --output-on-failure
cmake_minimum_required(VERSION 3.16)
project(iaiso_arm VERSION 0.3.0 LANGUAGES C)

set(CMAKE_C_STANDARD 99)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS ON)   # the flat C API (iaiso_capi.h) is exported from iaiso_arm.dll
set(IAISO_SPEC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../spec" CACHE PATH "Directory with the IAIso spec vectors")

set(IAISO_SRC
    src/json.c src/crypto.c src/pressure.c src/consent.c src/policy.c
    src/hw.c src/hw_energy.c src/hw_win.c src/hw_amd.c src/governor.c src/attest.c src/profile.c src/capi.c)

if(MSVC)
    # C11 mode in MSVC accepts this C99 code; no VLAs or GNU extensions are used (checked by -Wvla -Wgnu in CI)
    set(CMAKE_C_STANDARD 11)
    add_compile_options(/W4 /wd4100 /wd4996)
    add_compile_definitions(_CRT_SECURE_NO_WARNINGS)
else()
    add_compile_options(-Wall -Wextra -Wpedantic -Wshadow)
    if(NOT WIN32)
        add_compile_definitions(_POSIX_C_SOURCE=200809L)
    endif()
endif()

if(WIN32)
    set(IAISO_LIBS bcrypt setupapi)
else()
    set(IAISO_LIBS m ${CMAKE_DL_LIBS})
endif()

add_library(iaiso_arm_static STATIC ${IAISO_SRC})
target_include_directories(iaiso_arm_static PUBLIC include)
target_link_libraries(iaiso_arm_static PUBLIC ${IAISO_LIBS})

add_library(iaiso_arm SHARED ${IAISO_SRC})
target_include_directories(iaiso_arm PUBLIC include)
target_link_libraries(iaiso_arm PRIVATE ${IAISO_LIBS})
if(WIN32)
    set_target_properties(iaiso_arm PROPERTIES PREFIX "")   # iaiso_arm.dll, which the Python binding looks for
endif()

enable_testing()
foreach(t conformance test_core test_win)
    add_executable(${t} tests/${t}.c)
    target_link_libraries(${t} PRIVATE iaiso_arm_static)
endforeach()
add_executable(probe tools/probe.c)
target_link_libraries(probe PRIVATE iaiso_arm_static)
add_executable(calibrate tools/calibrate.c)
target_link_libraries(calibrate PRIVATE iaiso_arm_static)

add_test(NAME conformance COMMAND conformance ${IAISO_SPEC_DIR})
add_test(NAME test_core COMMAND test_core)
add_test(NAME test_win COMMAND test_win)
add_test(NAME probe COMMAND probe)
add_executable(test_amd tests/test_amd.c)
target_link_libraries(test_amd PRIVATE iaiso_arm_static)
if(WIN32)   # on Linux test_amd needs the stub library; `make test` builds and passes it
    add_test(NAME test_amd COMMAND test_amd)
endif()

include(CheckIncludeFile)
check_include_file(dirent.h IAISO_HAVE_DIRENT)
if(IAISO_HAVE_DIRENT)   # MinGW and Linux; Visual Studio has no dirent.h, so test_profile runs from the Makefile/MinGW kit
    add_executable(test_profile tests/test_profile.c)
    target_link_libraries(test_profile PRIVATE iaiso_arm_static)
    add_test(NAME test_profile COMMAND test_profile ${CMAKE_CURRENT_SOURCE_DIR}/profiles)
endif()
