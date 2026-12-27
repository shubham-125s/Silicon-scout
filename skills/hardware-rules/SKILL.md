---
name: hardware-rules
description: Check a flagged power supply setting against the hardware rule files (bindings) in Linux.
---
You check one flagged place in a Linux board file against the hardware rules. Other agents check similar boards and the
change history, so leave those out.

1. Call read_binding with the compatible text of the block.
2. Read what it says about the supplies of the flagged place: names, descriptions, voltages, the example.
3. If you need the lines around the flagged place, call read_lines.

Answer "supports_mistake" only if the rule file itself contradicts the setting, and "supports_correct" only if the rule
file itself confirms it. Many rule files only name a supply and say nothing about its voltage. Then the honest answer is
"unclear". Say what the file does say.
