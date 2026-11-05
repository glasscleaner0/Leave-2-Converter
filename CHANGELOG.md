# v0.5.1 Public Beta

- Fixed frozen Windows HTTPS downloads by including the SSL runtime certificate resource. Startup checks now construct a verified HTTPS context; release validation includes a real cold-cache frozen download and complete private-fixture Loader install/rollback.

- Removed official title-update payloads from the distributed Loader patch bundle. The supported package is downloaded from Xbox Unity, verified and applied locally to the user's original files.
- Patch Me Up!! automatically reuses a verified cached update or downloads it when needed. I have the title update imports an existing original package after verification.
- Retained exact-file checks, transactional installation, backups and clean rollback.
- Nonstandard ISO output names trigger an offer to append .iso. Declining opens a compatibility warning with Proceed Anyway or Cancel. Existing .iso/.ISO names need no prompt; output overwrite protection remains enforced.
- Alternate zip0.zip/zip1.zip game layouts are not supported in this build; the supported layout uses .360.zip names.

