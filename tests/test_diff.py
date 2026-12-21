import subprocess

from reviewbench.diff import changed_functions, changed_lines, git_changes

DIFF = """diff --git a/pkg/m.py b/pkg/m.py
--- a/pkg/m.py
+++ b/pkg/m.py
@@ -3 +3 @@ def f(xs):
-    return 0
+    return 1
@@ -10,2 +10,0 @@ class C:
-        pass
-        pass
diff --git a/old.py b/old.py
--- a/old.py
+++ /dev/null
@@ -1 +0,0 @@
-x = 1
"""

SRC = """import os


def f(xs):
    return 1


class C:
    @staticmethod
    def g():
        def inner():
            return 2
        return inner()


def untouched():
    return 3
"""


def test_changed_lines_new_side_and_pure_deletions():
    assert changed_lines(DIFF) == {"pkg/m.py": {3, 10}}  # deleted file left out; deletion marks the next line


def test_changed_functions_maps_lines_to_functions_and_methods():
    got = changed_functions("m.py", SRC, {5, 12})
    assert [(c.name, c.start, c.end) for c in got] == [("f", 4, 5), ("C.g", 9, 13)]
    assert got[1].code.startswith("@staticmethod\ndef g():")  # dedented, decorator kept
    assert changed_functions("m.py", SRC, {1}) == []  # module-level change: no function


def test_git_changes_reads_staged_content(tmp_path):
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    (tmp_path / "m.py").write_text(SRC, encoding="utf-8")
    git("add", "m.py")
    git("commit", "-q", "-m", "init")
    (tmp_path / "m.py").write_text(SRC.replace("return 3", "return 4"), encoding="utf-8")
    assert git_changes(None, str(tmp_path)) == []  # nothing staged yet
    assert [c.name for c in git_changes("HEAD", str(tmp_path))] == ["untouched"]
    git("add", "m.py")
    assert [c.name for c in git_changes(None, str(tmp_path))] == ["untouched"]


def test_git_changes_sees_a_renamed_and_edited_file(tmp_path):
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    (tmp_path / "old.py").write_text(SRC, encoding="utf-8")
    git("add", "old.py")
    git("commit", "-q", "-m", "init")
    git("mv", "old.py", "new.py")
    (tmp_path / "new.py").write_text(SRC.replace("return 3", "return 4"), encoding="utf-8")
    git("add", "new.py")
    assert [(c.path, c.name) for c in git_changes(None, str(tmp_path))] == [("new.py", "untouched")]
    assert [(c.path, c.name) for c in git_changes("HEAD", str(tmp_path))] == [("new.py", "untouched")]


def test_git_changes_sees_non_ascii_names_and_names_with_spaces(tmp_path):
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    for name in ("ölçüm.py", "a b.py"):
        (tmp_path / name).write_text("def f(x):\n    return x\n", encoding="utf-8")
    git("add", ".")
    assert sorted(c.path for c in git_changes(None, str(tmp_path))) == ["a b.py", "ölçüm.py"]
