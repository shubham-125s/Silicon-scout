# Results on the golden test cases

Written by `python -m siliconscout.evaluate score`. Do not edit.

| System | incomplete_supplies | missing_supply | swapped_supplies | wrong_rail | wrong_voltage | All | Other parts flagged |
|---|---|---|---|---|---|---|---|
| validator | 0 of 2 | 0 of 3 | 0 of 5 | 0 of 1 | 0 of 4 | **0 of 15** | 2 |
| hand-written rule | 0 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 11 |
| siliconscout, run 1 | 0 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 11 |
| siliconscout, run 2 | 0 of 2 | 0 of 3 | 2 of 5 | 0 of 1 | 0 of 4 | **2 of 15** | 1 |

Other parts flagged: parts of the test boards that the fix did not change. They were not checked, so they
can be false alarms or other mistakes.

## Each case

| Case | Mistake | validator | hand-written rule | siliconscout, run 1 | siliconscout, run 2 |
|---|---|---|---|---|---|
| case02 | swapped_supplies | agent | found | found | agent |
| case03 | swapped_supplies | agent | found | found | found |
| case04 | swapped_supplies | agent | found | found | agent |
| case05 | swapped_supplies | agent | found | found | found |
| case06 | swapped_supplies | agent | found | found | agent |
| case08 | incomplete_supplies | agent | agent | not learned | not learned |
| case09 | incomplete_supplies | agent | agent | not learned | not learned |
| case11 | wrong_rail | agent | agent | not learned | not learned |
| case13 | wrong_voltage | agent | agent | not learned | not learned |
| case14 | wrong_voltage | agent | agent | not learned | not learned |
| case15 | wrong_voltage | data | data | data | data |
| case16 | wrong_voltage | agent | agent | not learned | not learned |
| case18 | missing_supply | data | data | data | data |
| case19 | missing_supply | data | data | data | data |
| case20 | missing_supply | agent | agent | not learned | not learned |

- **found**: it flags the part that the maintainer fixed, and a rule no longer flags it after the fix.
- **data**: missed, and the mistake or its evidence is not in the files.
- **tool**: missed, because a query failed or an answer is missing.
- **not learned**: missed, and this run has no rule from a teach case with this kind of mistake.
- **agent**: missed, although the evidence was there. For the validator and the hand-written rule: not covered.

Models: siliconscout, run 1 = gemini-3.5-flash-lite, siliconscout, run 2 = gemini-3.5-flash-lite
