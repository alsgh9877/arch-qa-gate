# Third-Party Licenses and Notices

Last updated: 2026-12-19

This file inventories third-party components and data referenced by the
Arch-QA Gate project. The core engine `arch_qa_gate` and the offline
dashboard are MIT-licensed; the QGIS plugin package `qgis_arch_qa_mvp` is
GPL-3.0-or-later. When the plugin ZIP bundles the core engine, that bundled
copy is distributed under GPL-3.0-or-later; the upstream core repository keeps
its MIT notice.

## Runtime dependencies

| Component | Version | License | Use | Status |
|---|---|---|---|---|
| Python standard library | 3.10+ | PSF License | Only runtime dependency of the core | No third-party package required |
| QGIS / PyQt | 3.28–3.99 | QGIS: GPL-2.0-or-later; PyQt: GPL-3.0 or commercial | Host application (not bundled) | Required only inside QGIS |

## Plugin and core licensing

| Asset | Repository path | License | Notes |
|---|---|---|---|
| Core engine `arch_qa_gate` | `arch_qa_gate/` | MIT | No QGIS import; CLI + JSON boundary only |
| Offline dashboard HTML | `arch_ops_dashboard_v0.3.html` (reference copy in test fixtures) | MIT | Browser-only; no network calls |
| QGIS plugin `qgis_arch_qa_mvp` | `qgis_arch_qa_mvp/` | GPL-3.0-or-later | Full GPL-3.0 text in `LICENSE` |

## Referenced research assets (not bundled)

| Asset | License | Use in this project | Status |
|---|---|---|---|
| `rcarbon` / IntCal20 calibration data | GPL (code); IntCal20 data terms require verification with the original source | Muse 1 spec only (`overseas_method_kr_spec.md`); no code copied | **Unverified — recheck terms before any distribution** |
| `tabula` / `kairos` | GPL (R packages) | Not adopted (deferred in Muse 1 spec) | Not bundled |
| `open-archaeo` repository list | CC0 / project-specific | Market survey only | Not bundled |
| `lzpxilfe` QGIS plugins | MIT / GPL-2.0 mix (verified per repo) | Reference evaluation only | Not bundled |

## Privacy and inheritance constraints

- Release ZIPs must not contain real names, land-lot addresses, or real site coordinates.
- Example data in tests and screenshots are synthetic fixtures only.
- No GPL-incompatible code copied from referenced GPL projects.
- IntCal20 data license verification remains an open item before any distribution.
