def sum_of_squares(nums):
    total = 0
    result = total
    for n in nums:
        sq = n * n
        result = result + sq
    total = result
    return total
