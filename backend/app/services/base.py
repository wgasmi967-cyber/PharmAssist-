"""Injected dependencies shared by migrated services."""
class Service:
    def __init__(self, repository):
        self.repository = repository
        self.employees = repository.employees()
        self.rules = repository.rules()
