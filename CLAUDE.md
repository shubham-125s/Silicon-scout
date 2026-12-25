# SiliconScout: working notes

Read README.md first. It has the current status and results.

## Goal
An agent that finds hardware description mistakes in Linux device tree files for Qualcomm chips, learns a rule from
each confirmed fix, and looks for the same mistake on other boards. First version due 27 December 2026.
It is a resume project for Qualcomm's Associate Agentic Application Developer role (LangGraph, MCP, RAG, OWL/RDF
ontology, golden dataset, evaluation in CI, pytest).

## Next steps, in order
1. (Built, see README.) Ontology (rdflib, OWL/RDF): chip, block, supply, regulator, voltage. Generate it from the `.dtsi` files and from
   `Documentation/devicetree/bindings`. Every fact keeps its source file.
2. (Built with three tools: ontology query, past fixes, run a rule. No bindings search yet, see README.) MCP server with small typed tools: query the ontology (SPARQL), search bindings, compare similar boards, run a rule,
   read past fixes. Handle errors and timeouts clearly.
3. (Built. All runs are in docs/EXPERIMENTS.md.) LangGraph Scout and Investigator agents that use those tools.
4. (Built and run. SiliconScout did not clearly beat the plain LLM: 8, 5, 5 against 5, 5, 5 of 15. See docs/EXPERIMENTS.md.)
   Evaluation: the validator alone, a plain LLM, and SiliconScout on the golden set, run in CI. Report failures by
   cause: agent, tool or data.
5. (In the last three runs, b1 to b3, it wrote a usable swap rule each time. Whether its rules find mistakes on new boards is part B of experiment 2, not run yet.) The key test: give the agent only case01 and see whether it writes the swap rule itself.

## Rules
- Agents use the default ontology only. `--all-boards` contains the fixes of `test` cases.
- Python only. No web frontend.
- Free tools only: Gemini free tier, local storage, GitHub Actions.
- Never show the agent the `after` file, `added` lines, commit, subject or `maintainer_reason` of a `test` case.
- `teach` cases may be used for learning. `test` cases are for scoring only.
- Report results as they are, including failures. Never state a number that was not measured.
- Findings on current Linux are candidates until a person confirms them. Do not send patches without the owner's yes.
- Work in small steps, and explain each one simply. The owner must be able to explain all the code in an interview.
- Keep API keys in `.env`, which git ignores.
