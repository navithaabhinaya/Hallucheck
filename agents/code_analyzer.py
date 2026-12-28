"""
Code Analyzer Agent

Parses AI-generated Python code using the `ast` module — no LLM call needed
here, which is deliberate. Extraction (what functions/imports exist) is a
deterministic fact, not a judgment call, so we don't want an LLM guessing at
it. Save the LLM for Stage 2, where actual judgment (is this scope creep?)
is genuinely required.

Calls are resolved with Python's own scoping rules: `string.lower()` is only a
module call if `string` was imported and no parameter, variable or function
hides that name at the point of the call. When a name is bound both by an
import and by something else in the same scope, we can't tell which one a call
sees without running the code, so the call is left unresolved, never guessed.
"""

import ast
import warnings
from dataclasses import dataclass, field
from typing import List


# Odd escapes such as "\\d" in submitted code are not our warnings to print.
warnings.filterwarnings("ignore", category=SyntaxWarning, module="<unknown>")


@dataclass
class FunctionInfo:
    name: str
    args: List[str]
    line_number: int
    docstring: str | None = None
    qualname: str = ""    # e.g. "Stack.push" for a method; same as name at top level

    def __post_init__(self):
        self.qualname = self.qualname or self.name


@dataclass
class ImportInfo:
    module: str          # e.g. "os" or "numpy"
    names: List[str]      # e.g. ["path"] for `from os import path`
    line_number: int
    level: int = 0        # leading dots: 1 for `from . import x`


@dataclass
class CallInfo:
    name: str             # as written, e.g. "np.array" or "print"
    line_number: int
    # What the name refers to, e.g. ("numpy.array",). Empty if its root is not
    # an unshadowed import. More than one for try/except fallback imports.
    targets: tuple[str, ...] = ()


@dataclass
class CodeAnalysis:
    functions: List[FunctionInfo] = field(default_factory=list)
    imports: List[ImportInfo] = field(default_factory=list)
    calls: List[CallInfo] = field(default_factory=list)
    syntax_valid: bool = True
    syntax_error: str | None = None
    syntax_error_line: int | None = None


def analyze_code(code_str: str) -> CodeAnalysis:
    """
    Parse Python source code and extract its structural elements.

    This is intentionally "dumb" (no interpretation of intent) — it just
    tells you WHAT is in the code. The verifier agent in Stage 2 is what
    decides whether what's there is a problem.
    """
    try:
        tree = ast.parse(code_str)
    except SyntaxError as e:
        return CodeAnalysis(syntax_valid=False, syntax_error=f"{e.msg} (line {e.lineno})",
                            syntax_error_line=e.lineno)
    except ValueError as e:  # e.g. null bytes, on some Python versions
        return CodeAnalysis(syntax_valid=False, syntax_error=str(e))

    visitor = _Analyzer()
    visitor.visit(tree)
    return visitor.finish()


class _Scope:
    """One Python scope: which names are imports, and which are anything else."""

    def __init__(self, parent=None, is_class=False):
        self.parent = parent
        self.is_class = is_class
        self.imports: dict[str, list[str]] = {}
        self.others: set[str] = set()
        self.global_names: set[str] = set()

    def lookup(self, name: str) -> tuple[str, ...]:
        """Import targets for a name, or () if it is unknown or shadowed."""
        scope = self
        while scope:
            # Names in a class body are not visible inside its methods.
            if scope is self or not scope.is_class:
                if name in scope.others:
                    return ()
                if name in scope.imports:
                    return tuple(scope.imports[name])
            scope = scope.parent
        return ()


class _Analyzer(ast.NodeVisitor):
    """Collects everything in one walk; calls are resolved at the end, because
    a binding anywhere in a scope affects the whole scope."""

    def __init__(self):
        self.analysis = CodeAnalysis()
        self.module_scope = self.scope = _Scope()
        self.path: list[str] = []           # enclosing class and function names
        self.pending: list[tuple[CallInfo, str | None, _Scope]] = []

    def finish(self) -> CodeAnalysis:
        for call, root, scope in self.pending:
            if root:
                rest = call.name[len(root):]
                call.targets = tuple(t + rest for t in scope.lookup(root))
            self.analysis.calls.append(call)
        return self.analysis

    # --- bindings ---

    def _binding_scope(self, name):
        return self.module_scope if name in self.scope.global_names else self.scope

    def _bind(self, name):
        if name:
            self._binding_scope(name).others.add(name)

    def _bind_import(self, name, target):
        targets = self._binding_scope(name).imports.setdefault(name, [])
        if target not in targets:
            targets.append(target)

    def visit_Global(self, node):
        self.scope.global_names.update(node.names)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self._bind(node.id)

    def visit_ExceptHandler(self, node):
        self._bind(node.name)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        self._bind(node.name)
        self.generic_visit(node)

    def visit_MatchStar(self, node):
        self._bind(node.name)

    def visit_MatchMapping(self, node):
        self._bind(node.rest)
        self.generic_visit(node)

    # --- imports ---

    def visit_Import(self, node):
        for alias in node.names:
            self.analysis.imports.append(
                ImportInfo(module=alias.name, names=[], line_number=node.lineno)
            )
            if alias.asname:
                self._bind_import(alias.asname, alias.name)
            else:  # `import os.path` binds only `os`
                root = alias.name.split(".")[0]
                self._bind_import(root, root)

    def visit_ImportFrom(self, node):
        module = node.module or ""
        self.analysis.imports.append(ImportInfo(
            module=module, names=[a.name for a in node.names],
            line_number=node.lineno, level=node.level,
        ))
        for alias in node.names:
            if alias.name != "*":
                # Relative imports keep their dots, so they never look like
                # an installable package.
                self._bind_import(alias.asname or alias.name,
                                  f"{'.' * node.level}{module}.{alias.name}")

    # --- scopes ---

    def _visit_in_scope(self, scope, nodes):
        outer, self.scope = self.scope, scope
        for node in nodes:
            self.visit(node)
        self.scope = outer

    def _function_scope(self, node):
        """New scope holding the parameters; defaults belong to the outer scope."""
        scope = _Scope(parent=self.scope)
        a = node.args
        for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg]:
            if arg:
                scope.others.add(arg.arg)
                if arg.annotation:
                    self.visit(arg.annotation)
        for default in [*a.defaults, *a.kw_defaults]:
            if default:
                self.visit(default)
        return scope

    def visit_FunctionDef(self, node):
        self._bind(node.name)
        self.analysis.functions.append(FunctionInfo(
            name=node.name,
            args=[a.arg for a in node.args.args],
            line_number=node.lineno,
            docstring=ast.get_docstring(node),
            qualname=".".join([*self.path, node.name]),
        ))
        for outside in [*node.decorator_list, node.returns]:
            if outside:
                self.visit(outside)
        scope = self._function_scope(node)
        self.path.append(node.name)
        self._visit_in_scope(scope, node.body)
        self.path.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self._visit_in_scope(self._function_scope(node), [node.body])

    def visit_ClassDef(self, node):
        self._bind(node.name)
        for outside in [*node.decorator_list, *node.bases, *node.keywords]:
            self.visit(outside)
        self.path.append(node.name)
        self._visit_in_scope(_Scope(parent=self.scope, is_class=True), node.body)
        self.path.pop()

    def _visit_comprehension(self, node):
        # The first iterable is evaluated outside the comprehension.
        self.visit(node.generators[0].iter)
        inner = []
        for i, gen in enumerate(node.generators):
            inner += [gen.target, *([gen.iter] if i else []), *gen.ifs]
        inner += [getattr(node, f) for f in ("elt", "key", "value") if getattr(node, f, None)]
        self._visit_in_scope(_Scope(parent=self.scope), inner)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _visit_comprehension

    # --- calls ---

    def visit_Call(self, node):
        name = _resolve_call_name(node.func)
        if name:
            self.pending.append((
                CallInfo(name=name, line_number=node.lineno), _root_name(node.func), self.scope,
            ))
        self.generic_visit(node)


def _resolve_call_name(func_node: ast.expr) -> str | None:
    """Turn a Call node's func into a readable string, e.g. 'requests.get'."""
    if isinstance(func_node, ast.Name):
        return func_node.id
    if isinstance(func_node, ast.Attribute):
        base = _resolve_call_name(func_node.value)
        return f"{base}.{func_node.attr}" if base else func_node.attr
    return None


def _root_name(func_node: ast.expr) -> str | None:
    """'np' for np.linalg.norm; None if the chain starts at a call or literal,
    as in requests.get(url).json()."""
    while isinstance(func_node, ast.Attribute):
        func_node = func_node.value
    return func_node.id if isinstance(func_node, ast.Name) else None


if __name__ == "__main__":
    # Quick manual test — run `python agents/code_analyzer.py`
    sample_code = '''
import os
from requests import get as http_get

def is_palindrome(s: str) -> bool:
    """Check if a string is a palindrome."""
    cleaned = s.lower().replace(" ", "")
    return cleaned == cleaned[::-1]

def fetch_and_log(url):
    response = http_get(url)
    os.system("echo done")
    return response
'''
    result = analyze_code(sample_code)
    print(f"Functions: {[f.name for f in result.functions]}")
    print(f"Imports: {[(i.module, i.names) for i in result.imports]}")
    print(f"Calls: {[c.name for c in result.calls]}")
