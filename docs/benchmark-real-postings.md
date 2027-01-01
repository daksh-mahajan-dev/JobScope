# JobScope real-posting benchmark (v1.13)

Evaluated December 30, 2026 (Toronto time).

## Results

| Metric | v1.12 baseline (17 postings) | v1.13 regression (same 17) | v1.13 holdout (6 additional) |
|---|---:|---:|---:|
| Deadline field | 11/17 | 17/17 | 6/6 |
| Work-term field | 9/17 | 17/17 | 6/6 |
| Required application-item names | 9/17 | 17/17 | 6/6 |
| Selected skill mentions found | 47/59 | 59/59 | 19/19 |
| Exact core fields combined | 29/51 (56.9%) | 51/51 | 18/18 |

v1.13: 23 publicly available employer postings, 5 employers, 10 repeated requests each (230 requests). Median local API processing time 8.99 ms; 95th percentile 14.49 ms. Timing used FastAPI TestClient, with the deterministic parser, not page retrieval, UI rendering, Gmail, or remote AI. Initial baseline 170 requests. All repeated responses were identical per posting.

Separate personal timing pilot (December 31, 2026): approximately 360 seconds manually versus 11 seconds using JobScope across four postings, approximately 97% less time. The developer reported all three field checks correct for each posting, including two unlisted deadlines. Single-person, sequential test with approximate aggregate timing; not a controlled user study. Live application tracking was verified for four submitted records and a separate saved record. No private records or email content are distributed.

## Method and limitations

- Compared extracted date, actual stated duration (or inferred approximate month count from explicit start/end dates), and set of application-item names against labels independently assigned from the retrieved employer posting text before running the API. Fields with no explicit value were labelled unknown; correct abstentions count in the core-field result.
- The document metric checks names, not every required/optional nuance. The skill metric checks recall of a selected list of explicit skills, not all skills, precision, or correct required/preferred classifications.
- 17 postings were used to diagnose and fix failures. Six additional postings, not used to tune the parser, were labelled and used for a small holdout test. Holdout is limited and shares employers/templates with regression data; results do not imply general 100% accuracy.
- Some sources returned only a navigation shell, so excluded. The test passed retrieved posting text to the analysis endpoint; it does not establish live URL-import or browser timing/accuracy.
- Source texts are not redistributed. Links point to public employer pages and may expire. For real applications, use the evidence and verify current deadlines and eligibility.

## Results by posting

| Posting | Set | Core fields correct | Selected skill mentions | Median API ms |
|---|---|---:|---:|---:|
| [Canadian Banking - Technology & Analysis Internship/Co-op - Summer 2027 Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-Canadian-Banking-Technology-%26-Analysis-InternshipCo-op-Summer-2027-ON/608957617/?ats=successfactors) | Regression | 3/3 | 4/4 | 7.67 |
| [Canadian Banking - UX/Product Design Internship/Co-op - Summer 2027 Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-Canadian-Banking-UXProduct-Design-InternshipCo-op-Summer-2027-ON/608959217) | Regression | 3/3 | 4/4 | 8.04 |
| [Velocity - GWO - Analyst Internship/Co-op (12-Month) - Fall 2027 Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-Velocity-GWO-Analyst-InternshipCo-op-%2812-Month%29-Fall-2027-ON/608919017) | Regression | 3/3 | 3/3 | 7.93 |
| [Wealth Management - Data Analytics Internship/Co-op - Summer 2027 Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-Wealth-Management-Data-Analytics-InternshipCo-op-Summer-2027-ON/608855217/?ats=successfactors) | Regression | 3/3 | 4/4 | 7.38 |
| [GBM - Trade Floor Technology Consultant Internship/Co-op - Summer 2027 (12-16 Months) Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-GBM-Trade-Floor-Technology-Consultant-InternshipCo-op-Summer-2027-%2812-16-Months%29-ON/605898017/?ats=successfactors) | Regression | 3/3 | 5/5 | 9.03 |
| [ASPIRE Commercial Banking - National Office - Summer 2027 Co-op / Internship (Toronto) Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-ASPIRE-Commercial-Banking-National-Office-Summer-2027-Co-op-Internship-%28Toronto%29-ON/608927417) | Regression | 3/3 | 4/4 | 8.21 |
| [Intern, Full Stack Software Engineer - Team Integrated Storefront - Summer 2027 at Capital One - CA](https://www.capitalonecareers.ca/en/job/toronto/intern-full-stack-software-engineer-team-integrated-storefront-summer-2027/1733/104607372528) | Regression | 3/3 | 4/4 | 13.10 |
| [Intern, Full Stack Software Engineer - Team Sprout - Summer 2027 at Capital One - CA](https://www.capitalonecareers.ca/en/job/toronto/intern-full-stack-software-engineer-team-sprout-summer-2027/1733/104607372400) | Regression | 3/3 | 3/3 | 14.00 |
| [Intern, Backend Software Engineer - Team BackToTheCRedit - Summer 2027 at Capital One - CA](https://www.capitalonecareers.ca/en/job/toronto/intern-backend-software-engineer-team-backtothecredit-summer-2027/1733/104607372480) | Regression | 3/3 | 4/4 | 14.15 |
| [Intern, Data Analytics Engineering - Summer 2027 at Capital One - CA](https://www.capitalonecareers.ca/en/job/toronto/intern-data-analytics-engineering-summer-2027/1733/104425971776) | Regression | 3/3 | 4/4 | 12.34 |
| [SAP iXp Intern - Data & Platform, Technical Support, Vancouver, Canada – SAP Careers](https://jobs.sap.com/en/jobs/744000165084789/sap-ixp-intern-data-platform-technical-support/) | Regression | 3/3 | 3/3 | 10.10 |
| [SAP iXp Intern - Planning and Analytics Specialist, Vancouver, Canada – SAP Careers](https://jobs.sap.com/en/jobs/744000167531500/sap-ixp-intern-planning-and-analytics-specialist/) | Regression | 3/3 | 3/3 | 11.11 |
| [SAP iXp Intern - Value Advisory - SUMMER 2027 , Toronto, Canada – SAP Careers](https://jobs.sap.com/en/jobs/744000162186260/sap-ixp-intern-value-advisory-summer-2027/) | Regression | 3/3 | 2/2 | 13.22 |
| [Software Development Engineer Intern, ROBOTICS - 2027 - Job ID: 10535280 – AtoZ Amazon](https://www.amazon.jobs/en/jobs/10535280/software-development-engineer-intern-robotics-2027) | Regression | 3/3 | 4/4 | 9.87 |
| [ML Systems Software Development Engineer Intern, Annapurna Labs - 2027 - Job ID: 10538066 – AtoZ Amazon](https://www.amazon.jobs/en/jobs/10538066/ml-systems-software-development-engineer-intern-annapurna-labs-2027) | Regression | 3/3 | 3/3 | 8.55 |
| [Hardware Development Engineer Intern/Co-Op, ROBOTICS - 2027 - Job ID: 10535282 – AtoZ Amazon](https://www.amazon.jobs/en/jobs/10535282/hardware-development-engineer-intern-co-op-robotics-2027) | Regression | 3/3 | 3/3 | 10.28 |
| [Stripe Careers – Software Engineer, Intern (Summer)](https://stripe.com/careers/listing/software-engineer-intern-summer/8130805) | Regression | 3/3 | 2/2 | 7.01 |
| [Canadian Banking - Strategy and Projects Internship/Co-op - Summer 2027 Job Details – Scotiabank](https://jobs.scotiabank.com/job/Toronto-Canadian-Banking-Strategy-and-Projects-InternshipCo-op-Summer-2027-ON/608954117) | Holdout | 3/3 | 1/1 | 6.44 |
| [Intern, Full Stack Software Engineer - Team Pickle - Summer 2027 at Capital One - CA](https://www.capitalonecareers.ca/job/toronto/intern-full-stack-software-engineer-team-pickle-summer-2027/1733/104607372352) | Holdout | 3/3 | 4/4 | 7.09 |
| [Intern, Backend Software Engineer - Team Customer Acquisitions App Experience - Summer 2027 at Capital One - CA](https://www.capitalonecareers.ca/job/toronto/intern-backend-software-engineer-team-customer-acquisitions-app-experience-summer-2027/1733/104607372448) | Holdout | 3/3 | 2/2 | 9.37 |
| [System Development Engineer Intern/Co-op, ROBOTICS - 2027 - Job ID: 10587087 – AtoZ Amazon](https://amazon.jobs/en/jobs/10587087/system-development-engineer-intern-co-op-robotics-2027) | Holdout | 3/3 | 4/4 | 6.04 |
| [2027 Applied Science Internship - Canada, PhD Student Science Recruiting - Job ID: 10564588 – AtoZ Amazon](https://www.amazon.jobs/en/jobs/10564588/2027-applied-science-internship-canada-phd-student-science-recruiting) | Holdout | 3/3 | 3/3 | 6.56 |
| [Software Development Engineer Intern/Co-Op, ROBOTICS - 2027 - Job ID: 10529525 – AtoZ Amazon](https://amazon.jobs/en/jobs/10529525/software-development-engineer-intern-co-op-robotics-2027) | Holdout | 3/3 | 5/5 | 7.69 |
