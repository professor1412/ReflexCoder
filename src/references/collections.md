# Counting and queues
https://docs.python.org/3/library/collections.html
Counter accepts an iterable of hashable items and counts occurrences. Counter.most_common(k) returns (item, count) pairs. A missing item has a count of zero. Use deque for queues with frequent popleft operations. Use defaultdict(list) to group related values without explicitly initializing every list.
