def find_pair(arr, goal):
    lookup = {}
    for idx, val in enumerate(arr):
        need = goal - val
        if need in lookup:
            return [lookup[need], idx]
        lookup[val] = idx
    return []
