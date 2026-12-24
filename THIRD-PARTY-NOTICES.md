# Third-party notices

MAI's own code and documents are under the MIT licence ([LICENSE](LICENSE)). This repository holds no third-party code.

## Python, in the installation package

The package `MAI-Setup-v<version>.zip` also holds the Python interpreter. **It keeps its own licence. MAI's MIT licence does not apply to it.**

| | |
|---|---|
| What | Python 3.14.9, Windows embeddable package (64-bit), unchanged |
| Source | <https://www.python.org/ftp/python/3.14.9/python-3.14.9-embed-amd64.zip> |
| SHA-256 | `3c01d7cfc666f746a6f064f60fb2156ab0ec464d3d738ab796371a46a9bb24a2` |
| Copyright | Python Software Foundation and the other holders named in its licence file |
| Licence | Python Software Foundation License Version 2, and the other licences in its licence file |
| Licence file | `MAI/python/LICENSE.txt` in the package. After installation: `LICENSE.txt` in the folder of MAI's own Python, under `%LOCALAPPDATA%\MAI\python` |

That licence file also holds the terms of software that is built into Python for Windows, among them Microsoft Distributable Code, bzip2, libffi, OpenSSL (Apache License 2.0), Zstandard and Tcl/Tk.

Whoever distributes the package further must keep that licence file in it and follow its terms. They include the conditions for Microsoft Distributable Code, under "Additional Conditions for this Windows binary build".

The build tool `tools/build_setup.py` downloads this Python from python.org and stops when its SHA-256 is not the one above.
