# iaiso-arm in ten minutes (no Arm background needed)

1. **What it does.** Every time your agent does a unit of work, call `step()`. IAIso turns the work into
   *pressure*. Pressure falls over time. At 0.85 the engine asks for a human (`escalated`); at 0.95 it stops the
   execution (`released`, then `locked`). That part is the same in every IAIso language.
2. **What the Arm part adds.** A second "physical" pressure reading from the CPU itself: how many cycles your
   process burned, how often it stalled on memory, how much memory bandwidth it used. Your agent cannot edit those
   numbers. If physical pressure reaches its own release point, the run stops even if the agent under-reports.
3. **Build:** `make test` (any Linux box). For Arm code without an Arm machine: `make test-qemu`.
4. **Python:**
   ```python
   from iaiso_arm import Governor
   g = Governor(physical={}, provider="auto")    # needs perf; on a laptop VM use provider="simulated" to try it
   print(g.step(tokens=800, tool_calls=1), g.pressure, g.physical_pressure)
   ```
5. **Check what your machine offers:** `./build/host/probe` prints the providers and how each reading is
   labelled. `measured` means read from this machine's hardware interface; `emulated` means QEMU; `simulated` and
   `replayed` are never real.
6. **Compliance:** pass `profiles=["profiles/eu-ai-act-high-risk.json"]`. Profiles can only make the engine
   stricter. They are starting points, not legal advice.
7. **What is not proven yet:** see the "Not proven" list in `docs/RELEASE_GATES.md`.
