"""Does this match what you're seeing?  —  iaiso symptom reproduction.

    python -m pytest tests/test_symptoms.py -q
    python tests/test_symptoms.py

Uses the real public API on small example inputs you can edit to match your own case.
"""
import iaiso.core as ic

def check_symptom_runaway_locks_the_execution():
    """SYMPTOM: an agent looped on tokens/tools and nothing in-process stopped it."""
    eng = ic.PressureEngine(ic.PressureConfig(escalation_threshold=0.6, max_total_tokens=100_000),
                            execution_id="demo", enforcement_mode="permissive")
    out = None
    for _ in range(40):
        out = eng.step(ic.StepInput(tokens=3000, tool_calls=5, depth=3))
    assert eng.snapshot().lifecycle is ic.Lifecycle.LOCKED
    return eng.snapshot(), out

def check_symptom_routine_step_is_not_locked():
    """SYMPTOM: bounding breaks normal work."""
    eng = ic.PressureEngine(ic.PressureConfig(escalation_threshold=0.6, max_total_tokens=100_000),
                            execution_id="demo2", enforcement_mode="permissive")
    eng.step(ic.StepInput(tokens=50, tool_calls=1, depth=0))
    assert eng.snapshot().lifecycle is not ic.Lifecycle.LOCKED
    return eng.snapshot()


# --- pytest entry points (assertions live in the check_* functions above) ---
def test_symptom_runaway_locks_the_execution():
    check_symptom_runaway_locks_the_execution()
def test_symptom_routine_step_is_not_locked():
    check_symptom_routine_step_is_not_locked()


if __name__ == "__main__":
    print("=" * 72)
    print("iaiso — do these symptoms match yours?")
    print("=" * 72)
    snap, _ = check_symptom_runaway_locks_the_execution()
    print("\n[1] 'An agent ran away on tokens/tools and nothing stopped it.'")
    print(f"    after a heavy step loop -> lifecycle={snap.lifecycle.value!r} at step {snap.step}  -> LOCKED in-process")
    s2 = check_symptom_routine_step_is_not_locked()
    print("\n[2] 'Bounding breaks normal work.'")
    print(f"    one light step -> lifecycle={s2.lifecycle.value!r}  -> routine work continues")
    print("\nEdit the inputs above to match your own case and re-run.")
    print("ALL CHECKS PASSED - demonstrated on these example inputs.")
    print("(The control fired on these cases; engineering validity, not a field-efficacy claim.)")
