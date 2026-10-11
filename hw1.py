
def hawkid():
        return["Aiden Perryman", "arperryman"]

def import_data(filename):
    participants = []

    with open(filename, "r") as file:
        for line in file:
            line = line.strip()
            fields = line.split(",")

            pokemon = [
                fields[0],
                fields[1],
                float(fields[2]),
                float(fields[3]),
            ]

            participants.append(pokemon)

    return participants

participants = import_data("test_input.csv")

def attack_multiplier(attacker_type, defender_type):
    """
    Returns the attack multiplier based on the attacker and defender types.
    """

    if attacker_type == "Water" and defender_type == "Fire":
        return 2.5
    elif attacker_type == "Electric" and defender_type == "Water":
        return 1.3
    elif attacker_type == "Ground" and defender_type == "Electric":
        return 2.0
    elif attacker_type == "Fire" and defender_type == "Grass":
        return 3.0
    elif attacker_type == "Grass" and defender_type == "Water":
        return 1.5
    else:
        return 1.0


def fight(participant1, participant2, first2attack):
    """
    Simulates a fight between two participants.
    """

    rounds = 0

    health1 = participant1[2]
    health2 = participant2[2]

    while health1 > 0 and health2 > 0:

        if first2attack == 1:
            multiplier = attack_multiplier(
                participant1[1],
                participant2[1]
            )

            damage = participant1[3] * multiplier
            health2 = health2 - damage

        else:
            multiplier = attack_multiplier(
                participant2[1],
                participant1[1]
            )

            damage = participant2[3] * multiplier
            health1 = health1 - damage

        rounds += 1

        if first2attack == 1:
            first2attack = 2
        else:
            first2attack = 1

    if health1 > 0:
        winner = 1
    else:
        winner = 2

    return [winner, rounds]


def tournament(participants):
    """
    Simulates the tournament.
    """

    wins = [0] * len(participants)

    for i in range(len(participants)):
        for j in range(i + 1, len(participants)):

            home_result = fight(
                participants[i],
                participants[j],
                1
            )

            away_result = fight(
                participants[i],
                participants[j],
                2
            )

            if home_result[0] == 1:
                wins[i] += 1
            else:
                wins[j] += 1

            if away_result[0] == 1:
                wins[i] += 1
            else:
                wins[j] += 1

    return wins


if __name__ == "__main__":
    pass

result = fight(participants[0], participants[1], 1)

print("Result:", result)

if __name__ == "__main__":
    participants = import_data("test_input.csv")

    results = tournament(participants)

    for i in range(len(participants)):
        print(participants[i][0], "won", results[i], "games")