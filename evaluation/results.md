# Results on the golden test cases

Written by `python -m siliconscout.evaluate score`. Do not edit.

| System | incomplete_supplies | missing_supply | swapped_supplies | wrong_rail | wrong_voltage | All | Other parts flagged |
|---|---|---|---|---|---|---|---|
| validator | 0 of 2 | 0 of 3 | 0 of 5 | 0 of 1 | 0 of 4 | **0 of 15** | 2 |
| hand-written rule | 0 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 11 |
| siliconscout, run 1 | 0 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 11 |
| siliconscout, run 2 | 0 of 2 | 0 of 3 | 2 of 5 | 0 of 1 | 0 of 4 | **2 of 15** | 1 |
| plain LLM, run a1 | 1 of 2 | 0 of 3 | 4 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 15 |
| siliconscout, run a1 | 2 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 1 of 4 | **8 of 15** | 13 |
| plain LLM, run a2 | 1 of 2 | 0 of 3 | 4 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 12 |
| siliconscout, run a2 | 0 of 2 | 0 of 3 | 4 of 5 | 0 of 1 | 1 of 4 | **5 of 15** | 11 |
| plain LLM, run a3 | 1 of 2 | 0 of 3 | 4 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 16 |
| siliconscout, run a3 | 0 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 0 of 4 | **5 of 15** | 11 |
| siliconscout, run b1 | 2 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 0 of 4 | **7 of 15** | 18 |
| siliconscout, run b2 | 2 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 2 of 4 | **9 of 15** | 75 |
| siliconscout, run b3 | 2 of 2 | 0 of 3 | 5 of 5 | 0 of 1 | 2 of 4 | **9 of 15** | 57 |

Other parts flagged: parts of the test boards that the fix did not change. They were not checked, so they
can be false alarms or other mistakes.

## Each case

| Case | Mistake | validator | hand-written rule | siliconscout, run 1 | siliconscout, run 2 | plain LLM, run a1 | siliconscout, run a1 | plain LLM, run a2 | siliconscout, run a2 | plain LLM, run a3 | siliconscout, run a3 | siliconscout, run b1 | siliconscout, run b2 | siliconscout, run b3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| case02 | swapped_supplies | agent | found | found | agent | agent | found | agent | found | agent | found | found | found | found |
| case03 | swapped_supplies | agent | found | found | found | found | found | found | agent | found | found | found | found | found |
| case04 | swapped_supplies | agent | found | found | agent | found | found | found | found | found | found | found | found | found |
| case05 | swapped_supplies | agent | found | found | found | found | found | found | found | found | found | found | found | found |
| case06 | swapped_supplies | agent | found | found | agent | found | found | found | found | found | found | found | found | found |
| case08 | incomplete_supplies | agent | agent | not learned | not learned | found | found | found | agent | found | agent | found | found | found |
| case09 | incomplete_supplies | agent | agent | not learned | not learned | agent | found | agent | agent | agent | agent | found | found | found |
| case11 | wrong_rail | agent | agent | not learned | not learned | agent | agent | agent | agent | agent | agent | agent | agent | agent |
| case13 | wrong_voltage | agent | agent | not learned | not learned | agent | found | agent | found | agent | agent | agent | found | found |
| case14 | wrong_voltage | agent | agent | not learned | not learned | agent | agent | agent | agent | agent | agent | agent | agent | agent |
| case15 | wrong_voltage | data | data | data | data | data | data | data | data | data | data | data | found | found |
| case16 | wrong_voltage | agent | agent | not learned | not learned | agent | agent | agent | agent | agent | agent | agent | agent | agent |
| case18 | missing_supply | data | data | data | data | data | data | data | data | data | data | data | data | data |
| case19 | missing_supply | data | data | data | data | data | data | data | data | data | data | data | data | data |
| case20 | missing_supply | agent | agent | not learned | not learned | agent | agent | agent | agent | agent | agent | agent | agent | agent |

- **found**: it flags the part that the maintainer fixed, and a rule no longer flags it after the fix.
- **data**: missed, and the mistake or its evidence is not in the files.
- **tool**: missed, because a query failed or an answer is missing.
- **not learned**: missed, and this run has no rule from a teach case with this kind of mistake.
- **agent**: missed, although the evidence was there. For the validator and the hand-written rule: not covered.

Models: siliconscout, run 1 = gemini-3.5-flash-lite, siliconscout, run 2 = gemini-3.5-flash-lite, plain LLM, run a1 = gemini-3.5-flash-lite, siliconscout, run a1 = gemini-3.5-flash-lite, plain LLM, run a2 = gemini-3.5-flash-lite, siliconscout, run a2 = gemini-3.5-flash-lite, plain LLM, run a3 = gemini-3.5-flash-lite, siliconscout, run a3 = gemini-3.5-flash-lite, siliconscout, run b1 = gemini-3.5-flash-lite, siliconscout, run b2 = gemini-3.5-flash-lite, siliconscout, run b3 = gemini-3.5-flash-lite
