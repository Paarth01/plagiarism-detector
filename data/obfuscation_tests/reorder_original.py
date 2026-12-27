def setup(cfg):
    retries = 3
    flags = []
    limit = -1
    seen = {}
    flags.append(retries)
    seen[limit] = flags
    return retries + limit, flags, seen
