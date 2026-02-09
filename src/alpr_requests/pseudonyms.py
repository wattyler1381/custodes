from alpr_requests.models import Pseudonym


def _generate_pseudonyms() -> list[Pseudonym]:
    return [
        Pseudonym(
            name="William Morris",
            street="37 Kelmscott Road",
            city="Nowhere",
            state="ME",
            zip_code="04497",
            phone="555-555-5555",
            email="fake@email.com",
        ),
        Pseudonym(
            name="Wat Tyler",
            street="1 Peasants Lane",
            city="Kent",
            state="OH",
            zip_code="44240",
            phone="555-555-5555",
            email="fake@email.com",
        ),
        Pseudonym(
            name="John Ball",
            street="99 Revolt Street",
            city="Adamdalf",
            state="KY",
            zip_code="40003",
            phone="555-555-5555",
            email="fake@email.com",
        ),
    ]


def random_identity() -> Pseudonym:
    import random

    return random.choice(_generate_pseudonyms())
