# ChemPipe

<img src=".github/logo.png" alt="ChemPipe" width="225">

ChemPipe is an open-source RDKit application for preparing chemical libraries in early-stage drug discovery. You can customize the workflow and save its settings to reproduce a preparation. Processing runs locally in a browser.

## Installation

Choose a package from [Releases](https://github.com/abdulrhmanrustom-prog/ChemPipe/releases/tag/v1.0.0) or download it directly.

[![Download for Windows](.github/download-windows.svg)](https://github.com/abdulrhmanrustom-prog/ChemPipe/releases/download/v1.0.0/ChemPipe_Setup.exe) [![Download for Mac — Apple Silicon](.github/download-apple-silicon.svg)](https://github.com/abdulrhmanrustom-prog/ChemPipe/releases/download/v1.0.0/ChemPipe_macOS_arm64.dmg) [![Download for Mac — Intel](.github/download-intel.svg)](https://github.com/abdulrhmanrustom-prog/ChemPipe/releases/download/v1.0.0/ChemPipe_macOS_x64.dmg)

**Windows 11 x64** — Run the installer and open ChemPipe from Start. Windows may warn that the installer is unsigned.

**macOS 15 or later** — In Apple menu → About This Mac, look for **Chip** (Apple Silicon) or **Processor** (Intel). Open the DMG, drag ChemPipe into Applications and open it there. The apps are unnotarized and Gatekeeper may block launch.

**Linux** — Download the [source archive](https://github.com/abdulrhmanrustom-prog/ChemPipe/archive/refs/tags/v1.0.0.zip). Extract it and run these commands in the extracted directory with Python 3.12 installed.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m chemworkflow gui
```

## Usage

1. In **Database**, import a CSV, SMILES text file or SDF. For the [example CSV](tests/fixtures/chemical_fixture.csv), select `smiles` and `compound_id`.
2. Use the [recommended workflow](Recommended.json) or customize the settings under **Workflow**.
3. Select **Run Workflow**.
4. Download the prepared library, processing report and `Workflow.json`.

![Database preview with the structure and identifier columns selected](.github/database.png)

## Research

The [research directory](research/) contains the datasets, source information and scripts for reproducing the computational experiments, figures and tables.

## Citation

ChemPipe contributors (2026). *ChemPipe* (version 1.0.0) [Computer software]. [Citation metadata](CITATION.cff).

## License

ChemPipe is distributed under the [MIT License](LICENSE). Bundled libraries retain their [third-party licenses](packaging/Third-party.md). [Source notices and checksums](https://github.com/abdulrhmanrustom-prog/ChemPipe/releases/tag/v1.0.0) accompany the installers.
