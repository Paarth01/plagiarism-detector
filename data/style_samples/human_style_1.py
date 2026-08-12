def calc(nums):
    # quick sum, might refactor later
    s = 0
    for n in nums:
        if n > 0:
            s += n
    return s


def dedupe(lst):
    seen = set()
    out = []
    for x in lst:
        if x not in seen:
            out.append(x)
            seen.add(x)
    return out
