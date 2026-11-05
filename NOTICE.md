# Source, patch data and third-party components

Original Python application: Copyright (C) 2026 Leave 2 Converter contributors. GNU GPL version 3; see LICENSE. This program comes without warranty. This license does not change third-party tool, artwork or game-content licenses.

MakeGameData and optional FFmpeg run as external processes. SDK executable/DLL files are temporarily copied from the user's installation into a private conversion workspace; these copies are excluded from the release. No SDK implementation code, SDK headers, MakeGameData/SDK binaries or FFmpeg binaries are bundled.

This release bundles no official title-update package, executable patches, updated game modules, update resource archive or avatar-awards data. Those inputs are downloaded and verified locally. Loader-only recipes require that verified input plus the user's game; they are not clean-to-title-update reconstruction patches. Modified menu definitions may contain Valve-authored portions and remain subject to their separate ownership; GPL licensing of our code is not a claim that game assets are GPL. The GPL Rust update backend and Loader image editor are accompanied by corresponding source and notices. Publisher RSA authentication and hardware certification are not claimed.

The format readers/writers and orchestration are project code. Thin-ICE attributes algorithm/constants to Matthew Kwan's public-domain ICE reference. NAV verification was cross-checked against KitRifty/sourcepawn-navmesh. These are format/algorithm references, not bundled proprietary SDK implementation code.

x360-convert 0.2.0 retains its 0BSD license, source and THIRD-PARTY-NOTICES under tools/x360-convert. Preserve its Rust/compiler and MinGW-w64 runtime notices. No God2Iso, Iso2God or Exiso binaries or implementation code are included.

The Windows application bundles Python 3.12 and Tcl/Tk, including the public certificate resource required by this Python SSL runtime. No private certificate keys or personal certificate-store exports are included. Their licenses and PyInstaller's distribution notice/bootloader exception are included under THIRD-PARTY-NOTICES. Build tools themselves are not application runtime dependencies. See BUILDING.md and BUILD-INFO.json.

Vanilla/medkit artwork was supplied for this project by the project owner. This is an unofficial community tool; Valve's names, marks and third-party material remain their owners' property.
