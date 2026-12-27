# Engineering workflow

- Preserve scope: archive evidence is historical, synthetic drift is explicitly labeled, and no local result proves a live provider state.
- Make small, logically independent commits and push incrementally. Keep individual commits in normal merges.
- For every PR, verify CI on its final head, request/wait for exact-head Codex review, address actionable review threads and verify final main CI.
- Run the Python tests and Angular build; run actual disposable PostgreSQL and browser smoke for changes affecting these flows.
- Never run fixture tests against existing/live database accounts, expose the loopback server publicly, commit credentials, or invoke paid providers without separately authorized scope.
- Keep README architecture and demonstrated evidence current. Distinguish tested features, unknowns, and future roadmap.
