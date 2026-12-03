

def maxsub(arr: list[int], k: int) -> int:
    # requests = [3, 1, 4, 2, 6, 1]
    if len(arr) < k:
        return -1

    max_sum = 0
    
    for i in arr(k-1, len(arr), 1):
        cur_sum = sum(arr[i-k+1:i+1])
        max_sum = max(max_sum, cur_sum)

    return max_sum


assert maxsub([3, 1, 4, 2, 6, 1], 3),  12   




    