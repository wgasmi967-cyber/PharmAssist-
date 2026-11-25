"""Unchanged store helper behavior, used by the SQL repository."""
from datetime import datetime

class StoreHelpers:
    def get_solde_conges(self, nom: str) -> int:
        """Retourne le solde de congés actuel d'un employé depuis le store."""
        store = self.load_store()
        return store["employes_soldes"].get(nom, 0)

    def deduire_conge(self, store: dict, nom: str, jours: int = 1) -> bool:
        """
        Déduit `jours` du solde de congés de l'employé dans le store.
        Retourne True si la déduction a réussi, False si solde insuffisant.
        """
        solde_actuel = store["employes_soldes"].get(nom, 0)
        if solde_actuel < jours:
            return False
        store["employes_soldes"][nom] = solde_actuel - jours
        return True

    def restituer_conge(self, store: dict, nom: str, jours: int = 1):
        """Restitue `jours` au solde de congés (utilisé lors d'un rejet ou annulation)."""
        store["employes_soldes"][nom] = store["employes_soldes"].get(nom, 0) + jours

    def add_notification(self, store: dict, destinataire: str, message: str, type_notif: str = "info"):
        """
        Ajoute une notification pour un employé ou pour tous ("TOUS").
        type_notif: "info" | "warning" | "success" | "urgent"
        """
        store["notifications"].append({
            "id": len(store["notifications"]) + 1,
            "destinataire": destinataire,   # nom employé ou "TOUS"
            "message": message,
            "type": type_notif,
            "timestamp": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "lu": False
        })

    def get_notifications(self, nom: str) -> list:
        """Retourne les notifications d'un employé (les siennes + celles pour TOUS)."""
        store = self.load_store()
        return [
            n for n in store["notifications"]
            if n["destinataire"] == nom or n["destinataire"] == "TOUS"
        ]

    def mark_notifications_read(self, nom: str):
        """Marque toutes les notifications d'un employé comme lues."""
        store = self.load_store()
        for n in store["notifications"]:
            if n["destinataire"] == nom or n["destinataire"] == "TOUS":
                n["lu"] = True
        self.save_store(store)

    def log_action(self, store: dict, action: str, details: dict):
        store["historique_actions"].append({
            "timestamp": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "action": action,
            "details": details
        })
        self.save_store(store)

