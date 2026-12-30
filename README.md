# GCN YuanCon patcher (deprecated)

> **This skill no longer patches the game.** GCN 1.2.2.1 protects the code that the patch changed, and patching it would mean breaking that protection. The last version that could be patched is 1.1.9.1.

The patch made GCN play better with a YuanCon controller in Keyboard mode. It changed two rules:

| | The game's own rule | With the patch (up to 1.1.9.1) |
|---|---|---|
| **Moving a booster** | Also hits tap, dual tap, beat, hold, dual hold and multi tap notes | Only counted for flick, dual slide, slide-hold and scratch notes |
| **Diagonal notes** (such as ↗) | One direction is enough (Up or Right) | Needed both directions (Up + Right) |

**Contents:** [What happened](#what-happened) · [What you can do](#what-you-can-do) · [Set up the controller](#set-up-the-controller) · [Undo the patch](#undo-the-patch) · [Troubleshooting](#troubleshooting) · [Good to know](#good-to-know)

## What happened

Every game update replaces the game file and removes the patch. Until 1.1.9.1 it could be put back each time. In 1.2.2.1 the developers scrambled the judgement code on purpose, so the patch can no longer be applied without breaking that protection. The game also has a new field that probably identifies changed game files, although this was not confirmed.

Nothing is wrong with your controller or your installation.

## What you can do

- **Ask the developers** for two optional settings: "boosters only count for slide notes" and "diagonals need both directions". Claude can write the message for you.
- **Keep playing with the controller.** Keyboard mode and key bindings do not need the patch.
- **Ask Claude to check a later version.** If the protection is ever removed, the skill could be brought back.

You do not need to install this skill to play. If you already have it, you can keep it for the points above or delete its folder:

```
%USERPROFILE%\.claude\skills\gcn-yuancon-patcher-skill
```

## Set up the controller

### Switch it to Keyboard mode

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

## Undo the patch

This is only needed if your installed game file is still patched. An update to 1.2.2.1 or later has already removed the patch.

Close the game and ask Claude:

> Restore the original GCN file.

To do it yourself, look in the game folder for the backup whose name ends in `.v<version>.orig`. Delete the patched game file, copy the backup, and remove `.v<version>.orig` from the copy's name.

**Only use a backup of the version you have installed.** An older backup does not match the updated game files. It is also an unpatched original, so it does not bring the patch back.

## Troubleshooting

| Problem | What to try |
|---|---|
| Boosters hit tap notes again, or one direction is enough for a diagonal | These are the game's own rules. An update has removed the patch, and it cannot be put back |
| Nothing happens when you press a button while binding | The controller is probably not in Keyboard mode. Hold the middle button and the left booster for 5 seconds again |
| The wrong direction was bound | Select the action again and move the booster straight, not diagonally |

## Good to know

- **Online scores:** the game sends information about its own files along with online scores. If you still use a patched older version, it may be noticed.
- **Your game file stays on your PC:** the skill does not upload it anywhere.
- **The old instructions** are in this repository's history, at commit `8b7cd85`.
