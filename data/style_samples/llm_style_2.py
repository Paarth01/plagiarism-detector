def find_index_of_maximum_value(array):
    """
    Find the index of the maximum value in an array.

    Args:
        array: A list of comparable values.

    Returns:
        The index of the maximum value, or -1 if the array is empty.
    """
    if not array:
        return -1
    maximum_value = array[0]
    maximum_index = 0
    for current_index in range(1, len(array)):
        if array[current_index] > maximum_value:
            maximum_value = array[current_index]
            maximum_index = current_index
    return maximum_index


def clean_string(input_string):
    """
    Clean a string by stripping whitespace and normalizing case.

    Args:
        input_string: The string to clean.

    Returns:
        The cleaned string.
    """
    cleaned_string = input_string.strip().lower()
    cleaned_string = cleaned_string.replace("  ", " ")
    return cleaned_string
