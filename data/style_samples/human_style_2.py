def find_max_idx(arr):
    if not arr:
        return -1
    m = arr[0]
    idx = 0
    for i in range(1, len(arr)):
        if arr[i] > m:
            m = arr[i]
            idx = i
    return idx


def clean(s):
    r = s.strip().lower()
    r = r.replace("  ", " ")
    return r
