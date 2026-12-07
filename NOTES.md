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
