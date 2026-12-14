# Changelog

## 1.0.0 - 2026-12-13
- Company switcher for the v15 navbar and v16 sidebar, with a floating fallback, search, RTL and Arabic names
- Active company remembered per user; transaction defaults through the user default and the default User Permission
- Company Workspace Map: per-company workspaces and modules, landing workspace and badge colour
- Server-side workspace filtering (wrapped `Workspace.is_permitted`) and a refusal for direct workspace URLs
- v16: modules with no mapped workspace are removed from the app rail and dock
- Company User Access with automatic User Permission sync, a bulk grant dialog and re-sync for all users
- Isolation modes: Allowed Companies / Active Company Only
- Group managers: All Companies view, Group Overview page and Group Snapshot report (GL-based, per currency)
- Wrong-company guard (Off / Warn / Block) on desk saves
- Arabic translations, idempotent seeders, verify_tree.py, integration test suite (11 tests, v15 + v16)
