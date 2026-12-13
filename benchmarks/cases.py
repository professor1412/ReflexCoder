"""Each case pairs an explicit public contract with private assertions."""

from src.examples import EXAMPLES

CASES = [
    (EXAMPLES["Factorial"].question, "factorial", "factorial(7) == 5040 and factorial(0) == 1"),
    (EXAMPLES["Stable deduplication"].question, "unique", "unique([8, 0, 8, -1]) == [8, 0, -1]"),
    (EXAMPLES["Average"].question, "average", "average([]) is None and average([1, 8, 3]) == 4"),
    (
        "Implement reverse_words(s) reversing whitespace-delimited words, joined by a single space.",
        "reverse_words",
        "reverse_words(' a  b c ') == 'c b a' and reverse_words('') == ''",
    ),
    (
        "Implement is_prime(n) for integers. Negative integers are not prime.",
        "is_prime",
        "not any(map(is_prime, [-1, 0, 1, 25, 49])) and all(map(is_prime,[2, 3, 97]))",
    ),
    (
        "Implement first_index(values, x) for sorted integers. Return -1 if absent.",
        "first_index",
        "first_index([0,1,1,2],1) == 1 and first_index([],3) == -1",
    ),
    (
        "Implement fib(n) as the nth Fibonacci number, with fib(0)=0 and fib(1)=1.",
        "fib",
        "[fib(i) for i in (0,1,2,9,16)] == [0,1,1,34,987]",
    ),
    (
        "Implement palindrome(s) ignoring punctuation, spaces and case. Empty strings qualify.",
        "palindrome",
        "palindrome('A man, a plan, a canal: Panama!') and not palindrome('ab') and palindrome('')",
    ),
    (
        "Implement flatten(rows) to flatten exactly one level of nested lists.",
        "flatten",
        "flatten([[], [1, [2]], [], [3]]) == [1,[2],3]",
    ),
    (
        "Implement chunks(values, k) returning a list of lists of size k, keeping any shorter final chunk.",
        "chunks",
        "chunks([1,2,3,4,5],2) == [[1,2],[3,4],[5]] and chunks([],2) == []",
    ),
    (
        "Implement count_words(s) returning a case-insensitive dict of lowercase whitespace-token counts. Retain punctuation.",
        "count_words",
        "count_words(' One one TWO! ') == {'one':2, 'two!':1}",
    ),
    (
        "Implement rotate(values, k) returning a list rotated right by k. Allow negative k and empty lists.",
        "rotate",
        "rotate([1,2,3],-1) == [2,3,1] and rotate([],4) == [] and rotate([1,2],7) == [2,1]",
    ),
    (
        "Implement balanced(s) checking properly nested (), [] and {} brackets. Ignore other characters.",
        "balanced",
        "balanced('[(a)]{}') and not balanced('([)]') and not balanced(']')",
    ),
    (
        "Implement gcd(a,b) returning the non-negative greatest common divisor, gcd(0,0)=0.",
        "gcd",
        "gcd(-12,18) == 6 and gcd(0,0) == 0 and gcd(-8,0) == 8",
    ),
    (
        "Implement first_unique(s) returning the first non-repeating character, else None.",
        "first_unique",
        "first_unique('teeter') == 'r' and first_unique('abba') is None",
    ),
    (
        "Implement missing(values) returning the one absent integer in range 0 through len(values).",
        "missing",
        "missing([4,1,0,3]) == 2 and missing([]) == 0",
    ),
    (
        "Implement running_sum(values) returning a list of inclusive prefix sums.",
        "running_sum",
        "running_sum([-1,4,-8,2]) == [-1,3,-5,-3] and running_sum([]) == []",
    ),
    (
        "Implement clamp(n, low, high) clipping a number to inclusive bounds.",
        "clamp",
        "[clamp(n, -2, 3) for n in [-5,0,2.5,7]] == [-2,0,2.5,3]",
    ),
    (
        "Implement second_largest(values) returning the second largest distinct integer or None.",
        "second_largest",
        "second_largest([-5,-2,-2,-3]) == -3 and second_largest([6,6]) is None",
    ),
    (
        "Implement group_lengths(words) returning a dict mapping each length to a list of words in input order.",
        "group_lengths",
        "group_lengths(['a','hi','','b']) == {0:[''],1:['a','b'],2:['hi']}",
    ),
]


def held_out(name, expression):
    return f"from solution import {name}\n\ndef test_contract():\n    assert {expression}\n"
