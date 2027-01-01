"""Repeatable local benchmark; fictional cases are not real-world validation."""
import json
import time
from pathlib import Path
from analyzer import analyze_rules
cases=json.loads((Path(__file__).parent/"samples"/"evaluation_cases.json").read_text())
correct=total=0
start=time.perf_counter()
for case in cases:
    result=analyze_rules(case["posting"])
    observed={"deadline":result["deadline"]["value"],"term":result["work_term"]["value"],
              "required_docs":sorted(d["name"] for d in result["documents"] if d["level"]=="required")}
    for key in observed:
        expected=sorted(case[key]) if key=="required_docs" else case[key]
        total+=1
        if observed[key]==expected: correct+=1
        else: print(f"Mismatch {case['id']} / {key}: expected {expected!r}, got {observed[key]!r}")
elapsed=time.perf_counter()-start
print(f"{len(cases)} fictional postings; {correct}/{total} exact field checks ({correct/total:.1%}).")
print(f"Local analyzer processing only: {elapsed*1000:.2f} ms in total ({elapsed*1000/len(cases):.2f} ms/posting).")
print("Not a study of real postings, AI accuracy or human time saved.")
