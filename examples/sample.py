def two_sum(numbers, target):
    seen = {}
    for index, number in enumerate(numbers):
        other = target - number
        if other in seen:
            return [seen[other], index]
        seen[number] = index
    return []


print(two_sum([2, 7, 11, 15], 9))
