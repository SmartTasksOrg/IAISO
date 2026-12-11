"""Compatibility package: iaiso-arm was renamed iaiso-hw in 0.4.0. `import iaiso_arm` gives the iaiso_hw module itself,
so existing code (and code that patches module attributes) keeps working."""
import sys

import iaiso_hw as _hw
from iaiso_hw import fabric as _fabric

sys.modules[__name__] = _hw
sys.modules[__name__ + ".fabric"] = _fabric
