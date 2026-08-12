def check_palindrome(text):
    filtered = [ch.lower() for ch in text if ch.isalnum()]
    return filtered == filtered[::-1]


def combine_ranges(ranges):
    ranges.sort(key=lambda r: r[0])
    result = []
    for rng in ranges:
        if result and rng[0] <= result[-1][1]:
            result[-1][1] = max(result[-1][1], rng[1])
        else:
            result.append(rng)
    return result


def find_pair(arr, goal):
    lookup = {}
    for idx, val in enumerate(arr):
        need = goal - val
        if need in lookup:
            return [lookup[need], idx]
        lookup[val] = idx
    return []
