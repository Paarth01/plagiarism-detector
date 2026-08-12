def calculate_sum_of_positive_numbers(numbers):
    """
    Calculate the sum of all positive numbers in a list.

    Args:
        numbers: A list of numeric values.

    Returns:
        The sum of all positive numbers.
    """
    total_sum = 0
    for number in numbers:
        if number > 0:
            total_sum += number
    return total_sum


def remove_duplicate_elements(input_list):
    """
    Remove duplicate elements from a list while preserving order.

    Args:
        input_list: The list to deduplicate.

    Returns:
        A new list with duplicates removed.
    """
    seen_elements = set()
    result_list = []
    for element in input_list:
        if element not in seen_elements:
            result_list.append(element)
            seen_elements.add(element)
    return result_list
