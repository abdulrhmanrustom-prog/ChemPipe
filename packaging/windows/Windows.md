# Windows installation

ChemPipe 1.0.0 targets Windows 11 on Intel/AMD x64 with a default web browser. Download ChemPipe_Setup.exe from the v1.0.0 GitHub release while signed in to an account with repository access. Compare the SHA-256 checksum with the release checksum using Get-FileHash if desired. The installer is unsigned. Windows SmartScreen may display an unfamiliar publisher warning.

Run the installer as your usual Windows user. Select a dedicated installation directory, finish the wizard and open ChemPipe. The installer creates a Desktop shortcut and a ChemPipe folder in the Start menu. Open Database and select your own file or examples/chemical_fixture.csv in the application directory. The runtime and chemical catalogs are bundled. Processing works offline.

Opening the shortcut again reopens the current local session in your default browser. Download results before ending the session. To exit, choose Start > ChemPipe > Stop ChemPipe. Closing a browser tab leaves the server running. Windows Settings > Apps > Installed apps > ChemPipe > Uninstall removes the installed programs and shortcuts.

Before an update, download your results, stop ChemPipe and install into the same directory. Registered workflows are stored in %LOCALAPPDATA%\ChemWorkflow\workflows.sqlite3. Exported configuration files and results stay wherever you save them. The installer and uninstaller leave these files in place. Session data is temporary.

## Building the installer

On Windows x64 with Python 3.12, run `py -3.12 packaging/windows/build.py C:\build\ChemPipe-1.0.0` from the repository. Choose a new output directory. The script verifies pinned SHA-256 hashes for the CPython embeddable runtime, all wheels and Inno Setup. It produces ChemPipe_Setup.exe and SHA256SUMS.txt. An optional --cache directory may contain the named archives and wheels for a fully offline build. Build tools are required only by maintainers. Rebuilds can have different binary timestamps.
For managed accounts that prohibit Windows Settings registration, an administrator or support technician can run the same installer with /SettingsRegistration=0. In this mode use Start > ChemPipe > Uninstall ChemPipe. Normal installation registers ChemPipe in Windows Settings.
