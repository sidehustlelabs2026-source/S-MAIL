# Smail

> Mail client for High Sierra.

Smail is an Outlook-style mail client for Noah's 2011 MacBook Air on
macOS High Sierra 10.13.6. Python 3.12, standard library only, no pip
dependencies, so it runs with the Python 3.12.1 already installed on
that Mac.

## What's new in 0.3.0

- **Accounts can be removed.** File, Accounts, shows every account
  with Add, Remove, and Change Password. Removing an account
  deletes it from the config file, from the Keychain, and deletes
  its signature too, so a relaunch shows an empty accounts list.
  That was the bug that forced this rewrite: in 0.2.0 there was no
  way to remove an account from inside the app at all.
- **Preferences works.** The S-mail menu Preferences item on macOS
  used to sit greyed out. It now opens a real Preferences window
  (also File, Preferences), with the theme picker, the accounts
  dialog, and where everything is stored.
- **Passwords live in the macOS Keychain** (service "S-mail"), not
  in a file. A 0.2.0 install that still has a password in
  `accounts.json` moves it to the Keychain on first run and strips
  it from the file.
- **Change Password without deleting the account.** File, Accounts,
  Change Password replaces the stored app password in place.
- **The logger catches uncaught exceptions** and logs shutdown
  success or failure, so a crash during startup leaves a line in
  the log instead of silence.

## Features (v0.3.0)

- **Multiple accounts**, Gmail and iCloud, in one window. Add one
  from the toolbar or File, Add Account. Remove one or change its
  app password from File, Accounts.
- **Folders**, Inbox, Sent, Drafts, Trash, Archive, Junk (standard
  folders first), plus custom folders you create (Folders, New
  Folder).
- **Three panes, like Outlook**, accounts/folders left, message list
  middle, reading pane right.
- **Read / unread, flag / star**. Unread messages show a dot,
  flagged messages show a star. Mark Read, Mark Unread, Flag/Unflag
  from the toolbar, the Message menu, or keyboard shortcuts.
- **Unread counts**. Each folder shows its unread count, e.g.
  `INBOX (3)`.
- **Search**. Type to filter by subject/sender; press Enter for a
  full search across subject, sender, and body (bodies are fetched
  for the loaded messages; a server-side TEXT search is used as a
  fallback). Search covers the loaded messages in the current folder
  (at most 100), not your whole mailbox.
- **Sort**. Date (newest / oldest), Sender A-Z, Subject A-Z, from
  the toolbar or the Sort menu.
- **Compose**. To / Cc / Bcc, attachments (at most 10 files, 20 MB
  total per message), Reply, Reply All, Forward. Ctrl+Enter
  (Cmd+Enter on macOS) sends.
- **Move to folder, Archive, Delete**. Delete moves a message to
  Trash (Outlook behaviour); Delete in Trash deletes permanently,
  with a confirmation.
- **Drafts**. Save Draft in the compose window, or you are asked
  when discarding a message with text in it. Drafts are stored on
  the server, in the Drafts folder.
- **Signatures**. One signature per account (Contacts, Signatures,
  or set it when adding the account). It is appended to sent mail
  and drafts, once, after a `-- ` separator.
- **Rules / filters**. Contacts, Rules / Filters. A rule moves
  mail matching a sender and/or subject to a folder. Rules run on
  refresh, in INBOX only, on unread mail only, first matching rule
  wins. Rules are local (`~/.smail/rules.json`).
- **Local contacts**. Contacts in the Contacts menu; add a sender
  from a message (Message, Add Sender to Contacts), or pick a
  contact into the To field from the compose window (Contacts).
- **Themes**. Colour themes plus optional photo backgrounds (see
  below). Themes menu, pick, Reload Themes, Open Themes Folder.
- **Keyboard shortcuts**. Ctrl/Cmd+N new mail, Ctrl/Cmd+R reply,
  Ctrl/Cmd+Shift+R reply all, Ctrl/Cmd+F forward, Delete delete,
  F5 refresh, Ctrl/Cmd+M mark read, Ctrl/Cmd+Shift+M mark unread,
  Ctrl/Cmd+K flag, Ctrl/Cmd+A archive. Shortcuts do not fire while
  you are typing in a field.

## Run

```
python3 main.py
```

No install step. On High Sierra, use the Python 3.12 already installed
(`python3 --version` should say 3.12.x).

## Accounts, app passwords only

Smail connects to Gmail and iCloud with **app-specific / app passwords
only. Never enter your main Google or Apple password**, it will not
work, and Smail will not accept it as a substitute.

### Gmail

1. Turn on 2-Step Verification for your Google account.
2. Go to `myaccount.google.com/apppasswords` and create a 16-character
   app password (name it e.g. "Smail").
3. In Smail, Add Account, Gmail, enter your Gmail address and paste
   that 16-character app password.

### iCloud Mail

1. Turn on two-factor authentication for your Apple Account.
2. Go to `account.apple.com`, Sign-In and Security, App-Specific
   Passwords, Generate an app-specific password.
3. In Smail, Add Account, iCloud Mail, enter your iCloud address and
   paste that app-specific password.

### Removing an account, or changing its password

File, Accounts. Select the account, then Remove or Change Password.
Remove deletes the account from `~/.smail/accounts.json`, deletes
its password from the macOS Keychain, and deletes its signature.
Your mail stays on the server. Change Password replaces the stored
app password and leaves the account alone. After changing a
password, hit Refresh to check the new one connects.

## Server settings

| Provider | Incoming (IMAP) | Outgoing (SMTP) | Auth |
| --- | --- | --- | --- |
| Gmail | `imap.gmail.com`, port 993, SSL | `smtp.gmail.com`, port 587, STARTTLS (or 465, SSL) | Gmail app password |
| iCloud Mail | `imap.mail.me.com`, port 993, SSL | `smtp.mail.me.com`, port 587, STARTTLS | iCloud app-specific password |

## Where local data lives

Account settings live in exactly one place, `~/.smail/`:

| File | What it holds |
| --- | --- |
| `accounts.json` (mode 0600) | Accounts: provider and email only. No password on macOS |
| macOS Keychain (service `S-mail`) | App passwords, one entry per email address |
| `settings.json` (mode 0600) | Chosen theme name (and sort choice) |
| `rules.json` | Rules / filters |
| `signatures.json` | One signature per account |
| `contacts.json` | Local contacts |
| `themes/` | Your own theme files (JSON + images) |
| `themes/.cache/` | JPGs converted to PNG by `sips` (macOS only) |

Off macOS (the Linux VM and the headless tests) there is no
Keychain, so the password is kept in `accounts.json` under
`"password"` instead. That is the only exception, the file stays
mode 0600, and a warning is logged when it happens. On the Mac the
password never sits in the file.

`.gitignore` covers `accounts.json`, logs, `__pycache__`, and
`.DS_Store`; the `~/.smail/` folder itself is outside the repo, so
nothing in it can ever be committed.

## Themes

### Built-in themes

- **Light** (default, Outlook-like), **Dark**, **Blue**. All three
  pass WCAG AA contrast (at least 4.5:1) for text, muted text,
  selected text, and button text, checked by `tests/test_themes.py`.

Pick one from the **Themes** menu; it applies immediately to all
panes and the choice is saved in `~/.smail/settings.json`.

### Adding your own theme

1. Themes menu, **Open Themes Folder** (opens `~/.smail/themes/`
   in Finder on macOS).
2. Copy one of the built-in files from the project's `themes/`
   folder into it, give it a new `"name"`, and edit the colours.
3. Themes menu, **Reload Themes**. The new theme appears without
   restarting. A theme with the same name as a built-in one
   overrides that built-in theme.

### Theme JSON fields

```json
{
  "name": "My Theme",
  "background": "#ffffff",
  "panel": "#f3f2f1",
  "list_background": "#ffffff",
  "reading_background": "#ffffff",
  "text": "#323130",
  "muted_text": "#605e5c",
  "accent": "#0078d4",
  "selected_background": "#c7e0f4",
  "selected_text": "#323130",
  "border": "#edebe9",
  "button_background": "#005a9e",
  "button_text": "#ffffff",
  "background_image": "my-photo.png",
  "background_image_position": "top"
}
```

All colours are `#RRGGBB`. A missing colour falls back to the Light
default (and a warning is logged). A file with malformed JSON, a
non-object top level, an invalid colour, or a `background_image`
containing `..` is rejected whole and logged, it never crashes the
app. **Themes are colours and an optional image file name only,
they never contain credentials.**

### Photo backgrounds

- `"background_image"` is a file name, resolved in this order: the
  folder the theme file came from, then `~/.smail/themes/`, then the
  built-in `themes/` folder. An absolute path is used as given.
- **PNG and GIF** load directly with stock Tkinter.
- **JPG / JPEG** cannot be decoded by stock Tkinter at all. On macOS,
  Smail converts the JPG to a PNG with the system `sips` tool
  (present on High Sierra) into `~/.smail/themes/.cache/`; off
  macOS a JPG falls back to the plain colour background.
- Images must be at most 10 MB. A missing, oversize, or unreadable
  image always falls back to the plain colour background.
- The photo is shown as a **banner strip across the top of the main
  window** (scaled down to fit, at most ~140 px tall). A full-bleed
  photo behind the panes is not possible in stock Tkinter on High
  Sierra, the panes are opaque, so the banner is the design, not
  a placeholder for one.

## Logs

Errors are logged in HoverDock format (timestamp with milliseconds,
version/build tag, level, `trigger=`, `state=` fields) to:

```
~/Documents/Smail/logs/smail.log
```

All errors are logged, including startup and shutdown. An uncaught
exception is logged before the app dies. Passwords,
tokens, and message bodies are never written to the log.

## Out of scope (deliberately not in)

- **Exchange / Microsoft 365 calendar, tasks, and contacts sync.**
  That needs Exchange Web Services / Microsoft Graph OAuth, not
  IMAP, a different protocol and a different app. Smail's focus is
  **mail + local contacts / signatures**. Local contacts are stored
  in `~/.smail/contacts.json` and are not synced anywhere.
- **HTML mail rendering.** The reading pane is plain text only;
  Smail reads the `text/plain` part of a message. HTML mail shows
  as plain text.
- **Push / new-mail notifications.** There is no IMAP IDLE
  background connection; use Refresh (F5).
- **Conversation threading, S/MIME, and encryption.** Not in v0.3.
- **Server-side search of your whole mailbox.** Search covers the
  loaded messages in the current folder (at most 100).

## Not included on High Sierra (limits of the platform)

These were considered and left out rather than adding a dependency
that would break the MacBook Air:

- **JPG photo backgrounds without conversion**. Stock Tkinter on
  High Sierra cannot decode JPEG. Smail converts JPGs with macOS
  `sips` instead; off macOS they fall back to colour.
- **Full-bleed photo backgrounds behind the panes**. Stock Tkinter
  widgets are opaque. The theme photo is a banner strip.
- **Native macOS dark-mode / vibrancy and Notification Center
  alerts**. These need newer macOS APIs or frameworks outside
  stdlib Python/Tkinter on 10.13.
- **Any pip dependency, Electron, or a newer runtime**. Smail is
  stdlib-only Python 3.12 + Tkinter so it runs on High Sierra.

## High Sierra notes

- Target is Intel x86_64, macOS 10.13. The old Apple Mail sign-in flow
  is what Google blocks on High Sierra ("Access blocked: macOS request
  is invalid"); Smail avoids it entirely by using IMAP/SMTP with an
  app password, and by doing any Google sign-in in a modern browser
  (Firefox 115 ESR) when creating the app password, never inside the
  app.
- No embedded web view, no OAuth inside the app. If a "Sign in with
  Google" button is added later, it must open the system browser with
  a loopback redirect (`http://127.0.0.1:<port>`), never an in-app view.
- The GUI has **not** been verified on a Mac yet, it was compiled and
  its mail logic was tested headlessly on Linux. See NOTES.md.

## GitHub Actions

`.github/workflows/build.yml` runs on macOS, sets
`MACOSX_DEPLOYMENT_TARGET=10.13`, runs `python -m py_compile` on
every `.py` file, then the headless test suite
(`python3 -m unittest discover -s tests`). It then builds a
universal2 app with PyInstaller, packs it into `Smail.dmg` with
`hdiutil`, and uploads the DMG as the `Smail-DMG` artifact on every
run, so Noah can download it from the Actions tab without a release.

## Project layout

- `main.py`, Tkinter three-pane UI, compose / reply / forward /
  delete, themes menu, shortcuts, contacts / signatures / rules /
  accounts dialogs, Preferences
- `mailcore.py`, stdlib IMAP / SMTP, no GUI imports, headlessly testable
- `accounts.py`, account storage: `~/.smail/accounts.json` (0600)
  plus the macOS Keychain (service `S-mail`) for app passwords
- `themes.py`, theme loader (JSON, colours + photo backgrounds),
  settings persistence
- `rules.py`, rules / filters (local, `~/.smail/rules.json`)
- `signatures.py`, per-account signatures
- `contacts.py`, local contacts (`~/.smail/contacts.json`)
- `logger.py`, HoverDock-format error logger, startup/shutdown and
  uncaught-exception logging
- `themes/`, built-in themes: Light, Dark, Blue
- `tests/test_mailcore.py`, headless tests with mocked IMAP/SMTP
- `tests/test_themes.py`, theme loading, contrast, photo backgrounds
- `tests/test_features.py`, search / sort / flags / move / rules /
  signatures / contacts, mocked where network is involved
- `tests/test_accounts.py`, account add/remove/relaunch, password
  replace, single storage location, Keychain mock, logger format
- `NOTES.md`, Wonder-emulation notes: decisions, what was verified,
  what was not, open questions, next steps
