def spot_repeat(text):
    kept = [ch.lower() for ch in text if ch.isalnum()]
    return kept == kept[::-1]


def join_overlaps(spans):
    spans.sort(key=lambda s: s[0])
    output = []
    for span in spans:
        if output and span[0] <= output[-1][1]:
            output[-1][1] = max(output[-1][1], span[1])
        else:
            output.append(span)
    return output
