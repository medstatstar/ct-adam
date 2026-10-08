# Clinical Trial ADaM Expert (ct-adam)

[🇨🇳 中文](./README_zh-CN.md) | [🇺🇸 English (Current)](#)

> **Tier: C (processes confidential data locally · no egress)** | Lifecycle stage: ⑤/⑥ Data management → Statistical analysis

Derives compliant **SDTM** into analysis-ready **ADaM** datasets (ADSL / BDS / OCCDS / ADTTE), including derived variables such as baseline, change, and analysis flags, with full end-to-end traceability. **Runs entirely locally; confidential data never leaves the machine.**

<div align="center">
  <img src="assets/icon.svg" width="240" height="240" alt="ct-adam logo"/>
</div>

## Core Capabilities

| Unit | Description | Python engine status |
|---|---|---|
| U1 Read SDTM | Consumes the compliant SDTM produced by ct-sdtm | ✅ |
| U2 Build ADSL | Subject-level analysis dataset (treatment, population flags, baseline) | ✅ `build_adsl()` |
| U3 BDS / OCCDS | Analysis datasets ADAE / ADLB / ADVS (PARAM/PARAMCD/AVAL/AVISIT/ABLFL/BASE/CHG/PCHG/ADY/TRTEMFL) | ✅ `build_bds()` |
| U4 ADTTE | Survival-analysis-ready dataset | ⬜ R template illustration only |
| U5 Derived variables | Baseline / change / analysis flag / combined period + traceability | 🟨 Partial (includes SRCDOM/SRCSEQ source-traceability columns) |
| U6 Export XPT + metadata | For downstream consumption by ct-analysis / ct-tlf / ct-csr | ⬜ CSV only for now |

## Tech Stack

- **Python (default engine, zero dependencies)**: `scripts/adam_build.py` — deterministic derivation, standard library only, shipped with regression tests.
- **R (optional enhancement)**: `admiral` (the flagship ADaM derivation package), `metacore`/`metatools`, `xportr`, `haven`.
- Therapeutic-area extensions (as needed): `admiralonco` / `admiralneuro` / `admiralvaccine`, etc.

## Quick Start

```bash
# Derive ADSL (default)
python scripts/adam_build.py --sdtm out/sdtm --out out/adam

# Derive the event-level analysis datasets as well
python scripts/adam_build.py --sdtm out/sdtm --out out/adam --datasets ADSL,ADAE,ADLB,ADVS

# Preview the summary only, write no files
python scripts/adam_build.py --sdtm out/sdtm --out out/adam --datasets ADSL,ADAE --preview
```

## Security Model

- `network: none` by default; confidential data stays local throughout and is never transmitted.
- `--preview` prints the derivation summary only and writes no files; the optional R engine prints only the `install.packages()` command by default, and installs only when you pass `--install` explicitly.
- Input path allowlist validation plus output de-identification, eliminating injection / RCE.

---

## Confidentiality Notice

> The CT series consists of 20+ specialized domain skills, organized into **two tiers — A, B** — by "whether the input contains confidential information" (network / egress / publish are independent orthogonal attributes; see ct-base §11), providing full coverage of the entire new-drug clinical trial (Clinical Trial) lifecycle.
>
> - **Tier A (non-confidential input)**: run fully locally using only ordinary data; Tier A may need external public retrieval but involves no confidential information. These skills are published openly on GitHub.
> - **Tier B (confidential input)**: accept strictly confidential clinical-trial data / protocols / CRFs from pharma sponsors (e.g., ct-analysis, ct-sdtm, ct-protocol, ct-eligibility); Tier B is processed locally and never leaves the boundary (egress=none), or additionally requires policy approval (egress=approval-req, e.g. ct-eligibility). Tier B packages contain zero confidential data but are NOT publicly published (stays fully local) — confidential input never ships with the package or leaves the machine. For custom / on-prem deployment, contact the author.
>
> 📧 Contact: medstatstar@gmail.com (Wintone Zhang / 张文彤)
---

For feature requests, bug reports, or other feedback, please contact the author directly at medstatstar@gmail.com (Wintone Zhang / 张文彤).
