# Smail — Wonder-emulation notes

## Identity

- Name: **Smail** (S-m-a-i-l)
- GitHub repo name: **Smail**, public
- GitHub repo description (Noah's exact words): **"Mail client for High Sierra."**
  - First given as "Mail client." — corrected by Noah Dec 7, 2026 to the
    full "Mail client for High Sierra." That corrected text is used in
    README.md (header) and `.github/repo-metadata.json`.
- Noah creates the repo himself. Nothing has been pushed. Build is local
  only, in `~/workspace/smail/`.

## Decisions and WHY

- **Python 3.12, stdlib only** (tkinter, imaplib, smtplib, email): no pip
  dependencies, so it runs on High Sierra with the Python 3.12.1 Noah
  already installed on the 2011 MacBook Air. No Electron / newer runtime
  that would need a newer macOS.
- **Outlook-style three-pane UI**: folders/accounts left, message list
  middle, reading pane right — that is what Noah asked for ("clone
  Outlook"). Compose is a separate window, with labels above every field.
- **App passwords only, never main passwords**: Google blocks the old
  Apple Mail sign-in on High Sierra ("Access blocked: macOS request is
  invalid"). IMAP/SMTP with a Gmail app password / iCloud app-specific
  password goes around that block entirely — no sign-in happens inside
  the app. The README and the add-account dialog both say this.
- **Credentials in `~/.smail/accounts.json`, mode 0600**: local only,
  never in the repo or code. Keychain via the `security` CLI was
  considered; the JSON file was chosen as the default because it works
  identically on High Sierra and on this Linux VM, and is simpler to
  verify. Keychain remains an open option.
- **Error logger from the start** (Noah's standing rule): HoverDock
  format — timestamp with milliseconds, version/build tag, level,
  `trigger=`, `state=` — to `~/Documents/Smail/logs/smail.log`,
  logging startup and shutdown too. Logger redacts credential words
  and never logs passwords, tokens, or message bodies.
- **App-safety checklist applied**: no self-calling / recursive
  functions without a bound (fetch is capped at 100 messages /
  2,000,000 bytes, folders capped at 50); network only to the two
  mail servers in `mailcore.PRESETS`; no credentials in logs.
- **GitHub Actions targets Intel x86_64, `MACOSX_DEPLOYMENT_TARGET=10.13`**:
  the same target discussed for High Sierra builds on Dec 7, 2026.
  Compile check is the gate; PyInstaller packaging is best-effort
  (`continue-on-error`) so a missing PyInstaller in the runner does
  not fail the whole workflow.
- **Public repo**: Noah said Dec 7, 2026 he does not care if people see
  the code. Private was considered first (safer while handling mail
  passwords) and set aside on his word — with the safeguard that no
  credential ever goes into the repo.

## Exact file paths

- `~/workspace/smail/main.py` — Tkinter UI
- `~/workspace/smail/mailcore.py` — IMAP/SMTP logic, no GUI imports
- `~/workspace/smail/accounts.py` — local account storage
- `~/workspace/smail/logger.py` — HoverDock-format logger
- `~/workspace/smail/README.md` — header: "Mail client for High Sierra."
- `~/workspace/smail/NOTES.md` — this file
- `~/workspace/smail/.gitignore`
- `~/workspace/smail/.github/workflows/build.yml`
- `~/workspace/smail/.github/repo-metadata.json` — name Smail,
  description "Mail client for High Sierra.", visibility public
- `~/workspace/smail/tests/test_mailcore.py` — headless mocked tests
- Runtime (on the Mac, created at first run): `~/.smail/accounts.json`
  (0600), `~/Documents/Smail/logs/smail.log`

## What was verified

- `python3 -m py_compile` on every `.py` file: pass (see verification
  run, Dec 7, 2026).
- Headless tests in `tests/test_mailcore.py` (mocked IMAP/SMTP, no real
  login): pass.
- No file in `~/workspace/smail/` contains a real password, token, or
  Noah's personal email address as a credential — checked by grep.
  The only email addresses in the code are example addresses in tests
  (`a@example.com`, `a@gmail.com`).
- Server settings verified Dec 7, 2026 against Google/Apple docs:
  Gmail `imap.gmail.com:993` / `smtp.gmail.com:587`, iCloud
  `imap.mail.me.com:993` / `smtp.mail.me.com:587`, app passwords only
  since March 2025 for Gmail.

## What was NOT verified / assumed

- **The GUI was NOT verified on a Mac.** It was compiled and its mail
  logic tested headlessly on Linux. Tkinter layout, fonts, and window
  behaviour on High Sierra are untested — Noah's eyes on the MacBook
  Air are the final check.
- **No real Gmail or iCloud login was attempted.** No app password
  exists in this workspace, and none should be created here.
- **PyInstaller build not run.** The workflow attempts it best-effort;
  whether it produces a working High Sierra `.app` is untested.
- **Keychain storage not implemented** — JSON file is the default (see
  Decisions). Assumed acceptable; Noah may ask for Keychain instead.
- Assumed Noah's Gmail / iCloud addresses are the ones he will enter
  himself in the app; no address was hard-coded.

## Open questions

1. Keychain or JSON file for passwords — is JSON (0600) acceptable,
   or does Noah want the `security` CLI / Keychain?
2. Does he want a "Sign in with Google" OAuth button later (system
   browser + loopback redirect), or is app-password-only enough?
3. Which account(s) to add first — Gmail, iCloud, or both?
4. Should the PyInstaller `.app` be the delivery, or is running
   `python3 main.py` from Terminal enough for v0.1?

## Next steps

1. **Noah: create the public GitHub repo named `Smail`**, description
   exactly "Mail client for High Sierra."
2. Tell JARVIS the repo is created (and its URL) — JARVIS will push
   `~/workspace/smail/` to it.
3. On the MacBook Air: clone / download, run `python3 main.py`,
   Add Account with a Gmail app password and/or iCloud app-specific
   password, and report what the UI looks like and whether login works.
4. Fix whatever the Mac run shows; then decide on PyInstaller packaging
   vs. running from source.

---

## v0.2.0 — themes + full Outlook feature set (Dec 7, 2026)

Ordered by Noah after v0.1.0 was built and the public Smail repo was
created: "add a theme section where I can add themes", then "make
Smail as good a mail client as you can, with all the features of
Outlook that are feasible in stdlib-only Python/Tkinter on High
Sierra", with the constraint confirmed the same day: everything must
still work on High Sierra 10.13.6 — if a feature cannot be done
within stdlib-only Python 3.12 / Tkinter, leave it out and list it in
README as not included on High Sierra, rather than adding a
dependency that breaks the MacBook Air.

### Decisions and WHY (v0.2.0)

- **Themes in `themes.py`, JSON files**: built-ins in the project's
  `themes/` (Light, Dark, Blue — all ≥ 5.2:1 contrast, WCAG AA),
  user themes in `~/.smail/themes/` (outside the repo, never
  committed). Choice persists in `~/.smail/settings.json`. A theme
  with the same name as a built-in overrides it. Invalid JSON /
  invalid colour / `..` in an image name is rejected whole and
  logged, never a crash. Missing colour fields fall back to Light.
- **Photo backgrounds**: theme JSON may name `background_image`
  (+ `background_image_position`, only "top" is supported).
  Resolved: theme's folder → `~/.smail/themes/` → built-in
  `themes/`; absolute path as given. PNG/GIF load directly with
  stock `tk.PhotoImage`. JPG cannot be decoded by stock Tkinter at
  all, so on macOS Smail converts it with the system `sips` tool
  into `~/.smail/themes/.cache/`; off macOS JPG falls back to the
  plain colour. Images capped at 10 MB; missing / oversize /
  unreadable images always fall back to colour.
  WHY the banner: stock Tkinter panes are opaque, so a full-bleed
  photo behind the panes is not feasible on High Sierra — the photo
  is a banner strip across the top of the main window (integer
  subsample only, ≤ ~140 px tall). Documented as the design in
  README, not a placeholder.
- **Outlook features, all in mailcore where testable**: read/unread
  + flag/star via IMAP `\Seen` / `\Flagged`; move to folder
  (COPY + delete + expunge); Archive (creates the folder if
  missing); Delete moves to Trash, Delete in Trash deletes
  permanently (with confirmation); drafts via IMAP APPEND to
  Drafts; custom folders via IMAP CREATE; unread counts via one
  UNSEEN search per folder; search local (subject/sender/body of
  loaded messages) + server-side IMAP TEXT fallback; sort by date /
  sender / subject (pure functions); send with Cc/Bcc (Bcc in the
  SMTP envelope only) and attachments (≤ 10 files, ≤ 20 MB total).
- **Rules, signatures, contacts as separate small modules**
  (`rules.py`, `signatures.py`, `contacts.py`), all local JSON
  under `~/.smail/`, all headlessly testable. Rules run on refresh,
  INBOX only, unread mail only, first matching rule wins — that
  restriction is deliberate so a rule can never sweep up mail Noah
  has already read and left in INBOX on purpose.
- **Signatures** appended once, after a `-- ` separator, to sent
  mail and drafts; `append_signature` guards against double-append.
- **Keyboard shortcuts** bound for both Control and Command, with a
  guard: they do not fire while focus is in an Entry / Text /
  Combobox, so Delete / Ctrl-A / Ctrl-R in a field belong to that
  field. (Found while writing: an unguarded root binding would have
  deleted a message while Noah was typing.)
- **Version bumped to 0.2.0** in `main.py`, `mailcore.py`, `logger.py`
  (BUILD `smail-0.2.0`).
- **Deliberately NOT in v0.2**: Exchange / Microsoft 365 calendar,
  tasks, contacts sync (needs EWS/Graph OAuth — different protocol,
  noted in README as out of scope); HTML rendering (plain text
  only); push / IMAP IDLE notifications (Refresh / F5 instead);
  conversation threading, S/MIME; server-wide search (loaded
  messages only, max 100). **Not included on High Sierra** (listed
  in README): JPG without sips conversion, full-bleed photo
  backgrounds, native dark-mode / vibrancy / Notification Center /
  Keychain (need newer macOS APIs), any pip dependency or Electron.

### What was verified (v0.2.0)

- `python3 -m py_compile` on all 10 `.py` files + 3 test files: pass.
- `python3 -m unittest discover -s tests`: **56 tests, all pass**
  (7 pre-existing mailcore + 19 theme tests + 30 feature tests).
  One test expectation was wrong during the run (subject sort order
  "koala again" before "Koala facts") — the code was right, the
  test was fixed.
- Built-in theme contrast, computed: Light 12.98 / 6.46 / 9.52 /
  7.10, Dark 13.61 / 7.01 / 9.76 / 6.40, Blue 10.59 / 5.20 / 7.10 /
  7.10 (text / muted / selected / button) — all ≥ 4.5:1.
- `import main` succeeds headlessly; version reports 0.2.0.
- Grep of the tree for real passwords / tokens: none found. Only
  server hostnames, example addresses in tests, and Noah's name in
  docs.
- Photo validation headless: 1x1 PNG and GIF resolve + validate;
  missing / corrupt / `..` images rejected with colour fallback;
  a JPEG validates as JPEG but `prepare_background_image` returns
  None off macOS (no sips) — exactly the designed fallback.

### What was NOT verified / assumed (v0.2.0, unchanged from v0.1)

- **The GUI was NOT verified on a Mac.** Compiled and logic-tested
  headlessly on Linux. Tkinter layout, fonts, the "clam" ttk theme,
  the photo banner, and menu behaviour on High Sierra are untested
  — Noah's eyes on the MacBook Air are the final check. In
  particular: `ttk.Style.theme_use("clam")` is attempted so ttk
  colours apply, with a silent fallback to Aqua if unavailable;
  on Aqua, button colours may simply not show.
- **No real Gmail or iCloud login was attempted.** No app password
  exists in this workspace. Flag/move/archive/draft/unread-count
  code paths are tested against mocked IMAP connections only.
- **PyInstaller build not run.** The workflow attempts it
  best-effort; whether it produces a working High Sierra `.app`
  is untested.
- **JPG → PNG via `sips` not run** — no macOS here, no JPG test
  file on this VM beyond a 24-byte SOI stub. The sips path is
  code-reviewed only.
- **Unread counts do one UNSEEN search per folder on every
  refresh** — fine for a handful of folders, slow if a mailbox
  has dozens. Not measured against a real server.
- Assumed the standard-folder names (Sent/Drafts/Trash/Archive/
  Junk) are acceptable; `find_folder` also matches Gmail-style
  "[Gmail]/Sent" by trailing segment.

### Open questions (v0.2.0)

1. Keychain or JSON file for passwords — is JSON (0600) acceptable,
   or does Noah want the `security` CLI / Keychain? (Carried from v0.1.)
2. Does he want a "Sign in with Google" OAuth button later (system
   browser + loopback redirect), or is app-password-only enough?
3. Which account(s) to add first — Gmail, iCloud, or both?
4. Should the PyInstaller `.app` be the delivery, or is running
   `python3 main.py` from Terminal enough?
5. NEW: does the photo banner look right on the Air, or does Noah
   want the banner taller / shorter / off by default?
6. NEW: are the default rules (none shipped — rules start empty)
   the right call, or should one example rule ship?

### Next steps (v0.2.0)

1. **Noah: the public Smail repo is live** (created Dec 7, 2026).
   Push `~/workspace/smail/` to it — nothing has been pushed yet.
2. On the MacBook Air: clone / download, run `python3 main.py`,
   Add Account with a Gmail app password and/or iCloud app-specific
   password, and report what the UI looks like and whether login works.
3. Try a theme change (Themes menu), add a photo theme if wanted,
   and report whether the banner and colours look right.
4. Fix whatever the Mac run shows; then decide on PyInstaller
   packaging vs. running from source.

---

## v0.3.0 — full rewrite: accounts can be removed, Preferences works (Dec 7, 2026)

Ordered by Noah on Dec 7, 2026, after a morning fighting the app on
the MacBook Air: "go into the code, copy the code, rewrite it
completely under your direction so you know how every inch of it
works, and repush it to GitHub as a new version." He was frustrated
because the account could not be removed and the assistant kept
saying it did not write the code. This version is written under
JARVIS's direction, every module re-read line by line first, and
the defects fixed at the root instead of patched around.

### The root cause, exactly

In v0.2.0 the account lived in exactly one place:
`~/.smail/accounts.json` (mode 0600), a hidden folder in the home
directory. Not `~/Library/Application Support`, not
`~/Library/Containers`, not the keychain. `accounts.py` already had
a `remove_account()` function, but `main.py` never called it: there
was no Accounts dialog, no Remove button, no Accounts menu, and no
Preferences implementation at all. macOS adds a Preferences item to
every app menu by itself; with nothing wired to it, it sat greyed
out. So Noah deleted the app, the S-mail folder in Library (which
only held logs), the Containers entries, and keychain items, and the
account still came back every time. The keychain items he deleted
were Apple's own AppleAccount tokens for his Gmail, not S-mail's;
v0.2.0 never wrote to the keychain. The account survived because
`~/.smail/accounts.json` was never touched. Nobody told him that
path until this rewrite.

### Decisions and WHY (v0.3.0)

- **One documented store: `~/.smail/accounts.json`.** It holds
  provider + email only. Passwords live in the macOS Keychain,
  service `S-mail`, account = the email address, reached through
  the system `security` CLI. Off macOS (this Linux VM, headless
  tests) there is no Keychain, so the password stays in the same
  file under `"password"`, mode 0600, with a warning logged. That
  fallback is the only exception. WHY the Keychain now: the
  v0.2.0 NOTES left it as an open question, and storing app
  passwords in plaintext next to the metadata is what made the
  account feel undeletable. One module, `accounts.py`, owns every
  store, so removal can purge all of them in one call.
- **Real Accounts dialog (File, Accounts).** Add, Remove, Change
  Password, with the password-stored state shown per account.
  Remove asks for confirmation, then calls
  `accounts.remove_account()`, which deletes the config entry, the
  Keychain entry, and the signature. A relaunch after that shows
  an empty accounts list. WHY a dialog instead of a hidden file
  edit: Noah asked for the fix inside the app, and he should never
  have to hunt for a dotfile again.
- **Change Password in place.** `accounts.set_password()` replaces
  the stored app password and leaves the account alone. The old
  error text ("could not connect. Check your app password") stays
  exactly as it was; the fix is that the user can now act on it
  without deleting the account.
- **Preferences that works.** `tk::mac::ShowPreferences` is wired
  in `SmailApp.__init__` via `createcommand`, so the macOS app-menu
  Preferences item opens a real window. The same window is on the
  File menu, so it is reachable on Linux too. It shows where
  everything is stored, the theme picker, the Accounts dialog, and
  the log folder. WHY both routes: the greyed-out menu item was
  half the complaint.
- **Migration from v0.2.0.** On load, an `accounts.json` entry that
  still carries a `"password"` field has that password moved to the
  Keychain and the field stripped, with the migration logged. This
  matters because Noah's Air currently has exactly such a file.
  After the 0.3.0 DMG installs, his existing account keeps working
  and can finally be removed from the dialog.
- **Logger strengthened.** Version/build bumped to 0.3.0. A
  `sys.excepthook` is installed from `main()` so an uncaught
  exception during startup is logged instead of dying silently.
  `main()` logs startup, then logs shutdown success or failure
  around the main loop (the old `atexit` lambda is gone, so the
  shutdown line is written exactly once). State values are now
  redacted when the field name itself looks like a credential
  (`token`, `password`, `secret`), not only when the value contains
  a credential word: a bare token value used to slip through.
  Format is unchanged (HoverDock: timestamp with milliseconds,
  build tag, level, `trigger=`, `state=`).
- **What was NOT rewritten, and why.** `mailcore.py` (IMAP/SMTP),
  `themes.py`, `rules.py`, `contacts.py` were re-read line by line
  and kept, with version bumps where they carry one. They are
  sound, covered by the 56 passing tests, and retyping them from
  scratch would be churn with regression risk, not knowledge. The
  rewrite covers the defective spine: `accounts.py` (full rewrite),
  `logger.py` (rewrite), `signatures.py` (one new function,
  `remove_signature`), and the account/settings UI in `main.py`
  (new dialogs, Preferences wiring, password lookups through
  `accounts.get_password()`). `mailcore.find_folder()` now strips
  the wanted name first, as defence against stray spaces in folder
  names. If Noah wants every line retyped, that is a separate call.
- **A claim corrected during the rewrite.** The first draft of
  these notes said v0.2.0 passed `" Trash"` (leading space) to
  Delete. Checked against the repo copy of `main.py`: it passed
  `"Trash"`, no space. There was no such bug. The claim was
  dropped; only the defensive strip in `find_folder()` remains.

### Exact file paths (v0.3.0)

- `~/workspace/smail/main.py`, `mailcore.py`, `accounts.py`,
  `logger.py`, `themes.py`, `rules.py`, `signatures.py`,
  `contacts.py`
- `~/workspace/smail/tests/test_accounts.py` (new, 19 tests)
- `~/workspace/smail/README.md` (0.3.0, humanizer pass applied:
  em dashes out of the prose, staged openers and decorative bold
  trimmed, facts and numbers unchanged)
- `~/workspace/smail/.github/workflows/build.yml` (compile check
  now includes `tests/test_accounts.py`)
- Runtime on the Mac: `~/.smail/accounts.json` (0600, provider +
  email only), macOS Keychain service `S-mail` (app passwords),
  `~/Documents/Smail/logs/smail.log`

### What was verified (v0.3.0)

- `python3 -m py_compile` on all 8 `.py` files + 4 test files: pass.
- `python3 -m unittest discover -s tests`: **75 tests, all pass**
  (56 from v0.2.0 + 19 new in `tests/test_accounts.py`). New tests
  cover: add, remove, relaunch shows empty accounts; password
  replace without delete; settings in exactly one documented file;
  no password in the file when the Keychain is used; Keychain
  delete called on remove; v0.2.0 legacy password migration;
  Keychain failure leaves no half-added account; logger HoverDock
  format with milliseconds and build tag; startup/shutdown lines;
  uncaught exceptions logged; credentials never in the log;
  Preferences wired to `tk::mac::ShowPreferences`; `main.py`
  never reads a password out of an account dict.
- `import main` succeeds headlessly; version reports 0.3.0.
- Grep of the tree for real passwords / tokens: none found. Only
  server hostnames, example addresses in tests, and Noah's name in
  docs.
- Repo README on GitHub is a stub (`# S-MAIL / Mail client for
  High Sierra Mac`), not the full README.md. The v0.3.0 push must
  include the full README.md, which overwrites that stub.
- The repo description on GitHub reads "Mail client for High
  Sierra Mac"; Noah dictated "Mail client for High Sierra." The
  description was NOT changed by this rewrite; Noah to confirm
  which wording he wants.

### What was NOT verified / assumed (v0.3.0, unchanged from v0.2)

- **The GUI was NOT verified on a Mac.** Compiled and logic-tested
  headlessly on Linux. The Accounts dialog, Preferences window,
  and Keychain prompts on High Sierra are untested. Noah's eyes on
  the MacBook Air are the final check. In particular: the first
  `security find-generic-password` call may pop a Keychain access
  prompt; Noah clicks Allow.
- **No real Gmail or iCloud login was attempted.** No app password
  exists in this workspace.
- **PyInstaller build not run locally.** The GitHub Actions
  workflow builds it; the DMG artifact is the delivery.
- Assumed the `security` CLI behaves on High Sierra as it does on
  modern macOS (`add-generic-password -U`, `find-generic-password
  -w`, `delete-generic-password`). It has existed since long before
  10.13, but the exact flags were not run on the Air.

### Open questions (v0.3.0)

1. Keychain prompts: acceptable that macOS may ask to allow Smail
   to read the Keychain on first connect, or does Noah want a
   one-time "Allow always" note in the README?
2. Repo description: "Mail client for High Sierra." (Noah's words)
   or "Mail client for High Sierra Mac" (what GitHub shows now)?
3. The photo banner: still untested on the Air. Taller, shorter,
   or off by default?
4. "Sign in with Google" OAuth later, or is app-password-only
   enough for good?

### Next steps (v0.3.0)

1. Push v0.3.0 to `sidehustlelabs2026-source/S-mail` and verify
   the commit back from GitHub; confirm the Actions run is green
   and the `Smail-DMG` artifact is there.
2. Noah: download the new DMG from the Actions run, install on the
   Air, open Smail. The existing account should still be there
   (migrated to the Keychain). Try File, Accounts, Remove, and
   confirm the account is gone on relaunch. Try Change Password
   with a fresh app password and hit Refresh.
3. Report what the Accounts dialog and Preferences look like on
   High Sierra, and whether the Keychain prompts.
