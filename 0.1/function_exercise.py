# Function to calculate the area of a rectangle
def calculate_area(length, width):
    return length * width


def greet_person(name):
    print(f"Hello, {name}!")


def find_maximum(a, b, c):
    if a >= b and a >= c:
        return a
    elif b >= c:
        return b
    else:
        return c


# Testing the functions
rectangle_area = calculate_area(5, 3)
print("Area of rectangle:", rectangle_area)
greet_person("Alice")
greet_person("Bob")
maximum_number = find_maximum(10, 5, 8)
print("Maximum number:", maximum_number)
