"""Phase 1 items 7, 3, 4, 1, 2: the deterministic fabricated-API check."""

import pytest
import requests

from agents.code_analyzer import analyze_code
from agents.fabricated_api_checker import check_fabricated_apis


def check(code):
    analysis = analyze_code(code)
    imports, calls = check_fabricated_apis(analysis.imports, analysis.calls)
    return (
        {r.module: r for r in imports},
        {r.call_name: r.verdict.value for r in calls},
    )


# --- item 7: variables are not modules ---

@pytest.mark.parametrize("code, call", [
    ("def f(string):\n    return string.lower()", "string.lower"),
    ("def f(config):\n    return config.get('a')", "config.get"),
    ("def f(data):\n    data.append(1)", "data.append"),
    ("import string\ndef f(string):\n    return string.lower()", "string.lower"),
    ("import json\ndef f():\n    json = {}\n    return json.items()", "json.items"),
    ("import json\nf = lambda json: json.items()", "json.items"),
    ("import json\ndef f(xs):\n    return [json.strip() for json in xs]", "json.strip"),
    ("import json\ndef f(xs):\n    for json in xs:\n        json.strip()", "json.strip"),
    ("import json\ndef f(p):\n    with open(p) as json:\n        json.readlines()", "json.readlines"),
    ("import json\ndef f():\n    try:\n        pass\n    except OSError as json:\n        json.with_traceback(None)", "json.with_traceback"),
    ("import json\ndef f(x):\n    match x:\n        case [json]:\n            json.strip()", "json.strip"),
    ("import json\ndef outer(json):\n    def inner():\n        return json.items()\n    return inner", "json.items"),
])
def test_variable_is_not_mistaken_for_a_module(code, call):
    _, calls = check(code)
    assert calls[call] == "unverified"


def test_import_is_still_checked_when_shadowed_only_elsewhere():
    _, calls = check(
        "import json\n"
        "def a(json):\n    return json.items()\n"
        "def b(x):\n    return json.make_magic(x)\n"
    )
    assert calls["json.make_magic"] == "fabricated"


def test_same_call_text_in_two_scopes_reports_the_fabrication():
    _, calls = check(
        "import json\n"
        "def a(json):\n    return json.items()\n"
        "def b():\n    return json.items()\n"
    )
    assert calls["json.items"] == "fabricated"


def test_class_attribute_does_not_shadow_inside_methods():
    _, calls = check(
        "import json\n"
        "class A:\n    json = {}\n    def f(self):\n        return json.make_magic()\n"
    )
    assert calls["json.make_magic"] == "fabricated"


def test_function_level_import_is_resolved():
    _, calls = check("def f():\n    import json\n    return json.make_magic()")
    assert calls["json.make_magic"] == "fabricated"


def test_user_module_is_not_confused_with_hallucheck_own_module():
    """`import config` in submitted code must not introspect HalluCheck's config.py."""
    _, calls = check("import config\nconfig.load_settings()")
    assert calls["config.load_settings"] == "unverified"


def test_method_on_call_result_is_not_a_module_call():
    _, calls = check("import json\nimport requests\ndef f(u):\n    return requests.get(u).json()")
    assert calls == {"requests.get": "real", "json": "unverified"}


# --- item 3: aliases ---

@pytest.mark.parametrize("code, call, verdict", [
    ("import numpy as np\nnp.make_magic()", "np.make_magic", "fabricated"),
    ("import numpy as np\nnp.array([1])", "np.array", "real"),
    ("import numpy as np\nnp.linalg.norm([1])", "np.linalg.norm", "real"),
    ("import numpy as np\nnp.linalg.make_magic()", "np.linalg.make_magic", "fabricated"),
    ("import os.path as p\np.join('a', 'b')", "p.join", "real"),
    ("import os.path as p\np.make_magic()", "p.make_magic", "fabricated"),
    ("import os.path\nos.getcwd()", "os.getcwd", "real"),
    ("import xml.etree.ElementTree as ET\nET.parse('a')", "ET.parse", "real"),
])
def test_aliases_and_submodules_are_resolved(code, call, verdict):
    _, calls = check(code)
    assert calls[call] == verdict


def test_fallback_import_is_real_if_either_target_has_it():
    _, calls = check(
        "try:\n    import tomllib as t\nexcept ImportError:\n    import json as t\nt.dumps({})"
    )
    assert calls["t.dumps"] == "real"


# --- item 4: from-imports ---

def test_fabricated_from_import_is_flagged_once():
    imports, calls = check("from requests import fetch_url\nfetch_url('x')")
    assert imports["requests"].verdict.value == "real"
    assert imports["requests.fetch_url"].verdict.value == "fabricated"
    # One root cause, one flag: the call is reported as already covered.
    assert calls["fetch_url"] == "unverified"


@pytest.mark.parametrize("code, call, verdict", [
    ("from requests import get\nget('x')", "get", "real"),
    ("from requests import get as g\ng('x')", "g", "real"),
    ("from datetime import datetime\ndatetime.now()", "datetime.now", "real"),
    ("from datetime import datetime\ndatetime.make_magic()", "datetime.make_magic", "fabricated"),
    ("from os import path\npath.join('a')", "path.join", "real"),
    ("from requests import get\ndef f(get):\n    return get('x')", "get", "unverified"),
])
def test_calls_through_from_imports(code, call, verdict):
    _, calls = check(code)
    assert calls[call] == verdict


def test_real_from_import_is_not_flagged():
    imports, _ = check("from collections import OrderedDict\nfrom xml.etree import ElementTree")
    assert {r.verdict.value for r in imports.values()} == {"real"}


def test_fabricated_submodule_is_flagged():
    imports, _ = check("import json.magic_tools")
    assert imports["json.magic_tools"].verdict.value == "fabricated"


def test_relative_and_star_imports_are_not_flagged():
    imports, calls = check("from . import sibling\nfrom .pkg import thing\nfrom os import *\nsibling.go()\nthing()")
    assert "fabricated" not in {r.verdict.value for r in imports.values()}
    assert calls == {"sibling.go": "unverified", "thing": "unverified"}


# --- item 1: standard library ---

def test_all_stdlib_modules_are_real_without_a_lookup(pypi):
    imports, _ = check("import tempfile, shutil, dataclasses, asyncio, hashlib")
    assert {r.source for r in imports.values()} == {"stdlib"}
    assert pypi.asked == []


# --- item 2: import name differs from PyPI name ---

@pytest.mark.parametrize("module, dist", [
    ("cv2", "opencv-python"), ("bs4", "beautifulsoup4"), ("serial", "pyserial"),
    ("Crypto", "pycryptodome"), ("jwt", "PyJWT"), ("docx", "python-docx"),
])
def test_import_name_is_mapped_to_pypi_name(module, dist, pypi, monkeypatch):
    monkeypatch.setattr("agents.fabricated_api_checker.is_installed", lambda m: False, raising=False)
    pypi[dist] = 200
    imports, _ = check(f"import {module}")
    assert imports[module].verdict.value == "real"
    assert pypi.asked == [dist]


def test_installed_package_is_real_without_a_lookup(pypi):
    imports, _ = check("import yaml")
    assert imports["yaml"].verdict.value == "real"
    assert pypi.asked == []


def test_stale_mapping_falls_back_to_the_import_name(pypi, monkeypatch):
    monkeypatch.setitem(__import__("agents.import_names").import_names.IMPORT_TO_PYPI, "oldpkg_zz", "gone-zz")
    pypi["oldpkg_zz"] = 200
    imports, _ = check("import oldpkg_zz")
    assert imports["oldpkg_zz"].verdict.value == "real"
    assert pypi.asked == ["gone-zz", "oldpkg_zz"]


def test_verified_names_win_over_pipreqs():
    from agents.import_names import IMPORT_TO_PYPI, VERIFIED, _load_pipreqs
    pipreqs = _load_pipreqs()
    assert len(VERIFIED) >= 25 and len(pipreqs) > 500
    assert pipreqs["ruamel"] != VERIFIED["ruamel"] == IMPORT_TO_PYPI["ruamel"]
    assert {"bs4", "dotenv", "dateutil", "jwt", "Crypto", "serial", "cv2", "yaml"} <= set(IMPORT_TO_PYPI)


def test_unmapped_404_is_fabricated_but_mentions_local_modules():
    imports, _ = check("import totally_fake_package_xyz123")
    result = imports["totally_fake_package_xyz123"]
    assert result.verdict.value == "fabricated"
    assert "local module" in result.reason


@pytest.mark.parametrize("outcome", [403, 429, 500, requests.Timeout(), requests.ConnectionError()])
def test_lookup_failure_is_unverified_never_fabricated(outcome, pypi):
    pypi["some_pkg_xyz"] = outcome
    imports, _ = check("import some_pkg_xyz")
    assert imports["some_pkg_xyz"].verdict.value == "unverified"
