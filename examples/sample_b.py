"""A second small file for the Windows learning-position demo."""


def consecutive_pairs(items):
    pairs = []
    for index in range(len(items) - 1):
        first = items[index]
        second = items[index + 1]
        pairs.append((first, second))
    return pairs


if __name__ == "__main__":
    print(consecutive_pairs(["one", "click", "learn"]))
