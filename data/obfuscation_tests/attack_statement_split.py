def sum_of_squares(nums):
    total = 0
    for n in nums:
        square = n * n
        total = total + square
    return total
