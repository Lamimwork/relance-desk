# A Glance at my Desk

Your phone, on a stand next to the computer, as a small touch screen for Claude Code: what each conversation is doing, where to go next, the music that is playing and, when nobody touches it, a screensaver.

![The panel, with example data](docs/panel.png)

A personal project, made for one desk (Windows, VS Code and an Android phone). It has no cloud and no account: a small Python server on the computer and one HTML page on the phone.

It is one piece of [Relance](https://github.com/Lamimwork/relance), a project about visual management: to see at a glance what is moving, what is stuck and who has it, without having to ask. This piece is the panel on the desk, with what needs you right now. The other two, A Glance at Earth and A Glance from Orbit, are in [that repository](https://github.com/Lamimwork/relance#one-project-three-pieces), which also says how the three fit together.

## What it does

- **Conversations.** Lists the open Claude Code conversations by title: working, finished, needs you, stopped with an error. Tap one and it opens in VS Code.
- **Tells you when to look.** Ten seconds after a conversation finishes or needs you, the panel leaves the screensaver and says which one. If that conversation is already in front of you on the computer, it stays quiet.
- **News.** Headlines from the feeds you choose, or from any script of yours. The card takes turns between the sources and your day. Tap a headline to open it on the computer, or the card's title to go to the next page.
- **Your day.** The open items of one section of a Markdown to-do file, and the next events of your calendars. Tap an item to open the file on its line.
- **Music and video.** Controls whatever is playing on Windows (Spotify, YouTube, a player). Tap the cover of a YouTube video to watch it on the phone, muted and in step with the computer.
- **Alerts.** A program of yours can put a message over the whole screen, with no sound, until you tap it.
- **Screensaver.** A clock with one orbit per conversation, or any HTML page of yours. While Claude is working, a small notice stays in the top corner.

It only shows and opens. It does not approve commands or send messages to Claude: a stray tap should not be able to authorize anything.

## Install

You need Windows 10 or 11, Python 3.12 or later, Git for Windows (it runs the hooks) and Claude Code. In PowerShell, in this folder:

```
powershell -ExecutionPolicy Bypass -File install.ps1
```

It creates the Python environment, adds hooks to your global Claude Code `settings.json` (keeping a copy as `settings.json.before-companion`), makes the server start with Windows and opens a page with a QR code. Scan it with the phone, on the same Wi-Fi.

If the phone cannot open the page, Windows Firewall is probably blocking Python on that network. Some office and guest networks also keep devices from seeing each other.

To remove it, run the same command with `-Uninstall`.

**On the phone:** a browser lets the screen turn off. To keep it on, open the address in a kiosk browser, such as Fully Kiosk Browser with *Keep Screen On*.

**Battery:** a browser only tells a page the battery level over HTTPS, and the panel uses plain HTTP. In Fully Kiosk it appears in the top line once you turn on *Advanced Web Settings → Enable JavaScript Interface*, which Fully lists as a PLUS (paid) feature. That interface is open to everything the page loads, the YouTube player included. Without it, the battery just does not show.

## Settings

They live in `%LOCALAPPDATA%\DeskCompanion\config.json`, outside this folder. Restart the server after changing them.

```json
{
  "key": "created on the first run",
  "port": 8787,
  "lang": "en",
  "todo": { "file": "C:/Users/you/notes/todo.md", "section": "Today" },
  "calendars": [
    { "name": "Personal", "env": "MY_CALENDAR_ICS_URL" },
    { "name": "Work", "env": "WORK_CALENDAR_ICS_URL", "open_links": "https://calendar.example.org/", "quiet": ["Holidays"] }
  ],
  "news": [
    { "name": "Science", "feeds": ["https://example.org/rss", "https://example.com/atom.xml"] },
    { "name": "My picks", "command": ["C:/Python312/python.exe", "C:/Users/you/picks.py"], "every": 60 }
  ],
  "side": { "show": ["news", "day"], "rotate": 20 },
  "alerts": "C:/Users/you/alerts.json",
  "screensaver": { "page": "C:/Users/you/panorama/index.html", "name": "3D panorama" }
}
```

- **`lang`**: `en` or `pt` (Portuguese).
- **`todo`**: reads the lines `- [ ]` under `## Today`. The project and the date are optional: `- [ ] **2026-01-19 · Newsletter · choose the cover**: details`. The date can also be `19/01` (day/month), and `by 2026-01-19` marks a deadline.
- **`calendars`**: an iCal address. It is usually secret, so it goes in an environment variable and `env` holds only the variable's name. Events whose links start with `open_links` open on tap; the categories in `quiet` show in gray.
- **`news`**: each source is a list of RSS or Atom `feeds`, a `command`, or both, read again `every` so many minutes (30 if you leave it out). This is the part to make your own: the command can be anything that prints a JSON list such as `[{"title": "…", "url": "https://…", "source": "…", "time": "2026-01-19T10:00:00Z"}]`. Only `title` is required, so it works just as well for deploys, tickets or the weather.
- **`side`**: what the card on the right shows, in order, and how many seconds each page stays. Leave `day` or `news` out of `show` to hide it. While there is news, an empty day is skipped.
- **`alerts`**: the path of a JSON file that another program of yours keeps, such as `[{"id": "42", "source": "…", "title": "…", "text": "…"}]`. While there is an item in it, the panel shows it over everything, screensaver and video included, with no sound, until you tap **Got it**. Only `title` is required; a new alert needs a new `id`, or the phone takes it for one you have already seen.
- **`screensaver`**: any HTML file that works on its own. A Glance from Orbit, the panorama of [relance](https://github.com/Lamimwork/relance), gets small adjustments for a phone screen. To show data that changes, add a `command` that prints the page and, in `watch`, the files it depends on: `"command": ["C:/Python312/python.exe", "C:/Users/you/map.py"], "watch": ["C:/Users/you/notes/todo.md"]`. It runs again when one of them changes or the day turns, and a screensaver already open swaps by itself. If the command fails, the file in `page` shows.
- **`port`**: if you change it, change it in `hook.sh` and `install.ps1` too.

## Privacy and security

- The page and its data travel over plain HTTP on your local network. Use it only on a Wi-Fi you trust.
- Access needs the key, which is part of the address in the QR code. Whoever has the address can see the panel, control the media and open the listed items. To change it, delete `key` from the settings and restart.
- The hooks send events to the server on the same computer. It uses the title, folder, state and tool name, and does not keep what was said.
- The computer fetches the feeds and runs the commands in `news` and `screensaver`. A command runs with your user, so only put there what you trust.
- When you tap a video, its title and channel are searched on YouTube, and the player is YouTube's own.

## What may break

Some parts lean on things nobody promised to keep: the list of open conversations comes from files Claude Code keeps for itself in `~/.claude/sessions`, the "is it in front of you" check reads the VS Code window title, and the video is found by reading YouTube's search page. If the first one changes, the panel falls back to the conversations that sent events through the hooks.

Many official music videos do not play outside YouTube. For those, a second tap continues in the YouTube app and pauses the computer.

## Files

| File | What it is |
| --- | --- |
| `server.py` | The server: conversations, media, opening things in VS Code. |
| `day.py` | The to-do file and the calendars. |
| `news.py` | The feeds and your own news commands. |
| `youtube.py` | Finds which video is playing. |
| `lang.py` | The server's texts in Portuguese. The page has its own table. |
| `web/index.html` | The whole panel, screensaver included. |
| `hook.sh`, `hooks.py` | The link with Claude Code. |
| `tests.py` | `.venv\Scripts\python tests.py` |

Texts and comments are in English; names in the code are in Portuguese.

## License

[MIT](LICENSE)
