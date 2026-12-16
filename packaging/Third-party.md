# Redistributed software

ChemPipe is distributed under the accompanying MIT LICENSE. On macOS see Contents/Resources/Notices for conda package notices, package sources and build identifiers. The runtime also contains package license files. These components retain their own terms. ChemPipe imposes no additional agreement.

The bundled CPython 3.12.10 Windows embeddable distribution includes its PSF license and component notices in runtime/LICENSE.txt. The distribution includes its supplied Microsoft Visual C++ runtime DLLs.

The installed runtime/packages directory retains the license texts, notices and data-file attributions distributed with the pinned binary wheels. These include RDKit (BSD-3-Clause), ChEMBL Structure Pipeline (MIT), NumPy (BSD-3-Clause plus bundled numerical library notices), Pillow (MIT-CMU and component notices), psutil (BSD-3-Clause) and setuptools (MIT and vendored component notices). RDKit data and fonts carry their accompanying notices. Dependency versions are recorded in requirements.txt.

The installer and uninstaller use Inno Setup by Jordan Russell and Martijn Laan. Its license is included in Inno-Setup-license.txt. The compiler is used only during the build.
