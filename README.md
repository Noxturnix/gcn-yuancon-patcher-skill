# GCN YuanCon patcher

A skill for Claude Code that makes GCN play better with a YuanCon controller. It changes two rules, for keyboard input only:

| | Without the patch | With the patch |
|---|---|---|
| **Moving a booster** | Also hits tap, dual tap, beat, hold, dual hold and multi tap notes | Only counts for flick, dual slide, slide-hold and scratch notes |
| **Diagonal notes** (such as ↗) | One direction is enough (Up or Right) | Needs both directions (Up + Right) |

Every game update replaces the game file and removes the patch. Ask Claude to run this skill again after each update.

**Contents:** [Install the skill](#1-install-the-skill) · [Set up the controller](#2-set-up-the-controller) · [Patch the game](#3-patch-the-game) · [Undo the patch](#undo-the-patch) · [Troubleshooting](#troubleshooting) · [Good to know](#good-to-know)

## 1. Install the skill

You need Windows, [Claude Code](https://claude.com/claude-code) and an internet connection the first time.

1. Copy the whole `gcn-yuancon-patcher-skill` folder into your personal skills folder:

   ```
   %USERPROFILE%\.claude\skills\
   ```

   Paste that path into the File Explorer address bar to open it. If the `skills` folder does not exist, create it. `SKILL.md` must end up here:

   ```
   %USERPROFILE%\.claude\skills\gcn-yuancon-patcher-skill\SKILL.md
   ```

2. Install `uv`, the small tool that runs the skill's scripts. Open a terminal and enter:

   ```
   winget install --id astral-sh.uv -e
   ```

   The scripts download the few Python packages they need the first time they run.

3. Close Claude Code and open it again. Type `/` and check that `gcn-yuancon-patcher-skill` is in the list.

## 2. Set up the controller

### Switch it to Keyboard mode

The patch only affects keyboard input, so the controller has to act as a keyboard.

1. Connect the YuanCon controller to the PC.
2. Hold the **middle button** and the **left booster** together for **5 seconds**.

### Bind the buttons in the game

1. Start GCN and open **Options > Input > Key Bindings**.
2. Select an action, then press the matching button or move the matching booster on the controller.
3. Do this for all ten actions:

   | Left hand | On the controller | Right hand | On the controller |
   |---|---|---|---|
   | **Left Hit** | Left booster's button | **Right Hit** | Right booster's button |
   | **Left Up** | Left booster up | **Right Up** | Right booster up |
   | **Left Left** | Left booster left | **Right Left** | Right booster left |
   | **Left Down** | Left booster down | **Right Down** | Right booster down |
   | **Left Right** | Left booster right | **Right Right** | Right booster right |

Move the booster straight in one direction while binding. A diagonal presses two keys at once, and the wrong one may be saved. Diagonals have no action of their own: the game combines the two directions.

**Left Hit (Alt)** and **Right Hit (Alt)** are optional. Use them if you want a second button for a hit.

## 3. Patch the game

1. Let the game finish updating, then close it.
2. Open Claude Code in the folder where GCN is installed.
3. Ask in your own words, for example:

   > GCN was updated. Put my YuanCon patch back on.

   Or type `/gcn-yuancon-patcher-skill`.

Claude finds the right code in the new version, builds the patched file, and tests it in an emulator against the original. It installs the patch only if every test passes, and keeps a backup of the original in the game folder. If the game has changed too much to patch safely, Claude tells you and leaves it as it is.

Afterwards, play a song with taps, holds and diagonals to check that it feels right. The tests run the game's code, but they do not play the game.

## Undo the patch

Close the game and ask Claude:

> Restore the original GCN file.

To do it yourself, look in the game folder for the backup whose name ends in `.v<version>.orig`. Delete the patched game file, copy the backup, and remove `.v<version>.orig` from the copy's name. Only use a backup of the version you have installed.

## Troubleshooting

| Problem | What to try |
|---|---|
| Nothing happens when you press a button while binding | The controller is probably not in Keyboard mode. Hold the middle button and the left booster for 5 seconds again |
| The wrong direction was bound | Select the action again and move the booster straight, not diagonally |
| Boosters hit tap notes again | An update has probably removed the patch, so ask Claude to patch the game again. If there was no update, check that the controller is in Keyboard mode |
| Diagonal notes are missed | Both directions must arrive almost together, within about 50 ms. Push the booster right into the corner. Also check that all four directions of that booster are bound |
| Claude says the game is running | Close the game completely, then ask again |
| Claude does not use the skill | Check the folder location in step 1, restart Claude Code, or type `/gcn-yuancon-patcher-skill` |

## Good to know

- **Online scores:** the game sends information about its own files along with online scores, so a changed game file may be noticed. The skill does not hide this. Whether to play online with the patch is your decision.
- **Other input is not changed:** other controller modes and touch keep the game's normal rules.
- **Your game file stays on your PC:** the skill does not upload it anywhere.
