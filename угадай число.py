import random

number = random.randint(1, 10)
print("я загадал число")
while True:
    try:
        variant = int(input("Введи своё число"))
        if variant < 1 or variant > 10:
            print("число должно быть от 1 до 10")
            continue

        if variant < number:
            print("попробуйте число ПОБОЛЬШЕ")

        elif variant > number:
            print("попробуйте число ПОМЕНЬШЕ")

        else:
            print(f"вы угадали число, это было число {number}")
            break  # ← теперь break внутри else, на правильном отступе

    except ValueError:
        print("Это не число! Введи целое число от 1 до 10.")