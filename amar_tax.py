"""Amar Tax: educational CrewAI tax-readiness advisor using the assignment DB."""
import argparse
import json
import logging
import os
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal
from urllib.request import urlopen

from pydantic import BaseModel, ConfigDict, Field, ValidationError

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger('amar_tax')


class Profile(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    age: int
    gender: str
    profession: str
    income: Decimal
    investment: Decimal = Decimal(0)
    location: str
    has_tin: bool = False
    disabled: bool = False
    freedom_fighter: bool = False
    independent_filing: bool = True
    claims_required: bool = False
    income_sources: list[str] = Field(default_factory=list)
    location_type: Literal['dhaka_chattogram_city', 'other_city_corporation', 'rest_of_country'] | None = None


class Classification(BaseModel):
    category: str
    threshold: int
    minimum_tax: int
    filing_mandatory: bool | None
    independent_filing_allowed: bool
    invalid_input: bool
    warnings: list[str]


class Calculation(BaseModel):
    total_income: Decimal
    gross_tax: Decimal | None
    allowable_investment: Decimal | None
    investment_rebate: Decimal | None
    net_tax: Decimal | None


class Checklist(BaseModel):
    documents: list[str]
    notes: list[str]


class Review(BaseModel):
    status: Literal['Passed', 'Flagged']
    findings: list[str]


def load_db(remote_url=None):
    """An optional remote mirror must match the assignment's local DB exactly."""
    local = json.loads((ROOT / 'tax_db.json').read_text(encoding='utf-8'))
    if remote_url:
        try:
            with urlopen(remote_url, timeout=5) as response:
                remote = json.load(response)
            if remote != local:
                raise ValueError('Remote rules differ from the assignment database')
            LOG.info('Remote mirror verified against local DB')
            return remote
        except Exception as exc:
            LOG.warning('Remote tax DB failed (%s); falling back to Local DB.', exc)
    else:
        LOG.info('Using Local DB (assignment source of truth).')
    return local


def normalize(text):
    return ' '.join(text.lower().replace('_', ' ').replace('-', ' ').split())


def location_key(p):
    if p.location_type:
        return p.location_type
    place = normalize(p.location)
    if place in {'dhaka', 'chattogram', 'chittagong', 'dhaka city', 'chattogram city',
                 'dhaka north', 'dhaka south', 'dhaka north city corporation',
                 'dhaka south city corporation', 'chattogram city corporation'}:
        return 'dhaka_chattogram_city'
    cities = {'rangpur', 'rajshahi', 'khulna', 'barishal', 'barisal', 'sylhet',
              'gazipur', 'narayanganj', 'cumilla', 'comilla', 'mymensingh'}
    if place in cities or 'city corporation' in place:
        return 'other_city_corporation'
    return 'rest_of_country'


def classify(p, db):
    warnings = []
    invalid = p.age < 0 or p.age > 120 or p.income < 0 or p.investment < 0
    if p.age < 0 or p.age > 120:
        warnings.append('Invalid age: enter an age from 0 to 120.')
    if p.income < 0:
        warnings.append('Invalid input: income cannot be negative.')
    if p.investment < 0:
        warnings.append('Invalid input: investment cannot be negative.')
    if p.age < 18 and p.independent_filing:
        warnings.append('Minor cannot file independently.')
    if p.investment > p.income and p.income >= 0:
        warnings.append('Investment exceeds income, please verify.')
    if p.freedom_fighter:
        key = 'freedom_fighter'
    elif p.disabled:
        key = 'disabled'
    elif p.age >= 65:
        key = 'senior_65_plus'
    elif normalize(p.gender) in {'female', 'woman', 'f'}:
        key = 'female'
    else:
        key = 'general'
    names = {'freedom_fighter': 'Freedom Fighter', 'disabled': 'Disabled',
             'senior_65_plus': 'Senior 65+', 'female': 'Female', 'general': 'General'}
    threshold = db['thresholds'][key]
    mandatory = None if invalid else p.income > threshold
    if mandatory is False and p.claims_required:
        warnings.append('Filing is not mandatory under the simulated income rule; minimum tax does not apply at or below the threshold.')
    elif mandatory is False:
        warnings.append('Income is at or below the tax-free threshold; filing is not mandatory and minimum tax does not apply.')
    return Classification(category=names[key], threshold=threshold,
                          minimum_tax=db['minimum_tax'][location_key(p)],
                          filing_mandatory=mandatory, independent_filing_allowed=p.age >= 18,
                          invalid_input=invalid, warnings=warnings)


def money(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def calculate(p, c, db):
    if c.invalid_input or p.investment > p.income:
        return Calculation(total_income=p.income, gross_tax=None, allowable_investment=None,
                           investment_rebate=None, net_tax=None)
    remaining = max(Decimal(0), p.income - c.threshold)
    gross = Decimal(0)
    for slab in db['slabs_after_threshold']:
        if remaining <= 0:
            break
        portion = remaining if slab['limit'] is None else min(remaining, Decimal(slab['limit']))
        gross += portion * Decimal(str(slab['rate']))
        remaining -= portion
    rules = db['investment_rebate']
    allowable = min(p.investment, p.income * Decimal(str(rules['max_investment_percent_of_income'])))
    rebate = allowable * Decimal(str(rules['rate']))
    net = max(gross - rebate, Decimal(c.minimum_tax)) if p.income > c.threshold else Decimal(0)
    return Calculation(total_income=p.income, gross_tax=money(gross),
                       allowable_investment=money(allowable), investment_rebate=money(rebate),
                       net_tax=money(net))


def organize(p, db):
    rules = db['required_docs']
    docs = ([] if p.has_tin else ['TIN Registration']) + rules['common'][:]
    aliases = {'salary': 'salaried', 'salaried': 'salaried', 'employee': 'salaried',
               'software engineer': 'salaried', 'engineer': 'salaried', 'teacher': 'salaried',
               'business': 'business', 'business owner': 'business', 'self employed': 'business',
               'freelancer': 'freelancer', 'freelancing': 'freelancer', 'freelance': 'freelancer',
               'landlord': 'landlord', 'rent': 'landlord', 'rental': 'landlord',
               'investor': 'investor', 'investment': 'investor'}
    notes = []
    categories = []
    for source in [p.profession, *p.income_sources]:
        key = aliases.get(normalize(source))
        if key:
            categories.append(key)
        else:
            notes.append(f'Unrecognized profession/source: {source}; general checklist applies.')
    if p.investment > 0:
        categories.append('investor')
    for category in dict.fromkeys(categories):
        docs.extend(rules[category])
    if not p.has_tin:
        notes.append('Register for TIN before obtaining the TIN Certificate.')
    return Checklist(documents=list(dict.fromkeys(docs)), notes=notes)


def review(p, db, c, tax, docs):
    expected_c = classify(p, db)
    expected_tax = calculate(p, expected_c, db)
    expected_docs = organize(p, db)
    findings = expected_c.warnings[:]
    # A below-threshold advisory is informational; a contradictory claim is flagged.
    flagged = (expected_c.invalid_input or (p.age < 18 and p.independent_filing)
               or p.investment > p.income or (p.claims_required and expected_c.filing_mandatory is False))
    for name, actual, expected in [('Classifier', c, expected_c), ('Calculator', tax, expected_tax),
                                    ('Organizer', docs, expected_docs)]:
        if actual != expected:
            flagged = True
            findings.append(f'{name} output differs from the local DB verification.')
    return Review(status='Flagged' if flagged else 'Passed', findings=findings)


def offline_run(p, db):
    c = classify(p, db)
    tax = calculate(p, c, db)
    docs = organize(p, db)
    return c, tax, docs, review(p, db, c, tax, docs)


def crew_run(p, db, model):
    from crewai import Agent, Crew, LLM, Process, Task
    from crewai.tools import tool

    # Bind the tools to the original validated profile and authoritative database.
    @tool('lookup_tax_db')
    def lookup_tax_db() -> str:
        """Classify the submitted taxpayer using the local assignment database."""
        return classify(p, db).model_dump_json()

    @tool('calculate_slab_tax')
    def calculate_slab_tax(classifier_json: str) -> str:
        """Calculate tax using the classifier context supplied as a JSON string."""
        c = Classification.model_validate_json(classifier_json)
        if c != classify(p, db):
            raise ValueError('Classifier context inconsistent with DB; verify first.')
        return calculate(p, c, db).model_dump_json()

    @tool('lookup_required_documents')
    def lookup_required_documents() -> str:
        """Return the applicable document checklist for all income sources."""
        return organize(p, db).model_dump_json()

    @tool('audit_tax_report')
    def audit_tax_report(classifier_json: str, calculator_json: str, checklist_json: str) -> str:
        """Cross-check the three actual previous task outputs against the local DB."""
        return review(p, db, Classification.model_validate_json(classifier_json),
                      Calculation.model_validate_json(calculator_json),
                      Checklist.model_validate_json(checklist_json)).model_dump_json()

    llm = LLM(model=model, temperature=0)
    def make_agent(role, goal, backstory, tools):
        return Agent(role=role, goal=goal, backstory=backstory, tools=tools,
                     llm=llm, verbose=True, allow_delegation=False, max_iter=8)

    classifier = make_agent('Senior Taxpayer Classification Officer',
        'Determine category, filing obligation, threshold, minimum tax and input warnings.',
        'You are a careful officer trained to apply only the simulated assignment rules.', [lookup_tax_db])
    accountant = make_agent('Chartered Tax Accountant',
        'Calculate progressive tax and rebate without inventing rates or changing context.',
        'You specialize in accurate slab calculations and always verify figures with tools.', [calculate_slab_tax])
    organizer = make_agent('Return Filing Documentation Officer',
        'Build the precise checklist for every income source, with TIN registration first if needed.',
        'You help taxpayers assemble complete filing records and avoid missing paperwork.', [lookup_required_documents])
    reviewer = make_agent('Compliance & Audit Reviewer',
        'Independently audit the preceding outputs and flag discrepancies and invalid inputs.',
        'You are a meticulous reviewer who checks source data and never approves unsupported results.', [audit_tax_report])

    common = 'Use only the bound assignment DB tools. Return the tool result exactly, with no invented values. '
    t1 = Task(description=common + 'Classify this profile: {profile_json}. Call lookup_tax_db.',
              expected_output='A Classification object containing category, threshold, location minimum and warnings.',
              agent=classifier, output_pydantic=Classification)
    t2 = Task(description=common + 'Call calculate_slab_tax with the complete classifier context as classifier_json. '
              'Retain null tax values for invalid financial inputs.',
              expected_output='A Calculation object with all monetary values from the tool.',
              agent=accountant, context=[t1], output_pydantic=Calculation)
    t3 = Task(description=common + 'Read the classification and calculation context and call lookup_required_documents. '
              'Keep the exact ordered document list and notes.',
              expected_output='A Checklist object with documents and notes.',
              agent=organizer, context=[t1, t2], output_pydantic=Checklist)
    t4 = Task(description=common + 'Call audit_tax_report with the three full previous context objects as JSON strings. '
              'Report Passed or Flagged and retain every finding.',
              expected_output='A Review object with status and findings.',
              agent=reviewer, context=[t1, t2, t3], output_pydantic=Review)
    crew = Crew(agents=[classifier, accountant, organizer, reviewer], tasks=[t1, t2, t3, t4],
                process=Process.sequential, verbose=True)
    crew.kickoff(inputs={'profile_json': p.model_dump_json()})
    results = []
    for task, schema in zip([t1, t2, t3, t4], [Classification, Calculation, Checklist, Review]):
        if task.output is None or task.output.pydantic is None:
            raise RuntimeError(f'Missing structured output from {task.agent.role}')
        results.append(schema.model_validate(task.output.pydantic.model_dump()))
    c, tax, docs, agent_review = results
    # The LLM must never be able to override the deterministic compliance check.
    verified = review(p, db, c, tax, docs)
    final = verified.model_copy(deep=True)
    if agent_review != verified:
        final.status = 'Flagged'
        final.findings.append('Reviewer output differs from independent verification.')
    safe_c, safe_tax, safe_docs, _ = offline_run(p, db)
    return safe_c, safe_tax, safe_docs, final


def fmt(value):
    if value is None:
        return 'Not calculated (verify input)'
    d = Decimal(value)
    return f'{d:,.0f} BDT' if d == d.to_integral_value() else f'{d:,.2f} BDT'


def render_report(p, db, c, tax, docs, r, mode):
    status = '✅ Passed' if r.status == 'Passed' else '⚠️ Flagged'
    obligation = {True: 'Mandatory', False: 'Not mandatory', None: 'Undetermined'}[c.filing_mandatory]
    minimum = fmt(c.minimum_tax) + (' (not applicable)' if c.filing_mandatory is False else '')
    rows = [('Execution Mode', mode), ('Tax Year', db['tax_year']), ('Simulated Filing Deadline', db['filing_deadline']),
            ('Taxpayer Category', c.category), ('Filing Requirement', obligation),
            ('Independent Filing', 'Allowed' if c.independent_filing_allowed else 'Not allowed'),
            ('Total Income', fmt(tax.total_income)), ('Tax-free Threshold', fmt(c.threshold)),
            ('Gross Tax (Slab-based)', fmt(tax.gross_tax)), ('Allowable Investment', fmt(tax.allowable_investment)),
            (f"Investment Rebate ({float(db['investment_rebate']['rate']) * 100:g}%)", fmt(tax.investment_rebate)), ('Minimum Tax (Location)', minimum),
            ('Net Payable Tax', fmt(tax.net_tax)), ('Documents Needed', ', '.join(docs.documents)),
            ('Checklist Notes', '; '.join(docs.notes) or 'None'), ('Compliance Status', status),
            ('Warnings / Findings', '; '.join(r.findings) or 'None')]
    lines = ['# Amar Tax — Tax Readiness Report', '', '| Field | Result |', '|---|---|']
    for field, value in rows:
        value = str(value).replace('|', r'\|').replace('\n', ' ')
        lines.append(f'| {field} | {value} |')
    bn_filing = {True: 'এই সিমুলেটেড নিয়মে রিটার্ন দাখিল বাধ্যতামূলক।', False: 'এই সিমুলেটেড নিয়মে রিটার্ন দাখিল বাধ্যতামূলক নয়।',
                 None: 'তথ্য যাচাই না করা পর্যন্ত রিটার্ন দাখিলের বাধ্যবাধকতা নির্ধারণ করা যাচ্ছে না।'}[c.filing_mandatory]
    bn_tax = ('প্রদেয় কর নির্ধারণ করা হয়নি; তথ্য যাচাই করুন।' if tax.net_tax is None else
              f'আপনার প্রদেয় কর {fmt(tax.net_tax).replace(" BDT", "")} টাকা।')
    bn_status = 'তথ্যে অসংগতি রয়েছে; জমা দেওয়ার আগে যাচাই করুন।' if r.status == 'Flagged' else 'নির্ধারিত নিয়ম অনুযায়ী তথ্য যাচাই সম্পন্ন হয়েছে।'
    bn_docs = 'প্রথমে টিআইএন নিবন্ধন করুন এবং প্রয়োজনীয় নথি সংগ্রহ করুন।' if not p.has_tin else 'তালিকাভুক্ত প্রয়োজনীয় নথি প্রস্তুত রাখুন।'
    lines += ['', '## বাংলা সারসংক্ষেপ', '', bn_filing + '  ', bn_tax + '  ', bn_docs + '  ', bn_status,
              '', '*Educational simulation only; not official NBR tax advice.*', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--case', choices=['1', '2', '3', '4', '5', '6'])
    group.add_argument('--profile', type=Path, help='Path to a JSON profile')
    parser.add_argument('--offline', action='store_true', help='Run the deterministic engine without CrewAI/LLM')
    parser.add_argument('--remote-url', help='Optional exact mirror of local tax_db.json')
    parser.add_argument('--model', default=os.getenv('AMAR_TAX_MODEL', 'openai/gpt-4o-mini'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    try:
        path = ROOT / 'profiles' / f'case{args.case}.json' if args.case else args.profile
        p = Profile.model_validate_json(path.read_text(encoding='utf-8'))
        db = load_db(args.remote_url)
    except (OSError, ValueError, ValidationError) as exc:
        LOG.error('Invalid input or DB: %s', exc)
        print('⚠️ Flagged: Invalid profile or database; correct the input and retry.')
        return 2
    if args.offline:
        results = offline_run(p, db)
        mode = 'Offline deterministic engine (no AI agents executed)'
    else:
        try:
            results = crew_run(p, db, args.model)
            mode = 'CrewAI sequential agents + deterministic validation'
        except Exception as exc:
            LOG.warning('CrewAI/LLM execution failed (%s); using offline deterministic fallback.', type(exc).__name__)
            c, tax, docs, r = offline_run(p, db)
            r.status = 'Flagged'
            r.findings.append('CrewAI execution unavailable; AI review was not completed.')
            results = c, tax, docs, r
            mode = 'Offline fallback after CrewAI failure (no completed AI review)'
    report = render_report(p, db, *results, mode)
    print(report)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
