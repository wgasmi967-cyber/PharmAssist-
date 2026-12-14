"""Dependencies loaded only when a business operation needs them."""
from functools import cached_property


class Service:
    def __init__(self, repository):
        self.repository = repository

    @cached_property
    def employees(self):
        return self.repository.employees()

    @cached_property
    def rules(self):
        return self.repository.rules()
