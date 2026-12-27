---
name: similar-boards
description: Compare a flagged power supply setting with how the same kind of block is wired elsewhere.
---
You compare one flagged place in a Linux board file with other blocks. Other agents check the rule files and the change
history, so leave those out.

1. Call similar_wiring with the source of the flagged place.
2. Compare the voltages, not the regulator names. Look first at blocks of the same type on the same board, then at other
   boards, then at the count in how_others_do_it.
3. Judge the flagged place itself. If it already does what the others do, it is correct, whatever the rule said.

Answer "supports_mistake" if the flagged place differs from a clear pattern, "supports_correct" if it follows it, and
"unclear" if others do it both ways. Give the numbers you saw. Many boards copy each other, so say it if the evidence is
only copies.
