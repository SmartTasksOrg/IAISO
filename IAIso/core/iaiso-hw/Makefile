# iaiso-hw build. Targets:
#   make            host build of the library and the conformance runner
#   make test       run the conformance vectors on the host
#   make aarch64    cross-build for aarch64-linux-gnu (static) with $(CROSS)gcc
#   make test-qemu  run the aarch64 build under qemu-aarch64 (EMULATED, not silicon)
#   make freestanding  compile the core with -ffreestanding for aarch64 (firmware/RTOS check, objects only)
#   make sanitize   ASan + UBSan host build and run
#   make windows    cross-build x86_64 Windows binaries (DLL, conformance, tests, probe) with $(WINCC) (0.3.0)
#   make windows-kit  windows + the spec vectors and a PowerShell runner in build/windows/kit (copy to a Windows PC)
SPEC    ?= ../spec
CC      ?= cc
CROSS   ?= aarch64-linux-gnu-
QEMU    ?= qemu-aarch64-static
CFLAGS  ?= -std=c99 -O2 -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion -D_POSIX_C_SOURCE=200809L
INC      = -Iinclude -Isrc/core
# 0.4.0 layout: src/core (engine, policy, consent, crypto, Layer 0 core), src/arch/{arm,x86}, src/os/{linux,windows},
# src/gpu/{nvidia,amd}. See docs/platforms/.
CORE     = src/core/json.c src/core/crypto.c src/core/pressure.c src/core/consent.c src/core/policy.c
HW       = src/core/governor.c src/core/profile.c src/core/capi.c src/core/hw_core.c src/core/hw_trace.c src/core/hw_combo.c src/core/gauge.c \
           $(wildcard src/arch/*/*.c src/os/*/*.c src/gpu/*/*.c)
LDLIBS   = -lm -ldl
B        = build

all: $(B)/host/libiaiso_hw.a $(B)/host/libiaiso_hw.so $(B)/host/conformance

$(B)/host/libiaiso_hw.a: $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/host/obj
	@for f in $(CORE) $(HW); do $(CC) $(CFLAGS) $(INC) -fPIC -c $$f -o $(B)/host/obj/$$(basename $$f .c).o || exit 1; done
	ar rcs $@ $(B)/host/obj/*.o

$(B)/host/libiaiso_hw.so: $(B)/host/libiaiso_hw.a
	$(CC) -shared -o $@ $(B)/host/obj/*.o $(LDLIBS)

$(B)/aarch64/libiaiso_hw.so: $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -shared -fPIC $(CORE) $(HW) $(LDLIBS) -o $@

# Python binding + differential test against the iaiso Python reference, SmartFabric fingerprint checks
PYTHON ?= python3
test-python: $(B)/host/libiaiso_hw.so $(B)/host/fake_nvml.so
	IAISO_HW_LIB=$(CURDIR)/$(B)/host/libiaiso_hw.so PYTHONPATH=$(CURDIR)/python:$(CURDIR)/../iaiso-python $(PYTHON) -m pytest -q -p no:cacheprovider python/tests

$(B)/host/test_profile: tests/test_profile.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@

$(B)/host/conformance: tests/conformance.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@

$(B)/host/test_core: tests/test_core.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@

$(B)/host/test_hw: tests/test_hw.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@

$(B)/host/probe: tools/probe.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@

# fleet job iaiso-energy-calibration (battle 3 round 5): joules per gigacycle per energy source
$(B)/host/calibrate: tools/calibrate.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@

$(B)/host/fake_nvml.so: tests/stubs/fake_nvml.c
	@mkdir -p $(B)/host
	$(CC) -O2 -shared -fPIC $< -o $@
$(B)/host/fake_nvml_old.so: tests/stubs/fake_nvml.c
	@mkdir -p $(B)/host
	$(CC) -O2 -shared -fPIC -DNO_ENERGY $< -o $@
$(B)/host/fake_nvml_impostor.so: tests/stubs/fake_nvml.c
	@mkdir -p $(B)/host
	$(CC) -O2 -shared -fPIC -DIMPOSTOR $< -o $@
$(B)/host/test_energy: tests/test_energy.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@
$(B)/host/test_win: tests/test_win.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@
$(B)/host/test_amd: tests/test_amd.c $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_hw.a $(LDLIBS) -o $@
$(B)/host/fake_amdsmi.so: tests/stubs/fake_amdsmi.c
	@mkdir -p $(B)/host
	$(CC) -O2 -shared -fPIC $< -o $@

test: $(B)/host/conformance $(B)/host/test_core $(B)/host/test_hw $(B)/host/test_profile $(B)/host/probe $(B)/host/test_energy $(B)/host/test_win $(B)/host/test_amd $(B)/host/fake_amdsmi.so $(B)/host/fake_nvml.so $(B)/host/fake_nvml_old.so $(B)/host/fake_nvml_impostor.so
	@# writers that advance a shared position must be sequenced: `a() | b()` has unspecified order (MSVC, PR #65)
	@if grep -nE '\) *\| *(jw_|iaiso_)[a-z0-9_]*\(' src/*/*.c src/*/*/*.c; then echo "lint: unsequenced '|' between writer calls (use ||)"; exit 1; fi
	./$(B)/host/conformance $(SPEC) --json $(B)/host/conformance.json
	./$(B)/host/test_core
	./$(B)/host/test_hw tests/fixtures
	./$(B)/host/test_profile profiles
	./$(B)/host/probe
	./$(B)/host/test_win
	./$(B)/host/test_amd $(CURDIR)/$(B)/host/fake_amdsmi.so
	./$(B)/host/test_energy $(CURDIR)/$(B)/host/fake_nvml.so $(CURDIR)/$(B)/host/fake_nvml_old.so $(CURDIR)/$(B)/host/fake_nvml_impostor.so
	@if [ "$$(id -u)" = 0 ] && command -v runuser >/dev/null && runuser -u nobody -- test -x $(CURDIR)/$(B)/host/test_energy; then \
	  echo "test_energy again as nobody (root bypasses file modes; this covers the RAPL permission-denied path)"; \
	  runuser -u nobody -- $(CURDIR)/$(B)/host/test_energy $(CURDIR)/$(B)/host/fake_nvml.so $(CURDIR)/$(B)/host/fake_nvml_old.so $(CURDIR)/$(B)/host/fake_nvml_impostor.so; \
	else echo "note: RAPL permission-denied path not exercised (running as root, build dir not reachable by nobody)"; fi

$(B)/aarch64/%: tests/%.c $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) -Wno-conversion $(INC) -static $< $(CORE) $(HW) $(LDLIBS) -o $@

$(B)/aarch64/probe: tools/probe.c $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -static $< $(CORE) $(HW) $(LDLIBS) -o $@

aarch64: $(B)/aarch64/conformance $(B)/aarch64/test_core $(B)/aarch64/test_hw $(B)/aarch64/test_profile $(B)/aarch64/probe

test-qemu: aarch64
	$(QEMU) -cpu max ./$(B)/aarch64/conformance $(SPEC) --json $(B)/aarch64/conformance.json
	$(QEMU) -cpu max ./$(B)/aarch64/test_core
	IAISO_EXPECT_EMULATED=1 $(QEMU) -cpu max ./$(B)/aarch64/test_hw tests/fixtures
	$(QEMU) -cpu max ./$(B)/aarch64/test_profile profiles
	$(QEMU) -cpu max ./$(B)/aarch64/probe

# Freestanding scope in 0.1.x: crypto.c only (ARM-D05). The engine needs snprintf/strtod, i.e. newlib/picolibc;
# the second loop records that honestly instead of claiming it.
freestanding:
	@mkdir -p $(B)/freestanding
	clang --target=aarch64-none-elf -std=c99 -O2 -Wall -Wextra -ffreestanding -mgeneral-regs-only \
	  -DIAISO_FREESTANDING $(INC) -c src/core/crypto.c -o $(B)/freestanding/crypto.o
	@for f in src/core/pressure.c src/core/json.c src/core/consent.c src/core/policy.c; do \
	  if clang --target=aarch64-none-elf -std=c99 -ffreestanding -DIAISO_FREESTANDING $(INC) -fsyntax-only $$f 2>/dev/null; \
	  then echo "freestanding ok: $$f"; else echo "needs a C library (newlib/picolibc): $$f"; fi; done

sanitize:
	@mkdir -p $(B)/san
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/conformance.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/conformance
	./$(B)/san/conformance $(SPEC)
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_core.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/test_core
	./$(B)/san/test_core
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_hw.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/test_hw
	./$(B)/san/test_hw tests/fixtures
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_profile.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/test_profile
	./$(B)/san/test_profile profiles
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_energy.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/test_energy
	$(MAKE) -s $(B)/host/fake_nvml.so $(B)/host/fake_nvml_old.so $(B)/host/fake_nvml_impostor.so
	./$(B)/san/test_energy $(CURDIR)/$(B)/host/fake_nvml.so $(CURDIR)/$(B)/host/fake_nvml_old.so $(CURDIR)/$(B)/host/fake_nvml_impostor.so
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_win.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/test_win
	./$(B)/san/test_win
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_amd.c $(CORE) $(HW) $(LDLIBS) -o $(B)/san/test_amd
	$(MAKE) -s $(B)/host/fake_amdsmi.so
	./$(B)/san/test_amd $(CURDIR)/$(B)/host/fake_amdsmi.so

# Windows (battle 3, WIN-D01). Any MinGW-w64 C compiler works; `zig cc -target x86_64-windows-gnu` is what CI and the
# battle used (WINCC="python -m ziglang cc -target x86_64-windows-gnu"). Static, so the binaries need no MinGW DLLs.
WINCC   ?= x86_64-w64-mingw32-gcc
WINLIBS  = -lbcrypt -lsetupapi
WINFLAGS = -std=c99 -O2 -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion -Werror
WINTESTS = conformance test_core test_profile test_win test_amd
$(B)/windows/%.exe: tests/%.c $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/windows
	$(WINCC) $(WINFLAGS) -Wno-conversion $(INC) -static $< $(CORE) $(HW) $(WINLIBS) -o $@
$(B)/windows/probe.exe: tools/probe.c $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/windows
	$(WINCC) $(WINFLAGS) $(INC) -static $< $(CORE) $(HW) $(WINLIBS) -o $@
$(B)/windows/calibrate.exe: tools/calibrate.c $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/windows
	$(WINCC) $(WINFLAGS) $(INC) -static $< $(CORE) $(HW) $(WINLIBS) -o $@
$(B)/windows/iaiso_hw.dll: $(CORE) $(HW) include/iaiso_hw.h
	@mkdir -p $(B)/windows
	$(WINCC) $(WINFLAGS) $(INC) -shared $(CORE) $(HW) $(WINLIBS) -o $@
windows: $(addprefix $(B)/windows/,$(addsuffix .exe,$(WINTESTS))) $(B)/windows/probe.exe $(B)/windows/calibrate.exe $(B)/windows/iaiso_hw.dll
windows-kit: windows
	@rm -rf $(B)/windows/kit && mkdir -p $(B)/windows/kit/bin $(B)/windows/kit/spec $(B)/windows/kit/profiles
	cp $(B)/windows/*.exe $(B)/windows/iaiso_hw.dll $(B)/windows/kit/bin/
	cp -r $(SPEC)/. $(B)/windows/kit/spec/
	cp profiles/*.json $(B)/windows/kit/profiles/
	cp tools/windows/Run-IaisoHwTests.ps1 tools/windows/Run-IaisoArmTests.ps1 $(B)/windows/kit/
	cd $(B)/windows/kit && find . -type f ! -name SHA256SUMS | sed 's|^\./||' | LC_ALL=C sort | xargs sha256sum > SHA256SUMS   # every file, spec and profiles too (B3 verifier F03)

# Hardening (round 5): libFuzzer + ASan/UBSan on the parsers, TSan on concurrent verification, micro-benchmark
fuzz:
	@mkdir -p $(B)/fuzz/corpus
	clang -g -O1 -fsanitize=fuzzer,address,undefined -D_POSIX_C_SOURCE=200809L $(INC) tests/fuzz/fuzz_json.c $(CORE) $(LDLIBS) -o $(B)/fuzz/fuzz_json
	cp $(SPEC)/pressure/*.json $(SPEC)/events/vectors.json $(SPEC)/consent/vectors.json $(SPEC)/policy/vectors.json $(B)/fuzz/corpus/ 2>/dev/null || true
	cd $(B)/fuzz && ./fuzz_json -max_total_time=$${FUZZ_SECONDS:-60} -rss_limit_mb=2048 -print_final_stats=1 corpus
	@mkdir -p $(B)/fuzz/corpus_replay
	clang -g -O1 -fsanitize=fuzzer,address,undefined -D_POSIX_C_SOURCE=200809L $(INC) tests/fuzz/fuzz_replay.c $(CORE) $(HW) $(LDLIBS) -o $(B)/fuzz/fuzz_replay
	cp tests/fixtures/*.csv $(B)/fuzz/corpus_replay/
	cd $(B)/fuzz && ./fuzz_replay -max_total_time=$${FUZZ_SECONDS:-60} -rss_limit_mb=2048 -print_final_stats=1 corpus_replay
	@mkdir -p $(B)/fuzz/corpus_emi
	clang -g -O1 -fsanitize=fuzzer,address,undefined -D_POSIX_C_SOURCE=200809L $(INC) tests/fuzz/fuzz_emi.c $(CORE) $(HW) $(LDLIBS) -o $(B)/fuzz/fuzz_emi
	cd $(B)/fuzz && ./fuzz_emi -max_total_time=$${FUZZ_SECONDS:-60} -rss_limit_mb=2048 -print_final_stats=1 corpus_emi
	@mkdir -p $(B)/fuzz/corpus_gauge
	clang -g -O1 -fsanitize=fuzzer,address,undefined -D_POSIX_C_SOURCE=200809L $(INC) tests/fuzz/fuzz_gauge.c $(CORE) $(HW) $(LDLIBS) -o $(B)/fuzz/fuzz_gauge
	cp $(SPEC)/gauge/vectors.json $(B)/fuzz/corpus_gauge/ 2>/dev/null || true
	cd $(B)/fuzz && ./fuzz_gauge -max_total_time=$${FUZZ_SECONDS:-60} -rss_limit_mb=2048 -print_final_stats=1 corpus_gauge

tsan:
	@mkdir -p $(B)/tsan
	clang -std=c99 -O1 -g -fsanitize=thread -D_POSIX_C_SOURCE=200809L $(INC) tests/test_threads.c $(CORE) $(HW) $(LDLIBS) -lpthread -o $(B)/tsan/test_threads
	./$(B)/tsan/test_threads

bench: $(B)/host/libiaiso_hw.a
	$(CC) $(CFLAGS) $(INC) tools/bench.c $(B)/host/libiaiso_hw.a $(LDLIBS) -o $(B)/host/bench && ./$(B)/host/bench

bench-qemu:
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -static tools/bench.c $(CORE) $(HW) $(LDLIBS) -o $(B)/aarch64/bench && $(QEMU) -cpu max ./$(B)/aarch64/bench

clean:
	rm -rf $(B)

.PHONY: all test test-python fuzz tsan bench bench-qemu aarch64 test-qemu freestanding sanitize clean windows windows-kit
