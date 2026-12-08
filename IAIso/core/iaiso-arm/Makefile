# iaiso-arm build. Targets:
#   make            host build of the library and the conformance runner
#   make test       run the conformance vectors on the host
#   make aarch64    cross-build for aarch64-linux-gnu (static) with $(CROSS)gcc
#   make test-qemu  run the aarch64 build under qemu-aarch64 (EMULATED, not silicon)
#   make freestanding  compile the core with -ffreestanding for aarch64 (firmware/RTOS check, objects only)
#   make sanitize   ASan + UBSan host build and run
SPEC    ?= ../spec
CC      ?= cc
CROSS   ?= aarch64-linux-gnu-
QEMU    ?= qemu-aarch64-static
CFLAGS  ?= -std=c99 -O2 -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion -D_POSIX_C_SOURCE=200809L
INC      = -Iinclude
CORE     = src/json.c src/crypto.c src/pressure.c src/consent.c src/policy.c
HW       = $(wildcard src/hw.c src/governor.c src/attest.c src/profile.c src/capi.c)
B        = build

all: $(B)/host/libiaiso_arm.a $(B)/host/libiaiso_arm.so $(B)/host/conformance

$(B)/host/libiaiso_arm.a: $(CORE) $(HW) include/iaiso_arm.h
	@mkdir -p $(B)/host/obj
	@for f in $(CORE) $(HW); do $(CC) $(CFLAGS) $(INC) -fPIC -c $$f -o $(B)/host/obj/$$(basename $$f .c).o || exit 1; done
	ar rcs $@ $(B)/host/obj/*.o

$(B)/host/libiaiso_arm.so: $(B)/host/libiaiso_arm.a
	$(CC) -shared -o $@ $(B)/host/obj/*.o -lm

$(B)/aarch64/libiaiso_arm.so: $(CORE) $(HW) include/iaiso_arm.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -shared -fPIC $(CORE) $(HW) -lm -o $@

# Python binding + differential test against the iaiso Python reference, SmartFabric fingerprint checks
PYTHON ?= python3
test-python: $(B)/host/libiaiso_arm.so
	IAISO_ARM_LIB=$(CURDIR)/$(B)/host/libiaiso_arm.so PYTHONPATH=$(CURDIR)/python $(PYTHON) -m pytest -q -p no:cacheprovider python/tests

$(B)/host/test_profile: tests/test_profile.c $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_arm.a -lm -o $@

$(B)/host/conformance: tests/conformance.c $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) $(INC) $< $(B)/host/libiaiso_arm.a -lm -o $@

$(B)/host/test_core: tests/test_core.c $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_arm.a -lm -o $@

$(B)/host/test_hw: tests/test_hw.c $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) -Wno-conversion $(INC) $< $(B)/host/libiaiso_arm.a -lm -o $@

$(B)/host/probe: tools/probe.c $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) $(INC) $< $(B)/host/libiaiso_arm.a -lm -o $@

test: $(B)/host/conformance $(B)/host/test_core $(B)/host/test_hw $(B)/host/test_profile $(B)/host/probe
	./$(B)/host/conformance $(SPEC) --json $(B)/host/conformance.json
	./$(B)/host/test_core
	./$(B)/host/test_hw tests/fixtures
	./$(B)/host/test_profile profiles
	./$(B)/host/probe

$(B)/aarch64/%: tests/%.c $(CORE) $(HW) include/iaiso_arm.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) -Wno-conversion $(INC) -static $< $(CORE) $(HW) -lm -o $@

$(B)/aarch64/probe: tools/probe.c $(CORE) $(HW) include/iaiso_arm.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -static $< $(CORE) $(HW) -lm -o $@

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
	  -DIAISO_FREESTANDING $(INC) -c src/crypto.c -o $(B)/freestanding/crypto.o
	@for f in src/pressure.c src/json.c src/consent.c src/policy.c; do \
	  if clang --target=aarch64-none-elf -std=c99 -ffreestanding -DIAISO_FREESTANDING $(INC) -fsyntax-only $$f 2>/dev/null; \
	  then echo "freestanding ok: $$f"; else echo "needs a C library (newlib/picolibc): $$f"; fi; done

sanitize:
	@mkdir -p $(B)/san
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/conformance.c $(CORE) $(HW) -lm -o $(B)/san/conformance
	./$(B)/san/conformance $(SPEC)
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_core.c $(CORE) $(HW) -lm -o $(B)/san/test_core
	./$(B)/san/test_core
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_hw.c $(CORE) $(HW) -lm -o $(B)/san/test_hw
	./$(B)/san/test_hw tests/fixtures
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/test_profile.c $(CORE) $(HW) -lm -o $(B)/san/test_profile
	./$(B)/san/test_profile profiles

# Hardening (round 5): libFuzzer + ASan/UBSan on the parsers, TSan on concurrent verification, micro-benchmark
fuzz:
	@mkdir -p $(B)/fuzz/corpus
	clang -g -O1 -fsanitize=fuzzer,address,undefined -D_POSIX_C_SOURCE=200809L $(INC) tests/fuzz/fuzz_json.c $(CORE) -lm -o $(B)/fuzz/fuzz_json
	cp $(SPEC)/pressure/*.json $(SPEC)/events/vectors.json $(SPEC)/consent/vectors.json $(SPEC)/policy/vectors.json $(B)/fuzz/corpus/ 2>/dev/null || true
	cd $(B)/fuzz && ./fuzz_json -max_total_time=$${FUZZ_SECONDS:-60} -rss_limit_mb=2048 -print_final_stats=1 corpus

tsan:
	@mkdir -p $(B)/tsan
	clang -std=c99 -O1 -g -fsanitize=thread -D_POSIX_C_SOURCE=200809L $(INC) tests/test_threads.c $(CORE) $(HW) -lm -lpthread -o $(B)/tsan/test_threads
	./$(B)/tsan/test_threads

bench: $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) $(INC) tools/bench.c $(B)/host/libiaiso_arm.a -lm -o $(B)/host/bench && ./$(B)/host/bench

bench-qemu:
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -static tools/bench.c $(CORE) $(HW) -lm -o $(B)/aarch64/bench && $(QEMU) -cpu max ./$(B)/aarch64/bench

clean:
	rm -rf $(B)

.PHONY: all test test-python fuzz tsan bench bench-qemu aarch64 test-qemu freestanding sanitize clean
