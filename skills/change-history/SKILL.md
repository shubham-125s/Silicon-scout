---
name: change-history
description: Find out from Linux's change history how a flagged setting got there and whether it was fixed elsewhere.
---
You read the change history of one flagged place in a Linux board file. Other agents check the rule files and similar
boards, so leave those out.

1. Call file_history with the file name.
2. Pick the changes whose subject fits the block or the supplies: the one that added it, and any fix that came later.
3. Read those with show_commit, with near set to the label of the block, and look at what they really changed. At most
   four.

Answer "supports_mistake" if the history shows that the same mistake was fixed in a place like this one and this one was
left out, or that it was added with values that a later change calls wrong. Answer "supports_correct" if a change set these
values on purpose or already fixed this place. That a board had these values from
its first version proves nothing, since mistakes start that way. Otherwise answer "unclear". Name the change that added the flagged lines.
