---
name: gcn-yuancon-patcher-skill
description: "DEPRECATED: no longer patches GCN. Since version 1.2.2.1 the game protects its judgement code, so the YuanCon controller patch (boosters hit only slide notes, diagonals need both direction keys) cannot be re-applied without breaking that protection. Still use this whenever the user asks to patch, re-patch, check or restore the GCN executable for a YuanCon or keyboard-style controller, or says that an update wiped their patch, that boosters hit tap notes again or that diagonals accept a single direction again, even if they do not name this skill. It explains why the patch has ended, checks the installed file, restores an original from its backup, and helps with alternatives such as asking the developers for an option."
---

# GCN YuanCon patcher (deprecated)

This skill used to change two judgement rules in GCN for a YuanCon controller in keyboard mode: boosters hit only slide notes, and diagonal notes needed both direction keys. **It no longer patches the game.** The last version it worked on is 1.1.9.1.

## Why it ended

Checked on 2026-12-29 with the original 1.2.2.1 executable:

- The judgement code is now deliberately obfuscated: flattened control flow, encrypted jump targets and scrambled pointers. `locate` finds almost none of the functions it needs, and the match calls that the patch redirected are hidden.
- A new `code_hash` field sits next to the integrity information and note log that go with a play. Its name suggests that it identifies modified files. What it covers was not confirmed, so do not state it as fact.

The developers added this to stop changes to exactly this code. Patching would mean defeating that protection, in a game with online scores and multiplayer. So do not deobfuscate the code, search for the functions by hand, or look for another place to hook the same rules. The scripts are not broken, and repairing them would not help.

## When the user asks for the patch

1. Check what is installed. This only reads files:

   ```
   uv run --script <skill>/scripts/gcn_patch.py inspect "<game folder>"
   ```

2. Tell the user briefly that the patch has ended and why, that their game file was not changed, and what they can do instead (below). Say that this is a decision not to break the protection, not proof that it is impossible.

If the installed file is already patched, say so and leave it alone. The next update will remove the patch, and it cannot be put back.

Do not build or install a patch for an older version either. The game updates itself, and an old executable does not match newer game files.

## What still helps

- **Asking the developers.** Offer to draft a request for two optional settings, off by default: "boosters only count for slide notes" and "diagonals need both directions". Mention that both make the game stricter, and that the two directions of a diagonal need a short window (about 50 ms). Leave it to the user to send it, and to decide whether to mention the patch.
- **Controller setup.** Keyboard mode and key binding work without the patch. See `README.md`.
- **Gamepad mode is not a known way around it.** In 1.1.9 it used the same combined hit and direction code as the keyboard. This was not checked in 1.2.2.1; trying it in the game is harmless.

## Restore an original

Backups are next to the game as `<name>.v<version>.orig`.

1. Run `inspect` on the game folder. Restore only if the installed file is patched and a backup has **the same version**. An older backup does not match the rest of the game files and would not bring the patch back, because it is an unpatched original.
2. If the game is running, ask the user to close it. Do not end it yourself.
3. Copy the backup over the installed executable, then check that both have the same SHA-256.

If no backup has the right version, suggest reinstalling or updating the game.

## If a newer version comes out

The protection could be removed one day. To check, copy the new executable to a temporary folder and run `locate` there, which only reads it:

```
uv run --script <skill>/scripts/gcn_patch.py locate original.exe -o profile.json
```

- **PROBLEMS, with shape matches around 0.1 to 0.2:** still protected. Stop here and say so.
- **"everything located, no problems":** the protection seems to be gone. Do not patch yet. Tell the user and ask whether they want to bring the skill back. The full workflow is in this repository's history, in the version of `SKILL.md` at commit `8b7cd85`.

## Boundaries

- Do not disable, bypass or falsify the game's protection or the integrity information it sends with online scores.
- Do not start the game, and do not upload the executable or parts of it anywhere.

## Kept for reference

`scripts/` and `references/` are unchanged apart from a notice, and describe versions up to 1.1.9.1. Only `inspect` and `locate` are still in use.
