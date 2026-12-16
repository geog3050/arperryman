#Question 1
mystr = input('Enter a string: ')
letter = input('Letter: ')

if letter in mystr:
    print('Yes')
else:
    print('No')

#Question 2
mylist = [2, 8, 64, 16, 32, 4]

mylist.sort()

print(mylist[-2])

#Question 3
mylist = [2, 8, 64, 16, 32, 4, 16, 8]

duplicates = False

for value in mylist:
    if mylist.count(value) > 1:
        duplicates = True

if duplicates:
    print("The list provided contains duplicate values")
else:
    print("The list provided does not contain duplicate values")

#Question 4
depths = {'Creek': 1.2, 'River': 3.5, 'Pond': 0.8, 'Lake': 2.6}

sitename = input('Site name: ')

if sitename in depths:
    print("The water depth at " + sitename + " is " + str(depths[sitename]) + " meters.")
else:
    print("The site was not found.")

#Question 5
sites = [['Creek', 1.2], ['River', 3.5], ['Pond', 0.8], ['Lake', 2.6]]

found = False

for site in sites:
    if site[1] > 2:
        print(site[0])
        found = True

if not found:
    print("No sites have water depths greater than 2 meters.")