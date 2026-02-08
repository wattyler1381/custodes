class Department:
    def __init__(
        self,
        name: str,
        street: str = "",
        city: str = "",
        state: str = "",
        zip_code: str = "",
        request_method: str = "",
    ):
        self.name = name
        self.street = street
        self.city = city
        self.state = state
        self.zip_code = zip_code
        self.request_method = request_method

    @property
    def address(self) -> str:
        return (
            f"{self.name}  \n{self.street}  \n{self.city}, {self.state} {self.zip_code}"
        )

    @property
    def valid(self) -> bool:
        return bool(
            self.name and self.street and self.city and self.state and self.zip_code
        )


class Requester:
    def __init__(
        self,
        name: str,
        street: str = "",
        city: str = "",
        state: str = "",
        zip_code: str = "",
        email: str = "",
        phone: str = "",
        anonymous: bool = False,
    ):
        self.name = name
        self.street = street
        self.city = city
        self.state = state
        self.zip_code = zip_code
        self.email = email
        self.phone = phone
        self.anonymous = anonymous

    @property
    def address(self) -> str:
        if self.anonymous:
            return f"{self.name}  \nUnited States of America"
        return (
            f"{self.name}  \n{self.street}  \n{self.city}, {self.state} {self.zip_code}"
        )

    @property
    def signature(self) -> str:
        res = self.name
        if self.email:
            res += f"  \nEmail: {self.email}"
        if self.phone:
            res += f"  \nPhone: {self.phone}"
        return res


class Pseudonym(Requester):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.anonymous = True
