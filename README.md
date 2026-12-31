# GCN YuanCon patcher (no longer needed)

> **You do not need this patch anymore.** Since version 1.2.3, GCN has both changes as official settings: **Booster Slide Only** and **Strict Diagonals**. Update the game and turn them on.

The patch made GCN play better with a YuanCon controller in Keyboard mode. The game can now do the same by itself:

| Setting in GCN 1.2.3 or later | Off | On |
|---|---|---|
| **Booster Slide Only** | Moving a booster also hits other notes, such as taps and holds | Moving a booster only hits slides, slide-holds and scratches |
| **Strict Diagonals** | One direction is enough for a diagonal note such as ↗ (Up or Right) | A diagonal note needs both directions (Up + Right) |

**Contents:** [Turn on the settings](#turn-on-the-settings) · [Set up the controller](#set-up-the-controller) · [If you used the patch](#if-you-used-the-patch) · [Troubleshooting](#troubleshooting) · [Good to know](#good-to-know)

## Turn on the settings

1. Update GCN to version 1.2.3 or later.
2. Start the game and open **Options > Input**.
3. Turn on **Booster Slide Only** and **Strict Diagonals**. They are below Key Bindings.

The two settings are separate. Turn on both to get what the patch did.

You do not need this skill for that. If you have it installed, you can delete its folder:

```
%USERPROFILE%\.claude\skills\gcn-yuancon-patcher-skill
```

## Set up the controller

### Switch it to Keyboard mode

1. Connect the YuanCon controller to the PC.
2. Hold the **middle button** and the **left booster** together for **5 seconds**.

### Bind the buttons in the game

1. Start GCN and open **Options > Input > Key Bindings**.
2. Select **YUANCON**. This applies the game's own preset for the controller (H/WASD + G/OKL;).

If a button or direction does not match after that, bind it by hand: select the action, then press the matching button or move the matching booster on the controller. These are the ten actions:

| Left hand | On the controller | Right hand | On the controller |
|---|---|---|---|
| **Left Hit** | Left booster's button | **Right Hit** | Right booster's button |
| **Left Up** | Left booster up | **Right Up** | Right booster up |
| **Left Left** | Left booster left | **Right Left** | Right booster left |
| **Left Down** | Left booster down | **Right Down** | Right booster down |
| **Left Right** | Left booster right | **Right Right** | Right booster right |

Move the booster straight in one direction while binding. A diagonal presses two keys at once, and the wrong one may be saved. Diagonals have no action of their own: the game combines the two directions.

**Left Hit (Alt)** and **Right Hit (Alt)** are optional. Use them if you want a second button for a hit.

## If you used the patch

Just update the game. The update replaces the patched file, and the two settings take over from the patch. You do not have to undo anything first.

The patch left backups in the game folder, with names that end in `.v<version>.orig`. Once you have updated, you can delete them. Do not copy an old backup over the updated game: it does not match the newer game files.

## Troubleshooting

| Problem | What to try |
|---|---|
| Boosters hit tap notes, or one direction is enough for a diagonal | Turn on **Booster Slide Only** and **Strict Diagonals** in Options > Input. If you used the patch, an update has removed it, and these settings replace it |
| The two settings are not there | Your game is older than 1.2.3. Update it |
| Nothing happens when you press a button while binding | The controller is probably not in Keyboard mode. Hold the middle button and the left booster for 5 seconds again |
| The wrong direction was bound | Select the action again and move the booster straight, not diagonally |

## Good to know

- **The patch only worked up to version 1.1.9.1.** Version 1.2.2.1 protected the code that it changed. The official settings replace it, so it will not come back.
- **Do not keep playing on a patched older version.** The game sends information about its own files along with online scores, so a changed file may be noticed.
- **Your game file stays on your PC:** the skill does not upload it anywhere.
- **The old instructions** are in this repository's history, at commit `8b7cd85`.
