# SmartTasks / IAIso dependency & link matrix

Generated from the repos' own manifests (pyproject / Cargo / package.json `dependencies` and extras). An edge **A → B** means A declares a dependency on B (B is a *supporting* repo for A; A is a *dependent* of B). Runtime-only composition that isn't a declared package dependency is not drawn here.

## Full graph

```mermaid
flowchart LR
  sf_smartagency([sf-smartagency]) --> IAISO([IAISO])
  sf_smartfabric([sf-smartfabric]) --> IAISO([IAISO])
  sf_smartgate([sf-smartgate]) --> IAISO([IAISO])
  IAISO([IAISO]) --> iaiso_governor([iaiso-governor])
  IAISO([IAISO]) --> iaiso_integrations([iaiso-integrations])
  IAISO([IAISO]) --> iaiso_layer0_governor([iaiso-layer0-governor])
  sf_consentsync([sf-consentsync]) --> iaiso_layer0_governor([iaiso-layer0-governor])
  sf_smartgate([sf-smartgate]) --> iaiso_layer0_governor([iaiso-layer0-governor])
  sf_smartfabric([sf-smartfabric]) --> sf_smartagency([sf-smartagency])
  IAISO([IAISO]) --> sf_smartfallback([sf-smartfallback])
  IAISO([IAISO]) --> sf_smarthardwareguard([sf-smarthardwareguard])
  iaiso_governor_rs([iaiso-governor-rs]) --> sf_smartnetguard([sf-smartnetguard])
  iaiso_governor_rs([iaiso-governor-rs]) --> sf_smartvehicleguard([sf-smartvehicleguard])
```

*(arrows point from a supporting repo up into the repo that depends on it)*

## Matrix

| Repo | Depends on (supporting) | Used by (dependents) |
|---|---|---|
| **[IAISO](https://github.com/SmartTasksOrg/IAISO)** | [sf-smartagency](https://github.com/SmartTasksOrg/sf-smartagency), [sf-smartfabric](https://github.com/SmartTasksOrg/sf-smartfabric), [sf-smartgate](https://github.com/SmartTasksOrg/sf-smartgate) | [iaiso-governor](https://github.com/SmartTasksOrg/iaiso-governor), [iaiso-integrations](https://github.com/SmartTasksOrg/iaiso-integrations), [iaiso-layer0-governor](https://github.com/SmartTasksOrg/iaiso-layer0-governor), [sf-smartfallback](https://github.com/SmartTasksOrg/sf-smartfallback), [sf-smarthardwareguard](https://github.com/SmartTasksOrg/sf-smarthardwareguard) |
| **[iaiso-governor](https://github.com/SmartTasksOrg/iaiso-governor)** | [IAISO](https://github.com/SmartTasksOrg/IAISO) | — |
| **[iaiso-governor-rs](https://github.com/SmartTasksOrg/iaiso-governor-rs)** | — | [sf-smartnetguard](https://github.com/SmartTasksOrg/sf-smartnetguard), [sf-smartvehicleguard](https://github.com/SmartTasksOrg/sf-smartvehicleguard) |
| **[iaiso-integrations](https://github.com/SmartTasksOrg/iaiso-integrations)** | [IAISO](https://github.com/SmartTasksOrg/IAISO) | — |
| **[iaiso-layer0-governor](https://github.com/SmartTasksOrg/iaiso-layer0-governor)** | [IAISO](https://github.com/SmartTasksOrg/IAISO), [sf-consentsync](https://github.com/SmartTasksOrg/sf-consentsync), [sf-smartgate](https://github.com/SmartTasksOrg/sf-smartgate) | — |
| **[sf-consentsync](https://github.com/SmartTasksOrg/sf-consentsync)** | — | [iaiso-layer0-governor](https://github.com/SmartTasksOrg/iaiso-layer0-governor) |
| **[sf-process-governor](https://github.com/SmartTasksOrg/sf-process-governor)** | — | — |
| **[sf-smartagency](https://github.com/SmartTasksOrg/sf-smartagency)** | [sf-smartfabric](https://github.com/SmartTasksOrg/sf-smartfabric) | [IAISO](https://github.com/SmartTasksOrg/IAISO) |
| **[sf-smartcanary](https://github.com/SmartTasksOrg/sf-smartcanary)** | — | — |
| **[sf-smartcheck](https://github.com/SmartTasksOrg/sf-smartcheck)** | — | — |
| **[sf-smartdelegate](https://github.com/SmartTasksOrg/sf-smartdelegate)** | — | — |
| **[sf-smartfabric](https://github.com/SmartTasksOrg/sf-smartfabric)** | — | [IAISO](https://github.com/SmartTasksOrg/IAISO), [sf-smartagency](https://github.com/SmartTasksOrg/sf-smartagency) |
| **[sf-smartfallback](https://github.com/SmartTasksOrg/sf-smartfallback)** | [IAISO](https://github.com/SmartTasksOrg/IAISO) | — |
| **[sf-smartfeed](https://github.com/SmartTasksOrg/sf-smartfeed)** | — | — |
| **[sf-smartgate](https://github.com/SmartTasksOrg/sf-smartgate)** | — | [IAISO](https://github.com/SmartTasksOrg/IAISO), [iaiso-layer0-governor](https://github.com/SmartTasksOrg/iaiso-layer0-governor) |
| **[sf-smarthardwareguard](https://github.com/SmartTasksOrg/sf-smarthardwareguard)** | [IAISO](https://github.com/SmartTasksOrg/IAISO) | — |
| **[sf-smartllmcost](https://github.com/SmartTasksOrg/sf-smartllmcost)** | — | — |
| **[sf-smartmoat](https://github.com/SmartTasksOrg/sf-smartmoat)** | — | — |
| **[sf-smartnetguard](https://github.com/SmartTasksOrg/sf-smartnetguard)** | [iaiso-governor-rs](https://github.com/SmartTasksOrg/iaiso-governor-rs) | — |
| **[sf-smartpangolin](https://github.com/SmartTasksOrg/sf-smartpangolin)** | — | — |
| **[sf-smartpolicytranslator](https://github.com/SmartTasksOrg/sf-smartpolicytranslator)** | — | — |
| **[sf-smartprompt](https://github.com/SmartTasksOrg/sf-smartprompt)** | — | — |
| **[sf-smartroute](https://github.com/SmartTasksOrg/sf-smartroute)** | — | — |
| **[sf-smartsavant](https://github.com/SmartTasksOrg/sf-smartsavant)** | — | — |
| **[sf-smartseal](https://github.com/SmartTasksOrg/sf-smartseal)** | — | — |
| **[sf-smartsim](https://github.com/SmartTasksOrg/sf-smartsim)** | — | — |
| **[sf-smartstandard](https://github.com/SmartTasksOrg/sf-smartstandard)** | — | — |
| **[sf-smartswitch](https://github.com/SmartTasksOrg/sf-smartswitch)** | — | — |
| **[sf-smartvehicleguard](https://github.com/SmartTasksOrg/sf-smartvehicleguard)** | [iaiso-governor-rs](https://github.com/SmartTasksOrg/iaiso-governor-rs) | — |
| **[sf-smartwatch](https://github.com/SmartTasksOrg/sf-smartwatch)** | — | — |
