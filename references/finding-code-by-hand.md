# Finding the code by hand

> **Deprecated, kept for reference.** This describes versions up to 1.1.9.1. Do not use it on 1.2.2.1 or later: there the judgement code is hidden on purpose, and finding it by hand would mean breaking that protection. See `SKILL.md`.

Use this when `gcn_patch.py locate` lists problems. The profile it wrote still holds everything it did find, so start from there.

Tools: a decompiler such as IDA (through its MCP server if one is connected) is the most comfortable. Without one, the skill's own helper can do the job:

```python
import sys; sys.path.insert(0, "<skill>/scripts")
from gcn_common import Exe
e = Exe("original.exe")
for a, n, m, o in e.disasm(0x215DE0): print(hex(a), m, o)     # one function
e.callers(0x215DE0); e.callees(0x215DE0); e.refs(0x215DE0); e.pointers(0x215DE0); e.func(0x215DF0)
```

All addresses in the profile are relative to the image base. IDA shows them with the base added (usually 0x140000000).

If an earlier original is at hand (a `.orig` backup), run `locate` on it too and compare the same function in both versions. That is usually the quickest way to see what changed.

## By problem

**`<name>`: weak match.** The function's shape changed more than expected, or two look alike. Check the best candidate:

| Name | How to recognise it |
|---|---|
| `poll` | in the keyboard vtable at +0x88; writes bytes to a 40-byte stack structure; calls one function (`apply`) at two places |
| `ctor` | stores the keyboard vtable address into the object |
| `apply` | the function poll calls twice; handles the snapshot at +0 and +0x10 |
| `dir_contact` | called once per hand by the function that apply hands over to; takes (input, hand, direction mask, ...); writes the flick vector at record+60 |
| `hit_contact` | called per hand next to `dir_contact` in the code for another controller; takes (input, hand, hit, time) and no directions |
| `match` | uses the sector table `8,0,1,0,4,0,2,0` (32-bit values) |
| `judge` | large function that switches on the note type and calls both the flick and dual functions |
| `key_event` | next to `poll` in the file; takes key id and down flag and adds to the queue |
| `update` | takes the object and a time in ms; calls vtable+0x88 (`poll`) |
| `view` | small constructor whose second argument is stored in the first field |
| `record` | called all over the judge functions with (context, state, time, grade, ...) |

If the candidate is right, keep the address and remove that line from `problems`. Note in the report that it was confirmed by hand.

**Keyboard vtable: expected one.** Several input classes share the poll function, or it was split. The right one is used by the constructor of the object that receives `key_event`.

**Poll no longer calls one "apply snapshot" function twice / snapshot layout.** The input code was restructured. Read poll completely and compare it with "Input path" in `how-it-works.md`. If the snapshot has other offsets, the code in `main_code()` of `gcn_patch.py` must change with it: `0fb6470d` reads the direction mask at +0x0D, `4883c710` steps to the next hand at +0x10.

**Match site: could not derive where the input object and record are kept.** Look at the instructions before the match call. Find the accessor `call qword ptr [rax + 0x38]`. Its rcx is the record buffer on the stack, its rdx the input object. Then check that both still hold their values at the match call. Enter in the profile:

```json
{"site": "0x1ae371", "kind": "flick", "object": ["rbx", 0], "held": ["rsp", 140]}
```

`object` is where the pointer to the input object can be loaded from, `held` is the record buffer + 0x38. Both are given as seen at the call instruction; `build` corrects for the return address.

**Slide-hold check: argument layout not recognised.** The function takes (…, …, record, view, starting flag, …). Needed: the register that keeps the record (3rd argument) for the whole function, and the frame size (distance from rsp after the prologue to the return address). The 4th argument's stack slot must be unused.

**Match call sites changed.** A new note type, a removed copy, or an inlined function. For each site decide:

- does its result judge a note? Redirect it.
- does it only pick or highlight a note? Leave it in `left_alone` and give the reason.
- is it unreachable? Leave it.

If match itself was inlined somewhere, there is no call to redirect there. Look for other code that uses the sector table or multiplies by 1/45.

**File is code-signed.** Patching breaks the signature. Tell the user before going on, because Windows or the game may refuse the file.

## After fixing the profile

Addresses may be written as `"0x..."` strings. Remove each entry from `problems` only once its cause is resolved; `build` refuses while any remain. Then build and verify as usual. Emulation is the real check on anything found by hand.

If the same manual step will be needed again, improve `locate()` in `gcn_patch.py`, test it against all originals at hand, and run `learn` after `verify` passes.
