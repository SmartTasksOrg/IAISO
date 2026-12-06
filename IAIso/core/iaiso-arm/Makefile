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
HW       = $(wildcard src/hw.c src/governor.c src/attest.c src/profile.c)
B        = build

all: $(B)/host/libiaiso_arm.a $(B)/host/conformance

$(B)/host/libiaiso_arm.a: $(CORE) $(HW) include/iaiso_arm.h
	@mkdir -p $(B)/host/obj
	@for f in $(CORE) $(HW); do $(CC) $(CFLAGS) $(INC) -fPIC -c $$f -o $(B)/host/obj/$$(basename $$f .c).o || exit 1; done
	ar rcs $@ $(B)/host/obj/*.o

$(B)/host/conformance: tests/conformance.c $(B)/host/libiaiso_arm.a
	$(CC) $(CFLAGS) $(INC) $< $(B)/host/libiaiso_arm.a -lm -o $@

test: $(B)/host/conformance
	./$(B)/host/conformance $(SPEC) --json $(B)/host/conformance.json

$(B)/aarch64/conformance: tests/conformance.c $(CORE) $(HW) include/iaiso_arm.h
	@mkdir -p $(B)/aarch64
	$(CROSS)gcc $(CFLAGS) $(INC) -static tests/conformance.c $(CORE) $(HW) -lm -o $@

aarch64: $(B)/aarch64/conformance

test-qemu: $(B)/aarch64/conformance
	$(QEMU) -cpu max ./$(B)/aarch64/conformance $(SPEC) --json $(B)/aarch64/conformance.json

freestanding:
	@mkdir -p $(B)/freestanding
	@for f in src/crypto.c src/pressure.c src/json.c; do \
	  clang --target=aarch64-none-elf -std=c99 -O2 -Wall -ffreestanding -fno-builtin -mgeneral-regs-only \
	    -DIAISO_FREESTANDING $(INC) -c $$f -o $(B)/freestanding/$$(basename $$f .c).o || exit 1; done
	@echo "freestanding objects built (compile check only, no libc link)"

sanitize:
	@mkdir -p $(B)/san
	$(CC) -std=c99 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -D_POSIX_C_SOURCE=200809L $(INC) \
	  tests/conformance.c $(CORE) $(HW) -lm -o $(B)/san/conformance
	./$(B)/san/conformance $(SPEC)

clean:
	rm -rf $(B)

.PHONY: all test aarch64 test-qemu freestanding sanitize clean
