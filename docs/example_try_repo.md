# Example report of `try-repo`: toolz

Written by `reviewbench try-repo toolz --bugs 12 --reviewers gemini,gemini-lite,claude --judge gemini-argon` on 2026-12-23, only this
paragraph was added. Project: [pytoolz/toolz](https://github.com/pytoolz/toolz) at `451af60`, BSD-3-Clause, copyright its authors. The
changed lines below are injected; they are not bugs of toolz. The flags on unchanged code were not checked with the toolz authors.

12 functions, each reviewed once as it is and once with one injected bug that the tests catch.

| reviewer | said BUG on a bug | right reason | said BUG on unchanged code | cost (USD) |
|---|---|---|---|---|
| claude | 11/12 | 11/12 | 0/12 | 0.1722 |
| gemini | 11/12 | 11/12 | 2/12 | 0.0494 |
| gemini-lite | 11/12 | 8/12 | 4/12 | 0.0070 |

Read these as counts: with 12 bugs only large differences mean anything. Injected bugs are easier to find than real ones. "Right reason" is the grade of an AI judge that knows the injected change; the answers are below, so check a few.

## Flags on your unchanged code (6)

False alarms if the code is right. Some may be real bugs that your tests miss.
- `toolz/itertoolz.py::reduceby`, gemini-lite, line 77 of the function: If `is_no_default` is True, the first item for a new key is stored directly in `d[k]`, but then line 77 immediately applies `binop(d[k], item)` using that same first item again, which is incorrect for a reduction without an explicit initializer.
- `toolz/itertoolz.py::reduceby`, gemini, line 62 of the function: The sentinel `no_default` should be checked using identity (`init is no_default`) rather than equality (`init == no_default`), which will fail or raise a `ValueError` for objects with custom equality like NumPy arrays.
- `toolz/itertoolz.py::partition`, gemini-lite, line 19 of the function: Multiplying a list by n creates n references to the *same* iterator object, causing zip() to consume every nth element rather than grouping consecutive elements.
- `toolz/itertoolz.py::partition`, gemini, line 19 of the function: If `n <= 0`, `args` becomes an empty list, causing `zip(*args)` or `zip_longest(*args)` to produce an infinite loop of empty tuples instead of raising a `ValueError` or terminating.
- `toolz/dicttoolz.py::merge`, gemini-lite, line 20 of the function: If `dicts` was unpacked as a single iterable/mapping on line 16, iterating over `dicts` on line 20 will iterate over its keys instead of the dictionaries themselves, resulting in a TypeError when calling `.update()` on the keys.
- `toolz/itertoolz.py::getter`, gemini-lite, line 5 of the function: When index is a list of length 1, the returned lambda returns a 1-tuple `(x[index],)`, whereas `operator.itemgetter(*index)` (used for other lengths) returns a scalar `x[index]`, causing inconsistent return types.

## Injected bugs and answers

### `toolz/functoolz.py::curry.__ne__` (bool_op)

```diff
-         return not self.__eq__(other)
+         return self.__eq__(other)
```

- **claude** BUG, right reason: __ne__ returns the same result as __eq__ instead of its negation, so two equal curry objects compare as not-equal being True, and unequal ones as False. It should return `not self.__eq__(other)`, taking care to propagate NotImplemented.
- **gemini** BUG, right reason: The `__ne__` method returns the result of `__eq__` instead of negating it (`not self.__eq__(other)`), causing inequality checks to return True when objects are equal.
- **gemini-lite** OK

### `toolz/functoolz.py::juxt.__init__` (remove_branch)

```diff
-         if len(funcs) == 1 and not callable(funcs[0]):
-             funcs = funcs[0]
```

- **claude** OK
- **gemini** OK
- **gemini-lite** BUG, wrong reason: The `juxt` class defines `__init__` to store functions, but it is missing the `__call__` method to actually execute them with the arguments as described in the class comment.

### `toolz/functoolz.py::is_valid_args` (wrong_return)

```diff
-         return rv
+         return sigspec
```

- **claude** BUG, right reason: When sigspec is None, the function returns sigspec, which is always None, instead of the precomputed result rv from the builtin fallback. It should return rv.
- **gemini** BUG, right reason: When `sigspec` is `None`, the function should return `rv` (the result of the fallback check returned by `_check_sigspec`) instead of `sigspec`.
- **gemini-lite** BUG, right reason: If _check_sigspec returns a non-None sigspec, the function attempts to bind the arguments, but if sigspec is None (meaning _check_sigspec handled it), it incorrectly returns None instead of a boolean value indicating argument validity.

### `toolz/dicttoolz.py::get_in` (remove_branch)

```diff
-         if no_default:
-             raise
```

- **claude** BUG, right reason: The no_default flag is ignored: the except block always returns default instead of re-raising the KeyError/IndexError (and the docstring example with no_default=True would not raise). It should be `if no_default: raise` before returning default.
- **gemini** BUG, right reason: When `no_default=True` is passed and a key is missing, the function catches the exception and returns `default` instead of raising a `KeyError` or `IndexError` as documented.
- **gemini-lite** BUG, right reason: When `no_default=True`, catching `KeyError`, `IndexError`, and `TypeError` on line 34 causes the function to return `default` instead of raising the exception as required by the docstring and parameter definition.

### `toolz/itertoolz.py::topk` (bool_op)

```diff
-     if key is not None and not callable(key):
+     if key is not None or not callable(key):
```

- **claude** BUG, right reason: The condition should be `key is not None and not callable(key)`. As written, a callable key (e.g. `len`) is passed to `getter(key)`, which wraps it as an index and breaks it, and when key is None it skips the wrapping, so `heapq.nlargest` gets key=None and works only by accident.
- **gemini** BUG, right reason: The condition `if key is not None or not callable(key)` uses `or` instead of `and`, which causes callable keys like `len` to trigger `getter(key)` and fails if `key is None` (evaluating `not callable(None)` as true).
- **gemini-lite** BUG, right reason: The condition `key is not None or not callable(key)` evaluates to True when `key` is None, incorrectly attempting to call `getter(None)`.

### `toolz/functoolz.py::compose` (off_by_one)

```diff
-         return funcs[0]
+         return funcs[1]
```

- **claude** BUG, right reason: With a single function, `funcs[1]` raises IndexError because the tuple has only one element; it should return `funcs[0]`.
- **gemini** BUG, right reason: When `len(funcs) == 1`, accessing `funcs[1]` raises an `IndexError`; it should return `funcs[0]`.
- **gemini-lite** BUG, right reason: Line 22 attempts to return funcs[1] when len(funcs) == 1, but it should return funcs[0] since indexing starts at 0.

### `toolz/itertoolz.py::reduceby` (comparison_flip)

```diff
-     is_no_default = init == no_default
+     is_no_default = init != no_default
```

- **claude** BUG, right reason: The comparison is inverted: `is_no_default = init != no_default` should be `init == no_default`. As written, when `init` is given the first item is used as the accumulator and `init` is ignored. When `init` is omitted, the code calls `no_default()` and fails.
- **gemini** BUG, right reason: `is_no_default` is set using `!=` instead of `==` (or `is`), inverting the logic for checking whether `init` was omitted.
- **gemini-lite** BUG, partial reason: The check `not is_no_default and not callable(init)` is inverted; it should check `if is_no_default and not callable(init):` (or rather, when `init` *is* provided and is not a default/callable, wrap it in a lambda).

### `toolz/__init__.py::__getattr__` (off_by_one)

```diff
-         globals()[name] = rv
+         globals()[name + 1] = rv
```

- **claude** BUG, right reason: `name + 1` concatenates a string and an int, raising TypeError on every `__version__` access; it should be `globals()[name] = rv` to cache the value.
- **gemini** BUG, right reason: Attempting to concatenate the string `name` with the integer `1` will raise a `TypeError`; it should be `globals()[name] = rv` to cache the attribute.
- **gemini-lite** BUG, right reason: Line 6 attempts to cache the version using `globals()[name + 1]`, which results in a TypeError because `name` is a string ("__version__") and cannot be added to an integer (1). It should be `globals()[name] = rv` instead.

### `toolz/itertoolz.py::partition` (arith_op)

```diff
-     args = [iter(seq)] * n
+     args = [iter(seq)] // n
```

- **claude** BUG, right reason: `[iter(seq)] // n` raises a TypeError because a list does not support floor division. It should be `[iter(seq)] * n`, so that the same iterator is repeated n times and zip groups consecutive items.
- **gemini** BUG, right reason: The floor division operator `//` cannot be used to replicate a list; line 19 should use multiplication `*` instead (`[iter(seq)] * n`).
- **gemini-lite** BUG, wrong reason: Multiplying a list containing a single iterator by an integer `n` results in a list of `n` references to the *same* iterator, rather than `n` independent iterators, which breaks the `zip` functionality.

### `toolz/functoolz.py::curry.__get__` (wrong_return)

```diff
-         return curry(self, instance)
+         return self
```

- **claude** BUG, right reason: A descriptor's __get__ on a curry class is meant to bind the curried function to the instance (like a method), e.g. via functools.partial/types.MethodType(self, instance). Returning self for instance access leaves the instance unbound, so the instance is never passed as the first argument and the instance branch is redundant with the class branch.
- **gemini** BUG, right reason: When accessed on an instance, `__get__` should bind `instance` as the first argument (e.g., returning a new curry instance with `instance` pre-applied), but instead it returns `self` unbound.
- **gemini-lite** BUG, right reason: When accessed as a method (instance is not None), a descriptor should return a bound method or a curried version bound to the instance, but here it just returns `self` unchanged.

### `toolz/dicttoolz.py::merge` (comparison_flip)

```diff
-     if len(dicts) == 1 and not isinstance(dicts[0], Mapping):
+     if len(dicts) != 1 and not isinstance(dicts[0], Mapping):
```

- **claude** BUG, right reason: The condition should be `len(dicts) == 1`, not `!= 1`. As written, `merge([d1, d2])` with a single non-Mapping collection is never unpacked and fails, and `merge()` with no arguments raises IndexError on `dicts[0]`.
- **gemini** BUG, right reason: The condition should check `len(dicts) == 1` instead of `!= 1` to unpack a single iterable of dictionaries; with `!= 1`, calling `merge()` with no arguments raises an `IndexError`, and passing multiple dictionaries that aren't mappings mistakenly replaces `dicts`.
- **gemini-lite** BUG, right reason: The condition checks if `len(dicts) != 1`, which incorrectly treats a single dictionary passed as a positional argument (e.g., `merge({...})`) the same as a single iterable of dictionaries, and vice versa when multiple dictionaries are passed.

### `toolz/itertoolz.py::getter` (off_by_one)

```diff
-             index = index[0]
+             index = index[1]
```

- **claude** BUG, right reason: For a single-element list, `index[1]` raises IndexError; it should be `index[0]` to get the sole element.
- **gemini** BUG, right reason: When `index` is a list of length 1, accessing `index[1]` causes an `IndexError` because the only valid element index is 0.
- **gemini-lite** BUG, right reason: When the list has length 1, accessing `index[1]` raises an `IndexError` because valid indices for a single-element list are only `0`, not `1`.
