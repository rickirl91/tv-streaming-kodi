# PETFLIX family switching 0.1.8 (supervised candidate)
Xbox 19 December: 0.1.7 installed but route refused at the reviewed Skin Variables 2.3.20 check. User screenshots showed repository details for 2.3.21 and 2.3.23, not conclusive installed version. Do not downgrade or update the dependency to meet a hard-coded version.

Reviewed upstream jurialmunkey/script.skinvariables commits:
- 2.3.20: 18d63b7ea5300272ec80965498e7c5bac2e5b87d
- 2.3.21: 160cfd3021b36d950e54c59c3a65e9172948147a
- 2.3.22: 83066cfa321fa9b3087f0a2f5d5a00c86577a454
- 2.3.23: b9a93466a727991c496e5a6d91d753716246ce30

GitHub compare: 2.3.21/22 changes confined to skinsettings/scriptwindow and version metadata. 2.3.23 changes shortcut template build/document/part/lookup and other code. Native selector uses exact AF3 3.7.3 XML and Kodi's LoadProfile(prompt), not Skin Variables generator logic. Allow only reviewed versions and verify seven scoped public source files by SHA-256, with exact addon path. This is scoped compatibility evidence, not proof of full upstream source parity or native Xbox behavior. 2.3.23 menu generation/writes remain blocked. No relaxed native profile or PIN gate. Exact 0.1.7 native XML and 0.1.6 rollback retained.

From Cricky install Switch Selector 0.1.8 and then Switch Route 0.1.8. Open Switch Route; choose compatibility and native security report, or it displays automatically if the activation guard fails. Do not change Skin Variables versions. Report results. If native source check passes and child config/route are ready, install/upgrade native window and restart only for supervised acceptance. If any source differs, do not bypass; compare the exact installed dependency source.
