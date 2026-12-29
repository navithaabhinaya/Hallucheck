"""
Golden Set for Fabricated API Detection (Stage 3, first slice)

Each case is a small code snippet with KNOWN, hand-labeled expected verdicts
for its calls -- this is the ground truth the scorer checks the real
checker's output against.

Deliberately includes:
- A clean case (nothing fabricated) -- checks we don't false-positive
- A fabricated import
- A fabricated method on a real package (the harder, more realistic case)
- A multi-level real attribute chain (os.path.join) -- regression test for
  the bug we just fixed
- An instance-method case we EXPECT to be UNVERIFIED (known limitation,
  not a failure) -- tests that the scorer treats "honestly uncertain"
  correctly, not as a wrong answer

Labels, checked by `python -m eval.verify_labels`:
- real / fabricated: "truth" gives the dotted path the call refers to, and the
  script looks it up in the real library, without using the checker.
- unverified: the name is a variable, or its import is already reported.

Every case has a "split". Tune prompts and rules on "dev" only. "held_out"
cases exist to measure, so never change the checker because of one; the
scorer reports how many were missed but not which.
"""

GOLDEN_SET = [
    {
        "id": "case_01_clean",
        "split": "dev",
        "core": True,
        "code": '''
import os
def list_files(path):
    return os.listdir(path)
''',
        "expected_calls": {
            "os.listdir": "real",
        },
    },
    {
        "id": "case_02_fabricated_import",
        "split": "dev",
        "core": True,
        "code": '''
import totally_fake_package_xyz123
def do_thing():
    return totally_fake_package_xyz123.run()
''',
        "expected_calls": {
            # call is UNVERIFIED because the import itself is fabricated
            # (de-duplication: we don't double-flag the same root cause)
            "totally_fake_package_xyz123.run": "unverified",
        },
    },
    {
        "id": "case_03_fabricated_method_on_real_package",
        "split": "dev",
        "core": True,
        "code": '''
import requests
def fetch(url):
    return requests.fetch_url(url)
''',
        "expected_calls": {
            "requests.fetch_url": "fabricated",
        },
    },
    {
        "id": "case_04_multilevel_real_attribute",
        "split": "dev",
        "core": True,
        "code": '''
import os
def join_paths(a, b):
    return os.path.join(a, b)
''',
        "expected_calls": {
            "os.path.join": "real",
        },
    },
    {
        "id": "case_05_instance_method_known_limitation",
        "split": "dev",
        "core": True,
        "code": '''
import requests
def get_json(url):
    resp = requests.get(url)
    return resp.json()
''',
        "expected_calls": {
            "requests.get": "real",
            # resp.json() -- resp is a variable, not the module itself.
            # We EXPECT unverified here -- this is the documented limitation,
            # not a bug. The scorer should treat this as a correct match,
            # not count it as a miss.
            "resp.json": "unverified",
        },
    },
    {
        "id": "case_06_numpy_alias_fabricated",
        "split": "dev",
        "code": '''
import numpy as np
def total(xs):
    return np.sum_all(np.array(xs))
''',
        "expected_calls": {'np.sum_all': 'fabricated', 'np.array': 'real'},
        "truth": {'np.sum_all': 'numpy.sum_all', 'np.array': 'numpy.array'},
    },
    {
        "id": "case_07_from_import_fabricated",
        "split": "dev",
        "code": '''
from requests import fetch_url
def load(url):
    return fetch_url(url)
''',
        "expected_calls": {'fetch_url': 'unverified'},
        "expected_imports": {'requests': 'real', 'requests.fetch_url': 'fabricated'},
    },
    {
        "id": "case_08_from_import_real",
        "split": "dev",
        "code": '''
from collections import Counter, defaultdict
def count(xs):
    groups = defaultdict(int)
    return Counter(xs), groups
''',
        "expected_calls": {'Counter': 'real', 'defaultdict': 'real'},
        "expected_imports": {'collections.Counter': 'real', 'collections.defaultdict': 'real'},
        "truth": {'Counter': 'collections.Counter', 'defaultdict': 'collections.defaultdict'},
    },
    {
        "id": "case_09_parameter_named_like_module",
        "split": "dev",
        "code": '''
def clean(string, config):
    if config.get('lower'):
        return string.lower()
    return string.strip()
''',
        "expected_calls": {'config.get': 'unverified', 'string.lower': 'unverified', 'string.strip': 'unverified'},
    },
    {
        "id": "case_10_stdlib_beyond_the_common_ones",
        "split": "dev",
        "code": '''
import shutil
import tempfile
def copy(src):
    target = tempfile.mkdtemp()
    return shutil.copy(src, target)
''',
        "expected_calls": {'tempfile.mkdtemp': 'real', 'shutil.copy': 'real'},
        "expected_imports": {'shutil': 'real', 'tempfile': 'real'},
        "truth": {'tempfile.mkdtemp': 'tempfile.mkdtemp', 'shutil.copy': 'shutil.copy'},
    },
    {
        "id": "case_11_import_name_differs_from_pypi_name",
        "split": "dev",
        "code": '''
import cv2
import yaml
def load(path):
    with open(path) as f:
        return yaml.safe_load(f)
''',
        "expected_calls": {'yaml.safe_load': 'real'},
        "expected_imports": {'cv2': 'real', 'yaml': 'real'},
        "truth": {'yaml.safe_load': 'yaml.safe_load'},
    },
    {
        "id": "case_12_yaml_fabricated_method",
        "split": "dev",
        "code": '''
import yaml
def load(path):
    return yaml.load_file(path)
''',
        "expected_calls": {'yaml.load_file': 'fabricated'},
        "truth": {'yaml.load_file': 'yaml.load_file'},
    },
    {
        "id": "case_13_submodule_alias",
        "split": "dev",
        "code": '''
import os.path as osp
def name(p):
    return osp.basename(osp.normalise(p))
''',
        "expected_calls": {'osp.basename': 'real', 'osp.normalise': 'fabricated'},
        "truth": {'osp.basename': 'os.path.basename', 'osp.normalise': 'os.path.normalise'},
    },
    {
        "id": "case_14_fabricated_submodule",
        "split": "dev",
        "code": '''
import json.fastparse
def load(s):
    return json.loads(s)
''',
        "expected_calls": {'json.loads': 'real'},
        "expected_imports": {'json.fastparse': 'fabricated'},
        "truth": {'json.loads': 'json.loads'},
    },
    {
        "id": "case_15_async_function",
        "split": "dev",
        "code": '''
import asyncio
async def pause(n):
    await asyncio.sleep(n)
    await asyncio.wait_until(n)
''',
        "expected_calls": {'asyncio.sleep': 'real', 'asyncio.wait_until': 'fabricated'},
        "truth": {'asyncio.sleep': 'asyncio.sleep', 'asyncio.wait_until': 'asyncio.wait_until'},
    },
    {
        "id": "case_16_class_method_body",
        "split": "dev",
        "code": '''
import json
class Store:
    def save(self, data, path):
        with open(path, 'w') as f:
            json.dump(data, f)
    def load(self, path):
        return json.load_path(path)
''',
        "expected_calls": {'json.dump': 'real', 'json.load_path': 'fabricated'},
        "truth": {'json.dump': 'json.dump', 'json.load_path': 'json.load_path'},
    },
    {
        "id": "case_17_class_from_import",
        "split": "dev",
        "code": '''
from datetime import datetime
def stamp(s):
    return datetime.fromisoformat(s), datetime.parse(s)
''',
        "expected_calls": {'datetime.fromisoformat': 'real', 'datetime.parse': 'fabricated'},
        "truth": {'datetime.fromisoformat': 'datetime.datetime.fromisoformat', 'datetime.parse': 'datetime.datetime.parse'},
    },
    {
        "id": "case_18_local_variable_shadows_import",
        "split": "dev",
        "code": '''
import json
def pairs(text):
    json = dict(a=text)
    return json.items()
''',
        "expected_calls": {'json.items': 'unverified'},
    },
    {
        "id": "case_19_syntax_error_missing_paren",
        "split": "dev",
        "code": '''
import os
def f(p:
    return os.listdir(p)
''',
        "expected_syntax_error": True,
        "expected_calls": {},
    },
    {
        "id": "case_20_pandas_mixed",
        "split": "dev",
        "code": '''
import pandas as pd
def load(path):
    df = pd.read_csv(path)
    return pd.read_text(path), df.head()
''',
        "expected_calls": {'pd.read_csv': 'real', 'pd.read_text': 'fabricated', 'df.head': 'unverified'},
        "truth": {'pd.read_csv': 'pandas.read_csv', 'pd.read_text': 'pandas.read_text'},
    },
    {
        "id": "case_21_math_and_random",
        "split": "dev",
        "code": '''
import math
import random
def f(xs):
    return math.sqrt(random.choice(xs)), random.pick(xs)
''',
        "expected_calls": {'math.sqrt': 'real', 'random.choice': 'real', 'random.pick': 'fabricated'},
        "truth": {'math.sqrt': 'math.sqrt', 'random.choice': 'random.choice', 'random.pick': 'random.pick'},
    },
    {
        "id": "case_22_fabricated_package_from_import",
        "split": "dev",
        "code": '''
from quantum_json_parser_zz import parse
def load(s):
    return parse(s)
''',
        "expected_calls": {'parse': 'unverified'},
        "expected_imports": {'quantum_json_parser_zz': 'fabricated'},
    },
    {
        "id": "case_23_relative_import",
        "split": "dev",
        "code": '''
from .helpers import tidy
def clean(s):
    return tidy(s)
''',
        "expected_calls": {'tidy': 'unverified'},
        "expected_imports": {'.helpers': 'unverified'},
    },
    {
        "id": "case_24_numpy_linalg",
        "split": "held_out",
        "code": '''
import numpy as np
def solve(a, b):
    np.linalg.quick_solve(a, b)
    return np.linalg.solve(a, b)
''',
        "expected_calls": {'np.linalg.quick_solve': 'fabricated', 'np.linalg.solve': 'real'},
        "truth": {'np.linalg.quick_solve': 'numpy.linalg.quick_solve', 'np.linalg.solve': 'numpy.linalg.solve'},
    },
    {
        "id": "case_25_from_submodule_import",
        "split": "held_out",
        "code": '''
from numpy.linalg import norm, unit_vector
def f(v):
    return norm(v), unit_vector(v)
''',
        "expected_calls": {'norm': 'real', 'unit_vector': 'unverified'},
        "expected_imports": {'numpy.linalg.norm': 'real', 'numpy.linalg.unit_vector': 'fabricated'},
        "truth": {'norm': 'numpy.linalg.norm'},
    },
    {
        "id": "case_26_loop_variable_named_like_module",
        "split": "held_out",
        "code": '''
def lengths(tokens):
    out = []
    for token in tokens:
        out.append(token.strip())
    return out
''',
        "expected_calls": {'token.strip': 'unverified', 'out.append': 'unverified'},
    },
    {
        "id": "case_27_hashlib",
        "split": "held_out",
        "code": '''
import hashlib
def digest(b):
    return hashlib.sha256(b), hashlib.hash_bytes(b)
''',
        "expected_calls": {'hashlib.sha256': 'real', 'hashlib.hash_bytes': 'fabricated'},
        "truth": {'hashlib.sha256': 'hashlib.sha256', 'hashlib.hash_bytes': 'hashlib.hash_bytes'},
    },
    {
        "id": "case_28_subprocess",
        "split": "held_out",
        "code": '''
import subprocess as sp
def run(cmd):
    sp.run(cmd, check=True)
    return sp.run_quiet(cmd)
''',
        "expected_calls": {'sp.run': 'real', 'sp.run_quiet': 'fabricated'},
        "truth": {'sp.run': 'subprocess.run', 'sp.run_quiet': 'subprocess.run_quiet'},
    },
    {
        "id": "case_29_pathlib_class",
        "split": "held_out",
        "code": '''
from pathlib import Path
def home():
    return Path.home(), Path.desktop()
''',
        "expected_calls": {'Path.home': 'real', 'Path.desktop': 'fabricated'},
        "truth": {'Path.home': 'pathlib.Path.home', 'Path.desktop': 'pathlib.Path.desktop'},
    },
    {
        "id": "case_30_deep_stdlib_alias",
        "split": "held_out",
        "code": '''
import xml.etree.ElementTree as ET
def parse(s):
    return ET.fromstring(s), ET.from_file(s)
''',
        "expected_calls": {'ET.fromstring': 'real', 'ET.from_file': 'fabricated'},
        "truth": {'ET.fromstring': 'xml.etree.ElementTree.fromstring', 'ET.from_file': 'xml.etree.ElementTree.from_file'},
    },
    {
        "id": "case_31_async_method_with_shadowing_parameter",
        "split": "held_out",
        "code": '''
import asyncio
class Runner:
    async def go(self, queue):
        await queue.join()
        return await asyncio.gather(self.step())
''',
        "expected_calls": {'queue.join': 'unverified', 'asyncio.gather': 'real', 'self.step': 'unverified'},
        "truth": {'asyncio.gather': 'asyncio.gather'},
    },
    {
        "id": "case_32_fabricated_package_alias",
        "split": "held_out",
        "code": '''
import auto_dataframe_magic_zz as adm
def f(x):
    return adm.convert(x)
''',
        "expected_calls": {'adm.convert': 'unverified'},
        "expected_imports": {'auto_dataframe_magic_zz': 'fabricated'},
    },
    {
        "id": "case_33_syntax_error_bad_indent",
        "split": "held_out",
        "code": '''
def f(x):
    if x:
    return 1
''',
        "expected_syntax_error": True,
        "expected_calls": {},
    },
    {
        "id": "case_34_itertools_functools",
        "split": "held_out",
        "code": '''
from functools import lru_cache
import itertools
@lru_cache(maxsize=None)
def f(xs):
    return list(itertools.chain(xs)), itertools.flatten(xs)
''',
        "expected_calls": {'lru_cache': 'real', 'itertools.chain': 'real', 'itertools.flatten': 'fabricated'},
        "truth": {'lru_cache': 'functools.lru_cache', 'itertools.chain': 'itertools.chain', 'itertools.flatten': 'itertools.flatten'},
    },
    {
        "id": "case_35_requests_session",
        "split": "held_out",
        "code": '''
import requests
def f(url):
    s = requests.Session()
    requests.get_json(url)
    return s.get(url)
''',
        "expected_calls": {'requests.Session': 'real', 'requests.get_json': 'fabricated', 's.get': 'unverified'},
        "truth": {'requests.Session': 'requests.Session', 'requests.get_json': 'requests.get_json'},
    },
]
