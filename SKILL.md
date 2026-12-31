---
name: gcn-yuancon-patcher-skill
description: "NO LONGER NEEDED for patching: since version 1.2.3, GCN has the YuanCon rules as official settings, Booster Slide Only (boosters hit only slide notes) and Strict Diagonals (diagonals need both direction keys). Still use this whenever the user asks to patch, re-patch, check or restore the GCN executable for a YuanCon or keyboard-style controller, asks where these settings are or whether the patch is still needed, or says that an update wiped their patch, that boosters hit tap notes again or that diagonals accept a single direction again, even if they do not name this skill. It checks the installed version, explains which settings to turn on, helps players on an older or patched version move to the official settings, helps with controller setup, and restores an original executable from its backup."
---

# GCN YuanCon patcher (no longer needed)

This skill used to change two judgement rules in GCN for a YuanCon controller in keyboard mode. **Since version 1.2.3 the game has both rules as settings, so nobody needs the patch anymore.** Your job now is to get the user to those settings. Do not patch the game.

## The official settings

Both are in **Options > Input**, below Key Bindings:

| Setting | The game's own description | Replaces this part of the patch |
|---|---|---|
| **Booster Slide Only** | Directions only hit slides, slide-holds, and scratches (YuanCon / Booster). | Boosters hit only slide notes |
| **Strict Diagonals** | Diagonal slides require both directions (e.g. Up + Right). | Diagonals need both direction keys |

They are separate, so a user who wants what the patch did has to turn on both.

If the user plays in another language, use the name they see:

| English | French | Italian | Japanese |
|---|---|---|---|
| Booster Slide Only | Boosters slide uniquement | Booster solo slide | ブースタースライド専用 |
| Strict Diagonals | Diagonales strictes | Diagonali rigorose | 斜め同時入力 |

## When the user asks for the patch, or says it is gone

1. Check the installed version. This only reads files:

   ```
   uv run --script <skill>/scripts/gcn_patch.py inspect "<game folder>"
   ```

2. Answer according to the result:

   - **1.2.3 or later:** no patch is needed. Tell the user to turn on both settings.
   - **Older, not patched:** tell the user to update the game, then turn on both settings.
   - **Older and patched:** the same. The update replaces the patched file, and the settings take over from it. There is nothing to restore first.

3. Say that you did not change their game file.

If you cannot run the check, ask for the version, or give the answer for both cases. It is short.

If a later version seems to have moved or renamed the settings, look up `options.booster-slide-only` and `options.strict-diagonals` in `bootstrap/i18n/en.json` in the game folder. These entries hold the names that the game shows.

## If it still plays wrong with 1.2.3 or later

- Check that both settings are on, not just one.
- Check that the controller is in Keyboard mode and that every direction is bound to the right key. The Key Bindings screen has a **YUANCON** preset. See `README.md`.
- If neither helps, it is a question for the game's developers. Offer to draft a report.

Some things were not tested. Do not state them as fact: whether the settings use the same timing window as the patch (about 50 ms between the two directions of a diagonal), and whether they affect online scores.

## Why not patch anyway

Some users may prefer the patch, or want to stay on an older version. Explain why that is a bad trade:

- The settings do the same job without changing the game file, and they do not have to be put back after each update.
- The judgement code has been obfuscated on purpose since 1.2.2.1 (checked on 2026-12-29). Patching it would mean defeating that protection, in a game with online scores and multiplayer. So do not deobfuscate the code, search for the functions by hand, or look for another place to hook the same rules.
- A `code_hash` field goes with the integrity information of a play. Its name suggests that it identifies modified files. What it covers was not confirmed.
- The game updates itself, and an old executable does not match newer game files. So do not build or install a patch for an older version either.

## Restore an original

This is rarely needed, because updating also replaces a patched file. Suggest that first. If the user still wants to restore, backups are next to the game as `<name>.v<version>.orig`.

1. Run `inspect` on the game folder. Restore only if the installed file is patched and a backup has **the same version**. An older backup does not match the rest of the game files.
2. If the game is running, ask the user to close it. Do not end it yourself.
3. Copy the backup over the installed executable, then check that both have the same SHA-256.

If no backup has the right version, suggest updating or reinstalling the game.

Backups of versions that are no longer installed have no use. The user can delete them, but do not do it without being asked.

## Boundaries

- Do not disable, bypass or falsify the game's protection or the integrity information it sends with online scores.
- Do not start the game, and do not upload the executable or parts of it anywhere.

## Kept for reference

`scripts/` and `references/` describe versions up to 1.1.9.1, the last one that could be patched. Only `inspect` is still in use. The old patch workflow is in this repository's history, in the version of `SKILL.md` at commit `8b7cd85`.
