# AlphaX Company Hub

**One login for the whole group. Pick the company you are working in, and see only that company's world.**

AlphaX Company Hub is a separate Frappe app for ERPNext **v15 and v16**. It adds a company switcher to the desk, defaults every new transaction to the selected company, shows each company only the workspaces mapped to it, and enforces data isolation server-side with standard ERPNext User Permissions. It makes no changes to Frappe or ERPNext core.

Version 1.2.0 · Neotec Integrated Solutions · Proprietary

---

## Features

| Feature | How it works |
|---|---|
| Company switcher | A dropdown in the v15 navbar, or at the top of the v16 sidebar. It falls back to a floating pill if neither is found. Searchable when a user has more than 7 companies. Supports RTL and Arabic company names. |
| Remembered selection | Stored as a per-user default (`company_hub_active`), so it survives logout. |
| Transaction defaults | On every switch, the user's `company` default is set and the matching Company User Permission is flagged **Is Default**. ERPNext's own defaulting then picks it up in every form, report filter and `:Company` default, on both client and server. |
| Per-company workspaces | **Company Workspace Map** lists workspaces and/or whole modules per company. Unmapped workspaces disappear from the sidebar and the boot payload, and direct links to them are refused server-side. On v16, a module left with no mapped workspace is also removed from the app rail and dock. |
| Server-side isolation | Every managed user gets `allow = Company` User Permissions with *apply to all doctypes*, so records stay protected in lists, reports, search, link fields and direct URLs. |
| Two isolation modes | **Allowed Companies**: the user sees all companies granted to them. **Active Company Only**: permissions are narrowed to the company picked in the switcher. |
| Group management | Group managers have no Company restrictions and can switch to **All Companies (Group View)**, with a consolidated **Group Overview** page and a **Company Hub Group Snapshot** report built from the General Ledger, per company and per currency. |
| Wrong-company guard | When a new desk document's Company differs from the active company, Company Hub can warn (the default), block, or do nothing. Imports, API calls, background jobs and group managers are never affected. |
| Admin helper | **Company User Access** holds one record per user. Use the **Grant Company Access** bulk dialog to grant companies to many users at once. **Re-apply User Permissions for All Users** in Settings re-runs enforcement. |
| Bilingual | Arabic translations are included (`translations/ar.csv`). |

## Working-context dimensions

Besides Company, users can choose a working **Cost Center, Branch, Department, Project** or any **accounting dimension** from the switcher, in one of three modes:

| Mode | What it means |
|---|---|
| **Single** | One value. New documents default to it, in both header and item rows. |
| **Multiple** | Several values. The first is the default. With *Enforce*, records are limited to the set. |
| **All** | No default. With *Enforce*, the user sees all values allowed on their access record. |

- **Admin setup**: in Company Hub Settings → *Working Context Dimensions*, set the allowed modes, the default mode, whether the dimension defaults on new transactions, and whether it is enforced.
- **Per-user limits**: Company User Access → *Dimension Access* lists the values a user may pick. A dimension with no rows there is unrestricted.
- **Company-bound dimensions** (Cost Center, Department, Project) follow the active company and reset when it changes.
- **Visibility**: users only see dimensions they can link in ERPNext. For example, Branch needs an HR role.
- **Enforcement caution**: Frappe also applies User Permissions to item rows. Enforcing Cost Center therefore blocks saving a document whose items carry another cost center. Test this before enabling it for finance users.

## Two deployment models

| | **Single Site** (default) | **Hub + Member sites** |
|---|---|---|
| Where companies live | All in one database | Each company (or set of companies) on its own site |
| Login | One login | One login through the hub (OAuth single sign-on) |
| Switching | Company dropdown | Company dropdown, plus a *Group sites* list that opens other sites already signed in |
| Isolation | User Permissions | Separate databases, plus User Permissions inside each site if it has several companies |
| Group view | Live from the ledger | Hub merges member snapshots (hourly, or live on demand) under the parent company |
| User setup | Company User Access | Company User Access on the hub also provisions users and roles on member sites |

Both can be mixed: a member site with several companies still uses every single-site feature internally.

### Setting up a multi-site group
1. **Every site**: install the app.
2. **Member site** → Company Hub Settings: set *Deployment Mode = Member* and a site name, then click **Generate Link Key** and copy the URL, key and secret.
3. **Hub site** → Company Hub Settings: set *Deployment Mode = Hub* and a site name.
4. **Hub** → *Group Member Site* → New: paste the member URL, key and secret, and pick the parent company. Then use **Actions → Test Connection → Set up Single Sign-On → Sync Now**.
5. **Hub** → *Company User Access*: add **Member Sites** and **Roles on Member Sites** for each user. They are created on those sites automatically.
6. Users now see *Group sites* in the switcher. Opening one signs them in through the hub.

Security notes:
- The link user on a member can only call Company Hub's link endpoints: ping, snapshot, provision user, configure SSO and receive the directory.
- Provisioning can only add ordinary roles. Privileged roles are refused on the member side.
- Member logins are set to *Deny sign-ups*, so only provisioned users can sign in through the hub.
- Rotate a link key by clicking **Generate Link Key** again, then updating the hub record.

## Architecture: upgrade-safe by design

- **No core edits, no monkeypatched files.** One method, `frappe.desk.desktop.Workspace.is_permitted`, is *wrapped* at request start (the `before_request` / `before_job` hooks). The original check always runs first, and Company Hub can only narrow its result. v15's `get_workspace_sidebar_items` and v16's `get_workspaces` (used by the sidebar, dock and desk views) both pass through this method.
- `frappe.desk.desktop.get_desktop_page` is overridden through `override_whitelisted_methods`. It checks the workspace, then delegates to the original.
- Isolation uses **standard ERPNext User Permissions**. Nothing custom is added to queries.
- Assets are plain files (`app_include_js` / `app_include_css`), so no bundler step is needed on either version.
- All logic lives in versioned Python controllers. The seeders (role and settings) are idempotent and run on install and on every migrate.

## Installation

### Frappe Cloud
1. Push this folder to a private GitHub repo (repo root = this folder).
2. In Frappe Cloud, go to **Apps → Add App → GitHub** and pick the repo/branch, then add it to your bench group and deploy.
3. Install **AlphaX Company Hub** on the site. ERPNext must already be installed.

### Self-hosted bench
```bash
bench get-app https://github.com/<org>/alphax_company_hub.git
bench --site <site> install-app alphax_company_hub
bench build --app alphax_company_hub   # optional; assets are served as plain files
bench restart
```

## Setup (about 10 minutes)

1. **Company Hub Settings**: choose the isolation mode, the guard mode (Warn/Block/Off), what companies without a mapping show, and the always-visible workspaces (Home, Tools, Users and Settings are seeded).
2. **Company Workspace Map**: create one record per company. Add workspaces directly, or use **Add Workspaces from Modules**. Optionally set a landing workspace and a badge colour.
   - *Construction subsidiary*: Projects, Buying, Stock
   - *Property subsidiary*: your lease/landlord workspaces
   - *Security subsidiary*: your operations workspaces
3. **Company User Access**: from the list, click **Grant Company Access**, select users and companies, then save. User Permissions are created immediately.
4. **Group managers**: tick **Group Manager** on their access record, or give them the role *Company Hub Group Manager*. System Managers are treated as group managers by default (configurable).

## Testing

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app alphax_company_hub
python3 verify_tree.py        # structural guard, no site needed
```

## Things to know

- **Workspace Managers** bypass Frappe's own sidebar filter. Tick *Also Hide for Workspace Managers* to hide unmapped workspaces for them in the browser too. Their data access is still governed by User Permissions.
- **Administrator** is never restricted.
- **Company User Access is authoritative** for a managed user's `allow = Company` User Permissions. Hand-made Company permissions for that user are replaced on save. Other User Permissions (Cost Center, Warehouse and so on) are never touched.
- **Deleting an access record keeps the user's Company permissions**, because silently widening access is the unsafe direction. Remove them from *User Permission* if you really intend to.
- After changing **Isolation Mode**, click **Re-apply User Permissions for All Users**.
- **Script reports that use raw SQL** rely on Frappe filtering report rows by User Permissions. Check the key financial reports for each client during UAT.
- **Uninstall** removes Company Hub's user defaults but keeps User Permissions, for the same safety reason as above.

## Files

```
alphax_company_hub/
├── hub.py                  core: allowed/active company, sync of User Permissions, visibility
├── api.py                  switch_company, get_context, bulk_grant, resync_all
├── boot.py                 frappe.boot.company_hub payload
├── guard.py                wrong-company guard (before_insert on all doctypes)
├── consolidated.py         group snapshot from GL
├── overrides/desktop.py    is_permitted wrapper + get_desktop_page override
├── install.py              idempotent seeders
├── public/js/company_hub.js, public/css/company_hub.css
├── company_hub/doctype/    Settings, Workspace Map, User Access (+3 child tables)
├── company_hub/page/company_hub_group/            Group Overview
├── company_hub/report/company_hub_group_snapshot/ Script Report
└── tests/test_company_hub.py
```
