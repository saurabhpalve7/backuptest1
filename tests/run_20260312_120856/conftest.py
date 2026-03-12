# Auto-generated compatibility shims for SWE.4 tests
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
