# Lists, dictionaries and stable deduplication
https://docs.python.org/3/library/stdtypes.html
To remove duplicates while preserving first occurrence order, use list(dict.fromkeys(values)) when the keys are hashable. A bare set does not promise insertion order. Slicing a sequence with [start:stop] excludes stop. Guard against empty sequences before indexing or computing an average. Use str.casefold for case-insensitive palindrome comparisons and str.isalnum to filter punctuation.
