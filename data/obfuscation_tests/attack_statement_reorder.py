def setup(conf):
    tracked = {}
    attempts = 3
    marks = []
    cap = -1
    marks.append(attempts)
    tracked[cap] = marks
    return attempts + cap, marks, tracked
