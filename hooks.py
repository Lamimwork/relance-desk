"""Turns the Desk Companion hooks on or off in the global Claude Code settings.json.
Usage: hooks.py on | off | show"""
import json
import shutil
import sys
from pathlib import Path

ARQ = Path.home() / ".claude/settings.json"
SCRIPT = (Path(__file__).resolve().parent / "hook.sh").as_posix()
EVENTOS = {"UserPromptSubmit": None, "PermissionRequest": None, "Notification": None, "Stop": None,
           "StopFailure": None, "Interrupt": None, "SessionEnd": None,
           "PreToolUse": "AskUserQuestion|ExitPlanMode"}


def tira(cfg):
    hooks = cfg.get("hooks", {})
    for ev in list(hooks):
        for grupo in hooks[ev]:
            grupo["hooks"] = [h for h in grupo["hooks"] if SCRIPT not in h.get("command", "")]
        hooks[ev] = [grupo for grupo in hooks[ev] if grupo["hooks"]]
        if not hooks[ev]:
            del hooks[ev]
    if not hooks:
        cfg.pop("hooks", None)
    return cfg


def poe(cfg):
    for ev, alvo in EVENTOS.items():
        grupo = {"hooks": [{"type": "command", "command": f'sh "{SCRIPT}"', "async": True, "timeout": 5}]}
        if alvo:
            grupo["matcher"] = alvo
        cfg.setdefault("hooks", {}).setdefault(ev, []).append(grupo)
    return cfg


acao = sys.argv[1] if len(sys.argv) > 1 else "show"
if acao == "show":
    print(json.dumps(poe({}), indent=2))
elif acao in ("on", "off"):
    cfg = tira(json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {})
    if acao == "on":
        poe(cfg)
    copia = ARQ.with_name("settings.json.before-companion")
    if ARQ.exists() and not copia.exists():  # only the first one is the original
        shutil.copy2(ARQ, copia)
    ARQ.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Hooks:", acao)
else:
    sys.exit(__doc__)
