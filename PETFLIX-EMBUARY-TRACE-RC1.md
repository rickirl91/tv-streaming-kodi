# PETFLIX Embuary Helper trace RC1 — manual review only

The initial publication run failed at the MIT mirror download (60-second connection timeout). The checksum-gated mirror fallback run [49105086705](https://github.com/rickirl91/tv-streaming-kodi/actions/runs/49105086705) succeeded. The package and index were committed in 29f5da73ee848fedaa66163a69b579b9841ea4fd.

Package: script.embuary.helper-2.0.8-petflix-trace-rc1.zip
SHA-256: 53dadbe3dde8d9769d02bb1bb52b64256c9477fa56d8f69fbead032e59d39580
Size: 792121 bytes
Git blob: a4aa29472f7bdfb719ae3b0fa2fb87abdba74551

The Git blob matches the locally reproduced ZIP byte for byte. Public upstream 2.0.8 source only, GPL-2.0-only, original manifest preserved, temporary phase logging and dated modification notice, full corresponding source and licence included. No private backup content. [Review and build source](https://github.com/rickirl91/tv-streaming-kodi/tree/bd6c73940d6d865bb32e7f2b47a476362fb5d702/src/petflix_shutdown_trace).

This ordinary commit also allows the existing branch-based Pages publication to pick up the workflow-generated ZIP and index. Pages live delivery is not independently verified. Confirm the live ZIP checksum on the Mac before supervised installation.

Guest switching remains HOLD. Require a fresh affected-file checkpoint and confirmed rollback route before installing. The operator already verified 2.0.8 in the official repository version picker and exact source equality between the official package and prior backup. No uninstall, no profile switch, and no additional provider installation at this stage. Validate same-version replacement, source bytes, settings and repository restoration before expanding to other services.
