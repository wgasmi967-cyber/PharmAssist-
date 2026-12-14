"""Migrated tools.py handlers; original business logic."""
from datetime import datetime
from copy import deepcopy
from app.services.base import Service

class EmployeesService(Service):
    def handle_get_employee_schedule(self, employe: str) -> dict:
        """
        Retourne uniquement les shifts d'un employé pour la semaine.
        Utilisé par la vue employé — ne retourne PAS le planning complet.
        """
        if hasattr(self.repository, "employee_schedule"):
            return self.repository.employee_schedule(employe)
        emp_info = next((e for e in self.employees if e["nom"].lower() == employe.lower()), None)
        if not emp_info:
            return {"succes": False, "erreur": f"Employé '{employe}' introuvable"}

        employe_nom = emp_info["nom"]
        store = self.repository.load_store()
        planning = store["planning"]
        jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]

        mes_shifts = []
        for jour in jours:
            matin = employe_nom in planning.get(jour, {}).get("matin", [])
            am    = employe_nom in planning.get(jour, {}).get("apres_midi", [])
            if matin and am:
                mes_shifts.append({"jour": jour, "shift": "Journée complète (Matin + Après-midi)"})
            elif matin:
                mes_shifts.append({"jour": jour, "shift": "Matin"})
            elif am:
                mes_shifts.append({"jour": jour, "shift": "Après-midi"})

        solde = store["employes_soldes"].get(employe_nom, 0)
        absences_employe = [a for a in store["absences"] if a["employe"] == employe_nom]

        return {
            "succes": True,
            "employe": employe_nom,
            "role": emp_info["role"],
            "shifts_semaine": mes_shifts,
            "total_shifts": len(mes_shifts),
            "solde_conges": solde,
            "mes_absences": absences_employe
        }

    def handle_get_notifications(self, employe: str) -> dict:
        if hasattr(self.repository, "employee_notifications"):
            return self.repository.employee_notifications(employe)
        emp_info = next((e for e in self.employees if e["nom"].lower() == employe.lower()), None)
        if not emp_info:
            return {"succes": False, "erreur": f"Employé '{employe}' introuvable"}

        notifications = self.repository.get_notifications(emp_info["nom"])
        non_lues = [n for n in notifications if not n["lu"]]
        return {
            "succes": True,
            "employe": emp_info["nom"],
            "notifications": notifications,
            "non_lues": len(non_lues)
        }

