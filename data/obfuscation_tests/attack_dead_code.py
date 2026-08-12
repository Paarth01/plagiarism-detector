def sum_of_squares(nums):
    total = 0
    dummy = 42
    unused_list = [1, 2, 3]
    for n in nums:
        placeholder = len(str(n))
        total = total + n * n
    return total
