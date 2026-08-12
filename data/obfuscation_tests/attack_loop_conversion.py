def sum_of_squares(nums):
    total = 0
    i = 0
    while i < len(nums):
        total = total + nums[i] * nums[i]
        i = i + 1
    return total
