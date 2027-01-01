# Understand JobScope from the ground up

## 1. What happens when you click Analyze?
```
Browser (HTML + JS)
    | POST /api/analyze   (JSON: posting, profile, use_ai)
    v
main.py (FastAPI validates the input)
    |-- analyzer.py (extracts explicit dates, duration, documents, skills)
    |-- ai_analyzer.py (optional OpenAI request; validates evidence)
    v
JSON response
    |
Browser renders each finding and displays the source quote
    |
You review and save → POST /api/jobs → db.py → SQLite
```

An API is the boundary between the browser and Python. `GET` reads data; `POST` creates data or runs an analysis; `PATCH` edits part of a record; `DELETE` removes it. JSON uses key/value objects (Python dictionaries) and lists.

## 2. Start here, not with all of the code
Open `analyzer.py` and find `analyze_rules`. Read the function slowly. It breaks a large text into lines, passes them to smaller functions, and collects results in one dictionary. That is the same idea as your first Python program with a job dictionary.

Try this in a separate file named `practice.py`:
```python
from analyzer import analyze_rules
posting = "Company: Example\nDuration: 4 months\nApply by January 20, 2027."
result = analyze_rules(posting, {"months": 4})
print(result["deadline"])
print(result["work_term"])
```
Run it with `.\.venv\Scripts\python.exe practice.py`. Explain why the brackets access the dictionary values.

## 3. Python concepts in this project
- **Variables and data types:** numbers, strings, booleans and `None` (unknown).
- **Lists and dictionaries:** group many job records, each with named fields.
- **Loops:** check each posting line and each skill.
- **Functions:** `extract_deadline` takes lines and returns useful structured data.
- **Regular expressions:** patterns like `20\d{2}` identify four-digit years; `\d{1,2}` means one or two digits.
- **Exceptions:** invalid dates and API failures are caught, not allowed to crash the app.
- **Classes:** Pydantic classes define input rules. FastAPI checks requests against those rules.

## 4. Databases
SQLite stores rows in a file, so jobs survive a server restart. In `db.py` look at the CREATE TABLE statement: each job gets a unique numeric `id`. Then read `create_job`, which inserts values with `?` placeholders. Placeholders keep text separate from SQL syntax.

Run the API documentation at /docs and try GET /api/jobs. Add a test job, change its status with PATCH, and read it again.

## 5. Testing
A test checks an expected result, just like the check-expect tests you used in functional programming. In tests/test_jobscope.py, read test_cutoff_previous_day, then change the fictional posting and write one new test. Run the suite. Try a failure on purpose and understand why it fails; restore the assertion.

## 6. Why the AI adapter is different
The model receives a job description and a JSON Schema, not the user's private profile. It returns categories, values and supporting quotations. The server checks that quotations really occur in the original posting. This can catch fabricated evidence, but it cannot prove an interpretation is correct. The rule parser remains available when there is no API key. Never describe an untested model request as a verified successful integration.

## 7. Measure real impact
Choose public postings you have not used to design the rules. Before running the tool, label deadline, term length and required document set manually.
Use a sheet with columns:
- case ID, source URL, reviewed date
- ground-truth cutoff, term min/max, documents
- predicted cutoff, term min/max, documents
- correct/incorrect per field, reason, missing or ambiguous evidence
- manual review seconds, assisted review seconds (include verification time)

Accuracy = correct field checks / total field checks.
Time saved = (manual average time - assisted average time) / manual average time.
Also record false "matches" or missed non-negotiable eligibility constraints; these are more consequential than a minor label typo.

Use at least 30 real postings and report the set, measurement protocol and limitations. Initial fictional cases do not prove how the app performs on real postings. Keep raw protected content and private links out of a public repository.

## 8. Git workflow (you can learn this after the app runs)
- Create a repository in the JobScope project root with `git init`.
- Use `git status` and inspect all untracked files. Never add the database, real resumes or keys.
- Stage only intended source files and documentation; commit with a meaningful message.
- Make a branch for your improvement, test it and merge it after review.
- Learn the basics at https://docs.github.com/en/get-started/using-github/hello-world.

## 9. Interview practice
Be able to answer these in your own words:
1. What problem did JobScope solve for you?
2. How does a browser request become a database record?
3. Why did you choose SQLite over a spreadsheet?
4. How does the preflight analyzer handle missing or conflicting deadlines?
5. Why validate AI output evidence and still require human review?
6. What happens when the API key is absent or invalid?
7. How do you measure accuracy without using your own development cases?
8. What is your next improvement, and how would you test it?

## 10. Your own next feature
Implement a filter that shows all required skills not in your profile. Read the existing list handling, then add a test, build the feature and document the change yourself. Later build a Chrome extension that captures selected public text. This is your opportunity to demonstrate your individual contribution.
