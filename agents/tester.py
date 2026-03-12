from __future__ import annotations

import argparse
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Run generated pytest suite and output an ASPICE SWE.4 Markdown report.")
    p.add_argument(
        "--tests-dir",
        default=None,
        help="Path to tests directory. Auto-selected if omitted.",
    )
    return p

def run_pytest(run_dir: str) -> tuple[int, str, str]:
    """
    Run pytest natively. We dynamically add `uc3_a2a_pipeline/out` 
    to PYTHONPATH so the test files can import components.
    """
    junit_path = os.path.join(run_dir, "report.xml")

    # RESTORING THE SHIM logic that adapts design tests to actual components
    conftest_path = os.path.join(run_dir, "conftest.py")
    try:
        conftest_content = '''# Auto-generated compatibility shims for SWE.4 tests
import sys
import os
import importlib.abc
import importlib.util
import importlib.machinery

class FlexibleComponentsFinder(importlib.abc.MetaPathFinder):
    """
    A generalized import hook that solves casing mismatches automatically.
    If the LLM generates `import api_configuration` but the user
    file is `APIConfiguration.py` (PascalCase), this safely bridges them!
    """
    def find_spec(self, fullname, path, target=None):
        if "." not in fullname:
            # Derive project root from this conftest.py location
            # <repo>/tests/run_*/conftest.py -> go up twice to reach <repo>
            try:
                repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
                comp_dir = os.path.join(repo_root, "uc3_a2a_pipeline", "out")
            except Exception:
                comp_dir = None

            if comp_dir and os.path.isdir(comp_dir):
                target_normalized = fullname.replace("_", "").lower() + ".py"

                try:
                    for filename in os.listdir(comp_dir):
                        if filename.replace("_", "").lower() == target_normalized:
                            filepath = os.path.join(comp_dir, filename)
                            loader = importlib.machinery.SourceFileLoader(fullname, filepath)
                            return importlib.util.spec_from_file_location(fullname, filepath, loader=loader)
                except Exception:
                    pass
        return None

# Install the generic finder
sys.meta_path.insert(0, FlexibleComponentsFinder())

def pytest_configure(config):
    config.addinivalue_line(
        "markers", "requirement(id): mark test to run only on named environment"
    )
'''
        with open(conftest_path, "w", encoding="utf-8") as f:
            f.write(conftest_content)
    except Exception as e:
        print(f"Warning: could not write conftest.py: {e}")

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))

    # Calculate source locations and inject only existing ones
    components_dir = os.path.join(repo_root, "uc3_a2a_pipeline", "out")
    # Add run_dir to PYTHONPATH so sw4_test_utils is discoverable by pytest natively
    py_paths = [components_dir, run_dir, repo_root]
    
    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    combined = os.pathsep.join([p for p in py_paths if p and os.path.isdir(p)])
    env["PYTHONPATH"] = combined if not existing_pp else combined + os.pathsep + existing_pp

    # Run pytest on the ENTIRE DIRECTORY instead of just generated_tests.py
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        run_dir,  # <--- DIRECTORY TARGET HERE
        f"--junitxml={junit_path}",
    ]
    
    print(f"Running standard Pytest suite on directory {run_dir} ... {' '.join(cmd)}\n(PYTHONPATH={env['PYTHONPATH']})")
    proc = subprocess.run(cmd, cwd=run_dir, env=env, capture_output=True, text=True)
    return proc.returncode, junit_path, proc.stdout + "\n" + proc.stderr

def junit_to_markdown(junit_path: str, target_dir: str) -> str:
    import ast
    import os
    import json
    from collections import defaultdict
    ts = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    run_dir = target_dir

    total = passed = skipped = 0
    failed_bug = failed_test = 0

    # Parse requirements from ALL test files using AST for reliability
    def _extract_req_id_from_decorator(dec):
        try:
            # Looking for: pytest.mark.requirement("ID")
            if isinstance(dec, ast.Call):
                func = dec.func
                # func should be Attribute(Attribute(Name('pytest'), 'mark'), 'requirement')
                if isinstance(func, ast.Attribute) and func.attr == 'requirement':
                    val = func.value
                    if isinstance(val, ast.Attribute) and val.attr == 'mark' and isinstance(val.value, ast.Name) and val.value.id == 'pytest':
                        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                            return dec.args[0].value
        except Exception:
            pass
        return None

    req_map = {}
    if os.path.exists(target_dir):
        for filename in os.listdir(target_dir):
            if filename.startswith("test_") and filename.endswith(".py"):
                filepath = os.path.join(target_dir, filename)
                try:
                    with open(filepath, "r", encoding="utf-8") as f:
                        tree = ast.parse(f.read(), filename=filepath)
                    for node in tree.body:
                        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                            req_id = None
                            for dec in node.decorator_list:
                                req_id = _extract_req_id_from_decorator(dec)
                                if req_id:
                                    break
                            req_map[node.name] = req_id or "Unknown"
                except Exception:
                    # Fallback on failure to parse this file
                    continue

    grouped_results = defaultdict(list)
    details_sections = []
    
    pending_failures = []
    
    if os.path.exists(junit_path):
        tree = ET.parse(junit_path)
        root = tree.getroot()
        for case in root.iter("testcase"):
            total += 1
            name = case.attrib.get("name", "test")
            status = "Passed"
            notes = ""
            details = ""
            
            fail = case.find("failure")
            err = case.find("error")
            skip = case.find("skipped")
            
            if fail is not None or err is not None:
                node = fail if fail is not None else err
                msg = node.attrib.get("message", "")
                text = node.text or ""
                
                short_note = msg.splitlines()[0] if msg else "Error"
                notes = short_note[:100]
                details = f"**Message:** `{msg}`\n\n<details><summary>Traceback</summary>\n\n```python\n{text.strip()}\n```\n</details>"
                pending_failures.append({
                    "name": name,
                    "msg": msg,
                    "text": text,
                    "notes": notes,
                    "details": details
                })
            elif skip is not None:
                status = "Skipped"
                skipped += 1
                msg = skip.attrib.get("message", "")
                notes = msg[:100]
                details = f"**Reason:** {msg}"
                
                safe_notes = notes.replace('|', '/')
                base_func_name = name.split("[")[0] if "[" in name else name
                req_id = req_map.get(base_func_name, "Unknown")
                grouped_results[req_id].append(f"| {name} | {status} | `{safe_notes}` |")
            else:
                passed += 1
                base_func_name = name.split("[")[0] if "[" in name else name
                req_id = req_map.get(base_func_name, "Unknown")
                grouped_results[req_id].append(f"| {name} | {status} | - |")

        # LLM Categorization Step
        if pending_failures:
            print(f"\\nTester Agent evaluating {len(pending_failures)} failures...")
            payload = json.dumps([{"test_name": f["name"], "error": f["msg"], "traceback": f["text"]} for f in pending_failures], indent=2)
            prompt = f"""You are the automated Tester Agent.
A test suite just ran and {len(pending_failures)} tests failed.
Your job is to read the tracebacks and determine the root cause of each failure.

For each test, assign it to ONE of the following two categories:
1. "Failed (Test Error)": The test failed because the test code itself is flawed. Common signs include TypeError or AttributeError on a mocked/stub function, passing unexpected keyword arguments to monkeyspatched functions, invalid dummy data triggering Pydantic validation before the application logic runs, or bad assertions that contradict the design.
2. "Failed (Bug)": The test successfully completed its setup and ran the application code, but the application code failed the contract. Common signs include AssertionError where the actual output didn't match the expected design output, or native python exceptions (like dict manipulation errors, KeyErrors, or missing bounds validations) exploding deep inside the component files (not in the test files).

Analyze these failures:
{payload}

Return ONLY a valid JSON object mapping the exact test name to its category.
Example:
{{
  "test_addition_fails": "Failed (Bug)",
  "test_mocked_network_call": "Failed (Test Error)"
}}
"""
            import litellm
            import os
            import json
            try:
                response = litellm.completion(
                    model=os.getenv("DEFAULT_MODEL_ID", "gpt-4o"),
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"}
                )
                classifications = json.loads(response.choices[0].message.content)
            except Exception as e:
                print(f"Tester Agent categorization failed: {e}")
                classifications = {}

            for f in pending_failures:
                name = f["name"]
                status = classifications.get(name, "Failed (Bug)")
                if status == "Failed (Test Error)":
                    failed_test += 1
                else:
                    status = "Failed (Bug)"
                    failed_bug += 1
                
                safe_notes = f["notes"].replace('|', '/')
                base_func_name = name.split("[")[0] if "[" in name else name
                req_id = req_map.get(base_func_name, "Unknown")
                grouped_results[req_id].append(f"| {name} | {status} | `{safe_notes}` |")
                
                details_sections.append(
                    f"### {name} (Req: {req_id})\n\n- **Status**: {status}\n\n{f['details']}\n"
                )

    else:
        grouped_results["System"].append("| — | Failed | `JUnit report missing` |")
        failed_bug = 1
        total = 1

    rows_output = []
    for req_id in sorted(grouped_results.keys()):
        rows_output.append(f"### Requirement: {req_id}")
        rows_output.append("")
        rows_output.append("| Test Case | Status | Notes |")
        rows_output.append("|-----------|--------|-------|")
        rows_output.extend(grouped_results[req_id])
        rows_output.append("")

    header = """
# SWE.4 Unit Test Execution Results

**Run Session:** `{run}`
**Timestamp:** `{ts}`
**Tests Directory:** `{file}`

## Summary

| Total | Passed | Failed (Source Bug) | Failed (Test Error) | Skipped |
| {total} | {passed} | {failed_bug} | {failed_test} | {skipped} |

## Test Results

{rows_output}
---

## Failure Details

{details}
""".strip().format(
        run=os.path.basename(run_dir),
        ts=ts,
        file=os.path.basename(target_dir),
        total=total,
        passed=passed,
        failed_bug=failed_bug,
        failed_test=failed_test,
        skipped=skipped,
        rows_output="\n".join(rows_output),
        details="\n\n".join(details_sections) if details_sections else "All tests passed successfully.",
    )

    return header + "\n"

def main() -> None:
    args = build_parser().parse_args()
    if args.tests_dir:
        target_dir = os.path.abspath(args.tests_dir)
    else:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
        tests_root = os.path.join(repo_root, "tests")
        candidates: list[tuple[float, str]] = []
        if os.path.isdir(tests_root):
             # Find all "run_*" directories that contain at least one "test_*.py"
            for root, dirs, _ in os.walk(tests_root):
                if os.path.basename(root).startswith("run_"):
                    has_tests = any(f.startswith("test_") and f.endswith(".py") for f in os.listdir(root))
                    if has_tests:
                        try:
                            candidates.append((os.path.getmtime(root), root))
                        except OSError:
                            pass
        if not candidates:
            print("No test directories found under workspace/tests. Run the generator first.")
            sys.exit(2)
        target_dir = sorted(candidates, key=lambda x: x[0], reverse=True)[0][1]
        print(f"Auto-selected latest tests directory: {target_dir}")
    
    import litellm
    from dotenv import load_dotenv
    import json
    load_dotenv()
    litellm.drop_params = True
    
    code, junit_path, out = run_pytest(target_dir)
    md = junit_to_markdown(junit_path, target_dir)
    
    # Phase 6: Feedback Loop - Dump Test Errors if found, otherwise clean up
    import re
    from collections import defaultdict
    json_path = os.path.join(target_dir, "test_feedback.json")
    
    if "| Failed (Test Error) |" in md and " 0 |" not in [line.split("|")[4].strip() for line in md.splitlines() if "| Failed (Test Error) |" in line]:
        print(out)
        print("\n[Tester] Detected 'Failed (Test Error)' in JUnit report.")
        
        failed_tests = []
        current_test = None
        current_tb = []
        capture = False
        for line in md.splitlines():
            if line.startswith("### test_"):
                test_match = re.search(r"### (test_[^\s]+)", line)
                if test_match: current_test = test_match.group(1)
            elif line.startswith("- **Status**: Failed (Test Error)"):
                capture = True
            elif line.startswith("- **Status**: Failed (Bug)") or line.startswith("### "):
                if capture and current_test:
                    failed_tests.append({"name": current_test, "traceback": "\n".join(current_tb)})
                    current_tb = []
                capture = False
            elif capture:
                current_tb.append(line)
        if capture and current_test:
            failed_tests.append({"name": current_test, "traceback": "\n".join(current_tb)})

        if failed_tests:
            component_errors = defaultdict(list)
            for file in os.listdir(target_dir):
                if file.startswith("test_") and file.endswith(".py"):
                    comp_name = file[5:-3] # remove test_ and .py
                    with open(os.path.join(target_dir, file), "r") as f:
                        content = f.read()
                        for ft in failed_tests:
                            if ft["name"] == file or ft["name"] == file[:-3] or f"def {ft['name']}(" in content:
                                component_errors[comp_name].append(ft)
                                
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(component_errors, f, indent=2)
            print(f"[Tester] Wrote {len(failed_tests)} Test Errors to {json_path}")
    else:
        if os.path.exists(json_path):
            os.remove(json_path)
        print("\n[Tester] 0 Test Errors detected. Suite is clean of implementation flaws.")

    results_path = os.path.join(target_dir, "results.md")
    with open(results_path, "w", encoding="utf-8") as f:
        f.write(md)
        
    print(f"Results written to: {results_path}")
    sys.exit(code)

if __name__ == "__main__":
    main()