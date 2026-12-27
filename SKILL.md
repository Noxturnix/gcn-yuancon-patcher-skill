---
name: gcn-yuancon-patcher-skill
description: Re-applies the YuanCon controller judgement patch to GCN after a new game version is released, starting from the new original game file. The patch makes the eight booster directions stop hitting non-slide notes (tap, dual tap, beat, hold, multi tap) and makes diagonal flick notes need both direction keys (up-right = Up + Right). Use this whenever the user says GCN was updated or a new version came out, that the update wiped or broke their patch, that boosters hit tap notes again, that diagonals accept a single direction again, or asks to patch, re-patch, check or restore the GCN executable for a YuanCon or keyboard-style controller, even if they do not name this skill.
---

# GCN YuanCon patcher

The user plays GCN with a YuanCon controller, which the game sees as a keyboard. Two judgement rules are changed, for keyboard input only:

- **A. Boosters only slide.** The eight booster directions (left and right Up/Down/Left/Right) no longer hit tap, dual tap, beat, hold, dual hold or multi tap notes. They still work on flick, dual slide, slide-hold and scratch notes. The two hit keys work as before.
- **B. Diagonals need two keys.** A diagonal flick, dual slide or slide-hold start needs both directions of one booster: up-right = Up + Right. Straight notes are unchanged.

Every game update replaces the executable, so the patch has to be rebuilt for each version. Addresses move every time. The scripts find the code again by its shape and by how the pieces refer to each other, so never reuse addresses from an older version.

## Workflow

Scripts are in `scripts/` next to this file. Run them with uv, which fetches the Python packages they declare:

```
uv run --script <skill>/scripts/gcn_patch.py <command> ...
```

Without uv, make a virtual environment outside the game folder, `pip install pefile capstone unicorn`, and run them with its Python. Keep all working files in a temporary folder, not in the game folder.

### 1. Find the original file

```
gcn_patch.py inspect "<game folder>"
```

This recognises the game's executable by content and shows version, hash and whether this patch is in it. Use the current folder if it is the game folder, otherwise ask where the game is installed.

- Installed file **not patched**: normal after an update. Copy it to the temporary folder as `original.exe`.
- Installed file **already patched**: the update has not happened, or the patch is still there. Tell the user. If they want a rebuild, use the `.orig` backup with the same version.
- "Not patched by this tool" does not prove a file is untouched. If the user has applied other modifications, say that they will be carried along, or ask for a clean file.

### 2. Locate, build, verify

```
gcn_patch.py  locate original.exe -o profile.json
gcn_patch.py  build  original.exe profile.json -o patched.exe
gcn_verify.py original.exe patched.exe profile.json
```

Each takes seconds. `locate` must end with "everything located, no problems", `build` must report the checksum as valid or not used, and `verify` must end with "RESULT: all checks passed".

`verify` runs the game's own input and judgement code in an emulator, original against patched, over every note type, both boosters, all directions, mirror and 180-degree options, and random booster play. This is what shows that the patch is right for this version, so do not install without it.

| Result | Meaning | What to do |
|---|---|---|
| `locate` lists PROBLEMS (exit 2) | The game's code changed in that place | Read `references/finding-code-by-hand.md` and work through each problem |
| `verify` exits 3 | The original did not behave as expected in the emulator, so the test setup is out of date | Read "Test setup" in `references/how-it-works.md`; the patch is neither proven nor disproven |
| `verify` exits 1 | The patch does the wrong thing | Do not install. Read `references/how-it-works.md` and compare the failing group with the code |

Clearing a problem from the profile or loosening an expected result just to get past a stop defeats the purpose: a wrong redirect in the judgement code can crash the game mid-song. If it cannot be resolved, leave the game as it is and tell the user what was found.

### 3. Install

The user asked for the patch, so installing it is part of the job once every check has passed.

```
gcn_patch.py install "<installed executable>" --original original.exe --patched patched.exe
```

It refuses if the game is running (ask the user to close it; do not end it yourself) or if the installed file is not the original that was patched. It keeps a verified backup next to the game as `<name>.v<version>.orig` and checks the result's hash.

To undo, copy that backup over the installed executable. Only use a backup of the same version as the rest of the game files.

### 4. Remember this version

```
gcn_patch.py learn original.exe profile.json
```

This adds the new version's code shapes to `scripts/fingerprints.json`, which keeps recognition strong as the game drifts. Do it only after `verify` passed.

### 5. Report

Tell the user, briefly:

- the version patched, and that both changes are installed;
- where the backup is and how to go back;
- that it was tested by emulating the game's code, not by playing. Ask them to try a song with taps, holds and diagonals;
- that the two keys of a diagonal may land up to N updates apart (`verify` prints the figure). This is the game's own limit;
- that the next update will remove the patch again;
- the online-score caution below, if they have not heard it before.

## Boundaries

- The game sends integrity information along with online scores, so a modified executable may be noticed. Do not disable, bypass or falsify any of that, even to make the patch "work". Tell the user about the risk and let them decide how to play.
- Change only the two rules above. Other wishes (update prompts, timing windows, more keys) are separate requests.
- Do not start the game yourself; leave that to the user.
- Do not upload the executable or parts of it anywhere.

## Reference files

- `README.md`: written for the user. Covers installing this skill, switching the controller to Keyboard mode, binding its buttons and troubleshooting. Use it when they ask about setup, or when the patch is installed but the controller does not respond as expected.
- `references/how-it-works.md`: how input becomes a judgement, what each patched call does, where the new code goes, and the test setup. Read it when `verify` fails or before changing the patch.
- `references/finding-code-by-hand.md`: how to find each address with a disassembler and complete `profile.json`. Read it when `locate` reports problems.
