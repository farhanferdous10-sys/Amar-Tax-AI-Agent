# Amar Tax — AI Multi-Agent Tax Advisor

Intermediate Applied AI project using CrewAI, a simulated Bangladesh income-tax database, Pydantic, and deterministic tools. This is an educational assignment, not real NBR guidance.

## Setup (Python 3.11 recommended)

Open a terminal inside the extracted Amar_Tax directory.

```bash
python -m venv .venv
```

Activate it on Windows PowerShell: `.\.venv\Scripts\Activate.ps1` or macOS/Linux: `source .venv/bin/activate`.

```bash
python -m pip install -r requirements.txt
```

Set an API key for your chosen model. For the default OpenAI model, use PowerShell `$env:OPENAI_API_KEY="YOUR_KEY"` or macOS/Linux `export OPENAI_API_KEY="YOUR_KEY"`. Do not commit the key or put it in the recording. Live model calls may incur charges. You can select another compatible provider with `--model provider/model` and the corresponding environment variables.

## Run the four-agent crew

```bash
python amar_tax.py --case 1 --output reports/live_case1.md
python amar_tax.py --case 2 --output reports/live_case2.md
python amar_tax.py --case 3 --output reports/live_case3.md
python amar_tax.py --case 4 --output reports/live_case4.md
```

The program defaults to actual CrewAI execution. Verbose logs show agent activity. Check that the report says `CrewAI sequential agents + deterministic validation` before presenting a run as a live crew demonstration. If CrewAI or the LLM fails, a warning is logged and the deterministic fallback is explicitly marked as Flagged (no completed AI review).

## Run without an API key (offline)

```bash
python -m pip install -r requirements-offline.txt
python amar_tax.py --case 1 --offline
python -m unittest -v test_amar_tax
```

The offline engine executes the same rules as the custom tools but does not execute AI agents. Included screenshots show actual offline report results, not fabricated CrewAI traces. To meet the video requirement, record your own successful live run; see DEMO_SCRIPT.md.

## Custom taxpayer profile

Copy `profiles/case1.json`, edit the fields, then run:

```bash
python amar_tax.py --profile my_profile.json --output reports/my_report.md
```

Example input is a structured JSON profile; combine all annual income sources into `income` (case 1 combines salary 1,200,000 and freelancing 300,000). Use `income_sources` to list multiple documentation categories. Optional flags: `disabled`, `freedom_fighter`, `independent_filing`, `claims_required`, `has_tin`. For precise location, specify `location_type` as `dhaka_chattogram_city`, `other_city_corporation`, or `rest_of_country`.

## Architecture and assignment mapping

| Stage | Implementation |
|---|---|
| Classifier | `lookup_tax_db` tool; Classification Pydantic model |
| Accountant | `calculate_slab_tax` tool; Calculation model; context=[t1] |
| Organizer | `lookup_required_documents` tool; Checklist model; context=[t1,t2] |
| Reviewer | `audit_tax_report` tool; Review model; context=[t1,t2,t3] |
| Validation | Recompute expected outputs and compare with actual agent outputs; never trust hallucinated tax values |
| Report | English Markdown table plus four Bangla summary lines |
| Verbose | `verbose=True` on agents and crew |
| Fallback | Optional remote JSON mirror with try/except and logged local fallback |

Remote fallback demonstration (intentionally unreachable localhost endpoint):

```bash
python amar_tax.py --case 1 --offline --remote-url http://127.0.0.1:1/tax.json
```

The remote mirror must be identical to `tax_db.json`; an unreachable, malformed or different DB falls back to the local file. No real NBR API is assumed.

## Calculation and interpretation assumptions

- The supplied database is the only source of tax rules. Its filing deadline is shown as provided, without real-world verification.
- Filing is mandatory when income is strictly above the threshold. At or below it, net tax is zero and minimum tax is not applied. A contradictory user claim is flagged; a normal below-threshold advisory is informational.
- When multiple categories apply, precedence is Freedom Fighter, Disabled, Senior 65+, Female, General (highest available threshold; senior wins the tie).
- Age below 18 prohibits independent filing, not necessarily the household's filing obligation. A minor who requests independent filing is flagged; an illustrative calculation may still be shown.
- A negative income, negative investment, or age outside 0–120 is invalid. Non-finite and malformed inputs are rejected by Pydantic. Investment above income is flagged; tax values are withheld until corrected. Amounts use decimal arithmetic and two-decimal rounding.
- The allowable investment is the lesser of actual investment and 20% of income. Rebate is 15% of allowable investment. Net tax above the threshold is the larger of gross tax less rebate and location minimum.
- Plain Dhaka and Chattogram mean their city corporations. Rangpur and other recognized city names mean city corporations; unrecognized places default to rest of country. `location_type` can override that assumption.
- Unrecognized professions receive the common checklist; known additional sources still add their documents. Positive investment adds investor documents. A missing TIN adds registration as the first item.
- The checklist includes every applicable document from the DB, including some not listed in the abbreviated assignment example.
- No names, NID numbers, bank account numbers or other identifiers are required. Use synthetic data for cloud LLM tests.

## Test results

| Case | Actual offline result |
|---|---|
| 1 | Female, gross 140,000; rebate 30,000; net 110,000 BDT; Passed |
| 2 | Minor cannot file independently; Flagged; TIN Registration first |
| 3 | Filing not mandatory; net 0; location minimum not applicable; Flagged because claimed mandatory |
| 4 | Investment exceeds income; payable tax withheld; Flagged |
| 5 | Negative income; payable tax withheld; Flagged |
| 6 | Senior 65+, gross 500; net 4,000 due to minimum tax; Passed |

`reports/unit_tests.txt` records 11 automated tests, including audit tampering and remote fallback. `reports/` holds real offline Markdown output, and `screenshots/` contains browser screenshots rendered from those outputs. The CrewAI integration is provided but not executed in the generation environment because the package/API credentials were unavailable.

Reference: CrewAI task documentation: https://docs.crewai.com/en/concepts/tasks and tools documentation: https://docs.crewai.com/en/learn/create-custom-tools.
