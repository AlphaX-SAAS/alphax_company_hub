# Changelog

## 1.1.0 - 2026-12-14
Multi-site groups (one database per company), alongside the existing single-site mode.
- New setting **Deployment Mode**: Single Site (unchanged behaviour), Hub, or Member
- **Group Member Site** registry on the hub: URL, link key, parent company, status, companies, last sync
- **Link key**: a dedicated user on each site that holds only the *Company Hub Link* role; the hub uses its API key
- **Single sign-on**: the hub acts as the OAuth provider; members get a "Company Hub" login. Switching sites needs no second password
- **User provisioning**: Company User Access on the hub has Member Sites and Roles; users are created, updated or disabled on member sites. Privileged roles (System Manager, Administrator, Workspace Manager, link role) are always refused
- **Switcher**: lists the group sites each user may open, on the hub and on every member (directory pushed by the hub)
- **Group Overview** on the hub merges member companies under the parent company set per member site; cached hourly, with a "Refresh live from sites" button and "as of" stamps; unreachable sites shown as warnings
- Hourly scheduled sync (hub only)
- Tests: 6 new multi-site tests, and an end-to-end two-site run (connect, SSO setup, provision, sync, real OAuth sign-in)

## 1.0.1 - 2026-12-14
- Group Overview now follows the company tree (Company > Parent Company):
  - one "Group consolidated" block per parent = the parent's own books + all its subsidiaries
  - the parent's card is labelled "own books only", and subsidiaries show which parent they belong to
  - the "All companies" block appears only when companies are not all under one parent (no duplicate totals)
  - companies with no parent and no subsidiaries are listed as "Standalone companies"
- Group Snapshot report: Parent Company column, tree view, group rows
- Negative receivables and payables are highlighted
- Footnote: group figures are a straight sum; inter-company balances are not eliminated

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
