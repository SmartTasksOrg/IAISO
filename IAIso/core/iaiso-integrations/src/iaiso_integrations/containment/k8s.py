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
        app: dict[str, int] = {}
        init: dict[str, int] = {}
        for group, into, combine in ((spec.get("containers") or [], app, lambda a, b: a + b),
                                     (spec.get("initContainers") or [], init, max)):
            for c in group:
                lim = ((c.get("resources") or {}).get("limits") or {})
                for k, v in lim.items():
                    if k.startswith(PREFIXES):
                        try:
                            n = int(str(v))
                        except ValueError:
                            raise ValueError(f"{meta.get('namespace')}/{meta.get('name')}: {k} limit {v!r} is not an integer") from None
                        into[k] = combine(into.get(k, 0), n)
        # Kubernetes' effective request: the larger of the biggest init container and the sum of the app containers
        res = {k: max(app.get(k, 0), init.get(k, 0)) for k in set(app) | set(init)}
        if res:
            out.append({"namespace": meta.get("namespace", ""), "pod": meta.get("name", ""), "node": spec.get("nodeName"),
                        "phase": status.get("phase"), "gpus": res})
    return sorted(out, key=lambda r: (r["node"] or "", r["namespace"], r["pod"]))
