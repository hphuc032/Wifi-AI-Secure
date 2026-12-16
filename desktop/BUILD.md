# WiFi-AI Secure P2D | Windows x64 build record

Experimental 0.1.0, web baseline 576db9688baabb1516c464c8bce50fc90614de94. Only the desktop folder adds code. The installed dashboard opens in the system browser. No Windows service, network adapter access, model training or automatic external download is part of the launcher.

## Build

From a clean checkout, use Windows x64, PowerShell 7.4+, Git, 7-Zip, .NET Framework 4.8 with csc.exe and a builder CPython 3.11 x64 with pip. Create the ignored .venv directory if necessary. The build machine needs Internet access. End users do not need a Python installation. The build script automates the staging, compile, smoke and packaging steps used for this build. Dependency versions are fixed but PyPI wheel hashes are not locked. The NSIS digest records the downloaded compiler. Sign and independently review dependencies before broader distribution.

~~~powershell
./desktop/build.ps1 -Stage .venv/p2d-clean -BuilderPython .venv/app-check/Scripts/python.exe
~~~

Run from a new stage every time. Only tracked src and scripts/awid3_demo.py are exported from HEAD. Installer allows a fresh per-user installation and uses an explicit uninstall list. The installer stays outside Git. Do not bundle private releases. See [user instructions](README.md).

## Local verification

- Installer WiFi-AI Secure P2D Setup.exe, 212445939 bytes, SHA-256 4BFDD4519D4438ADBA833231CE063D7DD7D444855342C6A464A586700D208B4A. Unsigned. Current-user installation succeeded. Verified Start and Desktop shortcuts and the uninstall executable. Uninstallation was not exercised.
- Signed CPython 3.11.9 embedded runtime imported Streamlit 1.67.0, XGBoost 3.1.3 and APP modules. Staging smoke with restricted PATH verified HTTP startup, rejection of an invalid archive, private session cleanup, SQLite creation and shutdown. No model was loaded.
- Installed launcher --check exited 0 after service readiness and shutdown. The installed interpreter ran desktop/check_views.py against a temporary database. All seven Streamlit pages and persisted/mock selectors rendered without application errors. This is a Streamlit AppTest run, not manual browser or disconnected clean-VM testing.
- The private Binary and Multiclass model export was unavailable. End-to-end AWID3 validation replay and probability parity remain untested on P2D. Only the exact approved archive is accepted. Closing the launcher normally stops the services. Closing a browser tab alone does not.
- APP-12.2 stays experimental on localhost. No change to G2/G3/G4 BLOCKED, G5 NOT READY, Wave 3 BLOCKED, official inference or live capture DISABLED.
