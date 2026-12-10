"""GPU allocations per pod from `kubectl get pods -A -o json` output (K8S-D01). Read-only, no cluster access of its
own: you pass the JSON. Extended resources counted: nvidia.com/gpu (and MIG slices nvidia.com/mig-*), amd.com/gpu,
gpu.intel.com/*. Limits are what the device plugin allocates; requests must equal them for extended resources."""
from __future__ import annotations

import json
from typing import Any

PREFIXES = ("nvidia.com/gpu", "nvidia.com/mig-", "amd.com/gpu", "gpu.intel.com/")


def gpu_allocations(pods_json: str | dict) -> list[dict[str, Any]]:
    doc = json.loads(pods_json) if isinstance(pods_json, str) else pods_json
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
        raise ValueError("expected the output of `kubectl get pods -A -o json` (an object with items)")
    out = []
    for pod in doc["items"]:
        meta, spec, status = pod.get("metadata") or {}, pod.get("spec") or {}, pod.get("status") or {}
        if status.get("phase") in ("Succeeded", "Failed"):
            continue
        def gpus(c) -> dict[str, int]:
            out_c = {}
            for k, v in (((c.get("resources") or {}).get("limits") or {})).items():
                if k.startswith(PREFIXES):
                    try:
                        out_c[k] = int(str(v))
                    except ValueError:
                        raise ValueError(f"{meta.get('namespace')}/{meta.get('name')}: {k} limit {v!r} is not an integer") from None
            return out_c
        # Kubernetes' effective request (with native sidecars, KEP-753; B3 verifier F09): each plain init container
        # runs beside the sidecars started before it; app containers run beside all sidecars.
        sidecars: dict[str, int] = {}
        init_peak: dict[str, int] = {}
        for c in spec.get("initContainers") or []:
            g = gpus(c)
            if c.get("restartPolicy") == "Always":
                for k, n in g.items():
                    sidecars[k] = sidecars.get(k, 0) + n
            else:
                for k in set(g) | set(sidecars):
                    init_peak[k] = max(init_peak.get(k, 0), g.get(k, 0) + sidecars.get(k, 0))
        app: dict[str, int] = dict(sidecars)
        for c in spec.get("containers") or []:
            for k, n in gpus(c).items():
                app[k] = app.get(k, 0) + n
        res = {k: max(app.get(k, 0), init_peak.get(k, 0)) for k in set(app) | set(init_peak)}
        res = {k: v for k, v in res.items() if v}
        if res:
            out.append({"namespace": meta.get("namespace", ""), "pod": meta.get("name", ""), "node": spec.get("nodeName"),
                        "phase": status.get("phase"), "gpus": res})
    return sorted(out, key=lambda r: (r["node"] or "", r["namespace"], r["pod"]))
