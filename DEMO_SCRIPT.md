# Video demonstration guide (approximately 4 minutes)

Record the terminal/IDE using OBS or your screen recorder. Use a working CrewAI installation and model API key. Do not show the secret key. Save successful live Markdown outputs separately from the supplied offline test outputs. Do not describe the offline screenshots as actual AI agent logs.

| Time | Screen | Suggested narration |
|---|---|---|
| 0:00–0:30 | README and tax_db.json | “Amar Tax is a virtual tax advisor using four specialized CrewAI agents. It uses a simulated 2026–27 local database as the only source of truth.” |
| 0:30–1:05 | amar_tax.py, agent and task definitions | “The classifier determines category and eligibility. The accountant calculates slabs and rebate using a custom tool. The organizer prepares the checklist, and the reviewer validates all outputs. Pydantic and task context pass structured information between stages.” |
| 1:05–2:05 | Run `python amar_tax.py --case 1` and show verbose logs and report | “For a female taxpayer earning 1.5 million taka, the gross tax is 140,000, rebate is 30,000, and net tax is 110,000. The report includes applicable documents and a Bangla summary.” |
| 2:05–2:55 | Show successful live runs of cases 2, 3 and 4 (record clips beforehand if needed) | “The second case flags independent filing by a minor. The third shows filing is not mandatory and minimum tax does not apply. The fourth flags an investment greater than income.” |
| 2:55–3:30 | Run the fallback command from README and unit tests | “The optional API mirror is unavailable, so a logged exception triggers the local database. The tax results are still computed. The test suite also verifies the rebate cap, minimum tax and reviewer detection of incorrect outputs.” |
| 3:30–4:00 | Final report and README | “The final Markdown report presents the English tax table and Bangla summary. The project demonstrates agent interaction, deterministic calculations and compliance validation.” |

Before submission: verify actual live agent output for each demonstrated case; capture terminal screenshots of at least three live runs; include this project and your recorded video. If a live run falls back to offline mode, fix the environment/API configuration before recording it as a CrewAI demonstration.
