# CLAUDE.md — relance-desk

A Glance at my Desk (Desk, for short) is the panel on the desk of Relance, a project about visual management: to see at a glance what is moving, what is stuck and who has it, without having to ask. The other two pieces, A Glance at Earth and A Glance from Orbit, are in [relance](https://github.com/Lamimwork/relance); what each piece is for is in its README, under "One project, three pieces", and nowhere else.

- **Names that stay**: the piece used to be called Desk Companion. The folder `%LOCALAPPDATA%\DeskCompanion`, the startup shortcut `Desk Companion.lnk` and the `X-Companion` header keep that name, because an installed copy looks for them. Do not rename them without a migration.

- **Language**: texts, comments, docs and commit messages are in English. Names in the code are in Portuguese and stay that way; do not rename them. Reply to the maintainer in Brazilian Portuguese.
- **Two languages, one code**: the texts are written in English. `lang.py` holds the Portuguese of the server's texts, and the `PT` table in `web/index.html` holds the page's. New text gets its Portuguese entry in the same change.
- **Nothing personal here**: no real name of a person or an organization, no path from the maintainer's computer, no calendar address and no key. All of that lives in `%LOCALAPPDATA%\DeskCompanion\config.json`, outside the repository, and so do the maintainer's own scripts for `news` and `screensaver`. The image in the README uses made-up data. Search the change for them before pushing.
- **It only shows and opens**: the panel never approves a command and never sends a message to Claude. Do not add anything a stray tap could authorize.
- **What a change needs**: a change in `web/index.html` reaches the phone by itself, because the open panel reloads when the file changes. A change in a `.py` file needs the server restarted.
- **Before pushing**: run `.venv\Scripts\python tests.py` and open the panel to see the change working, with no error in the console.
- **What may break**: the README lists the parts that lean on things nobody promised to keep. A new one goes on that list.
