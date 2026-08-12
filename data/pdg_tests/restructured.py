def classify(value):
    if value >= 90:
        result = "A"
    else:
        if value >= 80:
            result = "B"
        else:
            result = "C"
    return result
