# Contributing

The README explains how to [set up the project and run the tests](README.md#development).

- To report a wrong result, open an issue with the smallest file that shows it. Replace keys, tokens and private addresses first.
- To change a rule, add a case to `tests/cases.json`, then change both `src/mcp_config_validator/validate.py` and `docs/validator.js`. The tests fail if they disagree.
- A rule needs a reason: a link to the documentation, or an example of a server that fails to load.
