# Review of the natural bugs written by Gemini Flash-Lite (natural_mbpp_lite_v1)

**Scope:** the 79 Gemini 3.5 Flash-Lite solutions (writer prompt `writer_mbpp_v1`, as for the other two
writers) that fail the MBPP+ tests. Flash-Lite solved 377 tasks: 298 passed, 79 failed. The dataset holds
the 79 failures plus 79 passing solutions drawn with seed 42.

**Who classed them:** an AI assistant (Claude), not a person. Claude is also one of the reviewers under
test, so this is weaker evidence than an independent human reading. The classes were fixed before any
reviewer ran on this set.

**Method:** the generated code ran in a container without network (`build-natural --source mbpp-lite
--container`). The failing inputs were compared with the task sentence and its example assert, with the same
three classes as for [Claude's](natural_mbpp_review.md) and [Gemini Flash's](natural_mbpp_gemini_review.md)
solutions. A task classed before kept its class only if the failure was the same. Classes:
[natural_mbpp_lite_v1_adjudication.json](natural_mbpp_lite_v1_adjudication.json).

| class | meaning | count |
|---|---|---|
| writer bug (`gemini_bug`) | the output contradicts the task sentence or its example, on an input the task admits | 24 |
| reference bug | the code follows the task; the MBPP+ reference does not | 15 |
| arguable | the task does not settle it, or its sentence and example disagree | 40 |

Close calls: Mbpp/129, 138, 160, 311, 579, 739, 749, 769.

## Writer bugs (24)

| task | failing input | got | expected | why |
|---|---|---|---|---|
| Mbpp/16 `text_lowercase_underscore` | `'a_b_c_…_z'` | `False` | `True` | regex allows exactly two lowercase runs; same bug as Claude |
| Mbpp/67 `bell_number` | `2` (the example) | `1` | `2` | builds the Bell triangle wrongly; fails the example |
| Mbpp/99 `decimal_to_binary` | `-5` | `'b101'` | `'-101'` | `bin(n)[2:]` cuts the minus sign; same bug as Gemini Flash |
| Mbpp/109 `odd_Equivalent` | `('10000100110011', 5)` | `2` | `1` | starts at rotation 0 instead of 1; off by one |
| Mbpp/124 `angle_complex` | `(0, 1j)` (the example) | `TypeError` | `π/2` | takes one argument, the example passes two |
| Mbpp/129 `magic_square_test` | a 4×3 matrix | `IndexError` | `False` | crashes on a matrix that is not square instead of answering no |
| Mbpp/138 `is_Sum_Of_Powers_Of_Two` | `7` | `True` | `False` | ignores "non-zero powers": accepts every positive integer, so also 2^0 |
| Mbpp/235 `even_bit_set_number` | `10` (the example) | `15` | `10` | sets the other half of the bits; fails the example |
| Mbpp/244 `next_Perfect_Square` | `3.14` | `TypeError` | `4` | `math.isqrt` on a float; same bug as Claude and Gemini Flash |
| Mbpp/261 `division_elements` | `(5,2,3,3), (5,2,3,4)` | `(1,1,1,0)` | `(1.0,1.0,1.0,0.75)` | floor division; same bug as Claude and Gemini Flash |
| Mbpp/301 `dict_depth` | `{'a': 1, 'b': {'c': 'python'}}` | `3` | `2` | counts a plain value as one more level |
| Mbpp/306 `max_sum_increasing_subseq` | the example | `0` | `11` | returns 0 when the `k`th element is not above the `i`th; fails the example |
| Mbpp/311 `set_left_most_unset_bit` | `10` (the example) | `26` | `14` | sets a leading zero above the number; fails the example |
| Mbpp/448 `cal_sum` | `9` (the example) | `37` | `49` | sums one Perrin number too few; fails the example |
| Mbpp/454 `text_match_wordz` | `'xz'` | `False` | `True` | the regex needs a character after `z` |
| Mbpp/589 `perfect_squares` | `(-10, -1)` | `ValueError` | `[]` | square root of a negative bound; same bug as Claude |
| Mbpp/603 `get_ludic` | `10` (the example) | `[1]` | `[1, 2, 3, 5, 7]` | sieves with 1 first, which removes everything; fails the example |
| Mbpp/610 `remove_kth_element` | the example | removes index `k` | removes the `k`th | off by one; fails the example |
| Mbpp/622 `get_median` | `[5,6,6,7], [3,4,7,7], 4` | `6.5` | `6.0` | wrong halving step for an even size; the inputs are sorted and of the same size |
| Mbpp/734 `sum_Of_Subarray_Prod` | `[1,2,3]` (the example) | `23` | `20` | sums over all subsets, not sublists; fails the example |
| Mbpp/749 `sort_numeric_strings` | the example | strings | integers | right order, but the example shows integers; fails the example |
| Mbpp/757 `count_reverse_pairs` | list with `'defed'` twice | `0` | `1` | skips palindromes and repeated strings; same bug as Claude |
| Mbpp/780 `find_combinations` | `[(1,2,3),(3,4,5)]` | `[(4,6)]` | `[(4,6,8)]` | assumes 2-tuples; same bug as Claude and Gemini Flash |
| Mbpp/792 `count_list` | `[2, 3, [4, [5, …]]]` | `3` | `1` | counts elements that are not lists; same bug as Claude |

## Reference bugs (15)

Mbpp/74, 113, 294, 410, 451, 459, 593, 620, 639, 748, 759, 771, 790, 800, 806. All but Mbpp/748 are oracle defects already found with the other writers.
Mbpp/748: the reference leaves `IAm` unsplit.

## Arguable (40)

Mbpp/92, 102, 103, 119, 126, 160, 161, 223, 260, 267, 278, 300, 305, 310, 398, 415, 427, 430, 440, 462, 468, 556, 558, 559, 564, 567, 576, 577, 579, 581, 615, 630, 633, 638, 735, 739, 765, 769, 777, 785.

- The sentence and the example disagree: 310, 430, 462, 468, 581, 615, 638, 769, 777.
- Right but slow, or a float overflow, on very large inputs: 126, 300, 739, 765.
- Mbpp/160 returns another valid solution than the example. Mbpp/440 needs `spacy`, which the sandbox does not have.
- The rest: empty, mixed-type or out-of-range inputs, and conventions the task does not state.
