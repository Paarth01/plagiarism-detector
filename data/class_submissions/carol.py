import math
import random


def generate_report_header(title):
    line = "=" * len(title)
    return f"{line}\n{title}\n{line}"


def calculate_statistics(data):
    mean = sum(data) / len(data)
    variance = sum((x - mean) ** 2 for x in data) / len(data)
    return {"mean": mean, "variance": variance, "std": math.sqrt(variance)}


def check_palindrome(text):
    filtered = [ch.lower() for ch in text if ch.isalnum()]
    return filtered == filtered[::-1]


def shuffle_and_log(items):
    random.shuffle(items)
    print(f"Shuffled {len(items)} items")
    return items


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


def format_currency(amount):
    return f"${amount:,.2f}"
