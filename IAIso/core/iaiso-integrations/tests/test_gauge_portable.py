"""B4-WIN-D01: the gauge package must import and run where POSIX-only modules are missing (Windows).

The first Windows run of battle 4 failed at import: soc.py imported fcntl at module level and test_gauge_io.py called
os.geteuid() at import time. This test runs a fresh interpreter with fcntl, termios, pwd, grp and resource made
unimportable and os.geteuid / getuid / killpg / setsid / O_CLOEXEC removed, then imports every gauge module (and the
gauge test modules) and exercises the adapters. It approximates Windows; it does not replace a run there."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

PROBE = textwrap.dedent("""
    import importlib, os, pkgutil, sys
    for mod in ("fcntl", "termios", "pwd", "grp", "resource"):
        sys.modules[mod] = None                      # import now raises ImportError, as on Windows
    for name in ("geteuid", "getuid", "getegid", "getgid", "killpg", "setsid", "O_CLOEXEC"):
        if hasattr(os, name):
            delattr(os, name)
    sys.path[:0] = [sys.argv[1], sys.argv[2]]
    import iaiso_integrations.gauge as g
    names = sorted(m.name for m in pkgutil.walk_packages(g.__path__, "iaiso_integrations.gauge."))
    for n in names:
        importlib.import_module(n)
    for t in sorted(os.listdir(sys.argv[2])):
        if t.startswith("test_gauge_") and t.endswith(".py") and t != "test_gauge_portable.py":
            importlib.import_module(t[:-3])
    from iaiso_integrations.gauge import fleet, linux
    from iaiso_integrations.gauge.broadcom import io, soc
    r = soc.SocAdapter().read(now=1.0)
    assert "soc.mailbox" in r.unavailable, r.unavailable
    try:
        soc.gencmd("get_throttled")
    except soc.MailboxError as e:
        assert "needs Linux" in str(e)
    else:
        raise AssertionError("gencmd worked without fcntl")
    node = fleet.NodeGauge("n", [soc.SocAdapter().read, linux.psi])
    rep = node.read(now=1.0)
    assert rep["adapter_failures"] == [], rep["adapter_failures"]
    import test_gauge_hostile as h, random
    for s in range(20):
        for name, call, ok in h.entry_points(random.Random(s)):
            try:
                call()
            except ValueError:
                assert ok, name
    print("portable:", len(names), "modules")
""")


def test_gauge_package_imports_and_runs_without_posix_modules():
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "src"), str(ROOT.parent / "iaiso-python")]))
    p = subprocess.run([sys.executable, "-c", PROBE, str(ROOT / "src"), str(HERE)], capture_output=True, text=True,
                       env=env, timeout=120)
    assert p.returncode == 0, p.stderr[-3000:]
    assert "portable:" in p.stdout
