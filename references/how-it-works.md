# How the patch works

> **Deprecated, kept for reference.** This describes the patch for versions up to 1.1.9.1. It is no longer built or installed. See `SKILL.md`.

Contents: [Input path](#input-path) · [Change A](#change-a-boosters-only-slide) · [Change B](#change-b-diagonals-need-two-keys) · [Call sites](#why-each-call-site-has-its-own-loader) · [Placement](#where-the-new-code-goes) · [Test setup](#test-setup) · [Game limits](#limits-that-belong-to-the-game)

Offsets are from versions 1.1.2 and 1.1.9, where they are the same. Addresses are not listed because they change; see `profile.json`.

## Input path

1. **Key event** (`key_event`): `(input, key id, down, 1)`. Key ids: 0 left hit, 1-4 left Up/Left/Down/Right, 5 right hit, 6-9 right Up/Left/Down/Right. Events are queued.
2. **Update** (`update`): `(input, time in ms)`. Runs once per game step (16.667 ms, whatever the frame rate option says) and calls the poll function through the vtable (slot 0x88).
3. **Poll** (`poll`): turns queued events into snapshots and calls **apply** (`apply`) at two places. One call runs for each queued snapshot, the other for the current state.
4. **Apply**: `(input, snapshot, time)`. Updates one contact record per hand.
5. **Judge** (`judge`): goes through the notes, reads contacts through a vtable accessor (slot 0x38) and records hits with `record`.

**Snapshot**, 40 bytes: +0x00 left hit, +0x0D left direction mask, +0x10 right hit, +0x1D right direction mask. Direction bits: Up 1, Down 2, Left 4, Right 8.

**Contact record**, 76 bytes each from input+8: +20 pressed (what taps look for), +21 down, +28 hand, +56 (0x38) directions held, +57 new directions, +58 fresh directions, +60 flick vector (two int16), +64 flags, +72 valid.

In the original, a direction key creates a contact with "pressed" set. That is why boosters hit taps.

## Change A: boosters only slide

The two apply calls in poll go to a new function that does the following for each hand:

1. call the game's **direction contact** (`dir_contact`) with the direction mask, but without a press;
2. call the game's **hit contact** (`hit_contact`) with only the hit key.

Flick, slide-hold and scratch notes read directions, so they still work. Taps, beats and holds read presses, so only the hit key counts. The game already uses these two functions for another type of controller.

## Change B: diagonals need two keys

**Match** (`match`): `(note angle, input angle, new directions, mirror)` returns whether a direction input fits a note. It accepts neighbouring 45-degree sectors, so Up alone passes for up-right. The table `8,0,1,0,4,0,2,0` (direction bit per sector, 0 for diagonals) belongs to this function and is how it is found.

Redirected calls run this rule first:

- not the keyboard object (vtable differs): the game's own match, unchanged;
- straight note: the game's own match, unchanged;
- diagonal note: continue to the game's match only if the input points exactly along the diagonal **or** both needed keys are held; otherwise no match.

The "or" matters. If one key was let go for a moment, the game's direction vector shows only the other key, although both are down.

Keys needed: up-right 9, up-left 5, down-left 6, down-right 10. Mirror swaps Left and Right (XOR 0x0C).

For a slide-hold the rule applies only to starting it. While it is being held, the game's own tolerance stays, so a brief slip does not break it.

## Why each call site has its own loader

The match function does not receive the input object or the held keys, so a small stub loads them from the caller's registers or stack into rax and r11b, then jumps to the shared rule.

| Kind | Used for | Input object | Held keys |
|---|---|---|---|
| flick | single flick | first field of the view, by register | record on the stack + 0x38 |
| dual (two calls) | dual slide | same, other register | record on the stack + 0x38 |
| pair | two flicks close together | on the stack | record on the stack + 0x38 |
| slidehold | slide-hold | only through the 4th argument | record passed as 3rd argument |

`locate` derives these from the accessor call before each match call and checks that nothing overwrites them in between. For slide-holds, the callers go through a stub ("home") that saves the input object in the 4th argument's stack slot, which the function does not use.

Two match calls are left alone on purpose: one decides which nearby note a key is meant for (it does not judge), and one sits in a function nothing refers to.

## Where the new code goes

- `padding` (default when it fits): unused space at the end of `.text`, plus 0xCC alignment gaps for small stubs. File size stays the same.
- `section`: a new read/execute section. Used automatically when the padding is too small.

The apply replacement has a stack frame, so it gets an entry in the unwind table. The rule and stubs have no frame and need none. The PE checksum is updated.

## Test setup

`gcn_verify.py` creates a keyboard object with the game's constructor, builds one note, sends key events, and calls update and judge. It needs the addresses `ctor`, `key_event`, `update`, `view`, `judge`, `record`, `pair_fn` and these structure offsets (`LAYOUT` in the script; override them with a `"layout"` object in `profile.json`):

| Name | Offset | Meaning |
|---|---|---|
| style | 42448 | play mode, must be 5 for this input style |
| win1, win2, win3 | 25384, 25388, 25392 | timing windows, floats |
| mirror, rotated | 25398, 42391 | option flags |
| notes, state_size | 25096, 136 | note state array and stride |
| state_note | 72 | pointer from state to note |
| note_time, note_angle, note_type | 8, 12, 40 | fields of a note |

Note types: 1 tap, 2 flick, 3 hold, 4 scratch, 5 beat, 6 multi tap, 9 dual tap, 10 slide-hold, 15 dual hold, 16 dual slide.

If `verify` exits 3:

- *"import X is not modelled"*: the code now uses another library function. Add it to `Game._import` with its documented behaviour.
- *unmapped memory*: an object is larger or has a new pointer. Look at the instruction it names.
- *original not as expected in every group*: an offset moved. Compare the first 0x100 bytes of `judge` between versions and look for the constants above.
- *only one note type*: that note's fields or rules changed. Decompile its branch in `judge`.

Fix the setup until the **original** gives the expected baseline. Only then do the patched results mean anything. Do not adjust the expected patched values: they state what the user asked for.

## Limits that belong to the game

- With one key of a booster already held, a second key counts as a new flick only if it lands within 3 updates (about 50 ms).
- A direction pressed again within 2 updates of being let go does not count as new.

They are left as they are. Mention the first one to the user, because it sets how close together the two keys of a diagonal must be.
