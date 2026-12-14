"""Migrated tools.py handlers; original business logic."""
from datetime import datetime
from copy import deepcopy
from app.services.base import Service

class PlanningService(Service):
    def handle_get_planning(self, jour: str = None) -> dict:
        store = self.repository.load_store()
        planning = store["planning"]
        if jour:
            return {"jour": jour, "planning": planning.get(jour, {})}
        return {"planning": planning}

    def handle_modify_planning(self, employe: str, jour: str, shift: str, action: str) -> dict:
        self.repository.lock()
        emp_info = next((e for e in self.employees if e["nom"].lower() == employe.lower()), None)
        if not emp_info:
            return {"succes": False, "erreur": f"Employé '{employe}' introuvable. Disponibles: {[e['nom'] for e in self.employees]}"}

        employe_nom = emp_info["nom"]
        store = self.repository.load_store()
        planning = store["planning"]

        if jour not in planning:
            planning[jour] = {"matin": [], "apres_midi": []}
        if shift not in planning[jour]:
            planning[jour][shift] = []

        equipe = planning[jour][shift]
        pde_noms = {e["nom"] for e in self.employees if e["qualifie"]}

        if action == "ajouter":
            if employe_nom in equipe:
                return {"succes": False, "erreur": f"{employe_nom} est déjà planifié(e) le {jour} {shift}"}
            if jour not in emp_info["disponibilites"]:
                return {"succes": False, "erreur": f"{employe_nom} n'est pas disponible le {jour}"}
            equipe.append(employe_nom)
            # Notifier l'employé
            self.repository.add_notification(store, employe_nom,
                f"Vous avez été ajouté(e) au planning : {jour} {shift.replace('_',' ')}.",
                "info")
            self.repository.log_action(store, "modify_planning", {"action": "ajouter", "employe": employe_nom, "jour": jour, "shift": shift})
            self.repository.save_store(store)
            return {"succes": True, "message": f"{employe_nom} ajouté(e) le {jour} {shift}", "equipe": equipe}

        elif action == "retirer":
            if employe_nom not in equipe:
                return {"succes": False, "erreur": f"{employe_nom} n'est pas planifié(e) le {jour} {shift}"}
            # Garde-fou PDE : refuser si c'est le dernier PDE du shift
            if employe_nom in pde_noms:
                autres_pde = [e for e in equipe if e in pde_noms and e != employe_nom]
                if not autres_pde:
                    return {
                        "succes": False,
                        "erreur": f"VIOLATION CRITIQUE: {employe_nom} est le seul PDE le {jour} {shift}. Assignez d'abord un remplaçant PDE."
                    }
            equipe.remove(employe_nom)
            self.repository.add_notification(store, employe_nom,
                f"Votre shift du {jour} {shift.replace('_',' ')} a été modifié.",
                "warning")
            self.repository.log_action(store, "modify_planning", {"action": "retirer", "employe": employe_nom, "jour": jour, "shift": shift})
            self.repository.save_store(store)
            return {"succes": True, "message": f"{employe_nom} retiré(e) du {jour} {shift}", "equipe": equipe}

        return {"succes": False, "erreur": "Action invalide"}

    def handle_generate_planning(self, remplacer_existant: bool) -> dict:
        if remplacer_existant:
            self.repository.lock()
        jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
        pde = [e for e in self.employees if e["qualifie"]]
        preparateurs = [e for e in self.employees if not e["qualifie"]]
        planning_genere = {}
        compteur_shifts = {e["nom"]: 0 for e in self.employees}
        max_shifts = {e["nom"]: (e["heures_semaine"] // 4) for e in self.employees}

        for jour in jours:
            planning_genere[jour] = {"matin": [], "apres_midi": []}
            for shift in ["matin", "apres_midi"]:
                pde_dispo = [
                    e for e in pde
                    if jour in e["disponibilites"]
                    and compteur_shifts[e["nom"]] < max_shifts[e["nom"]]
                ]
                if not pde_dispo:
                    planning_genere[jour][shift].append("⚠️ AUCUN PDE DISPONIBLE")
                    continue
                pde_choisi = min(pde_dispo, key=lambda e: compteur_shifts[e["nom"]])
                planning_genere[jour][shift].append(pde_choisi["nom"])
                compteur_shifts[pde_choisi["nom"]] += 1

                preps_dispo = [
                    e for e in preparateurs
                    if jour in e["disponibilites"]
                    and compteur_shifts[e["nom"]] < max_shifts[e["nom"]]
                    and e["nom"] not in planning_genere[jour][shift]
                ]
                preps_dispo.sort(key=lambda e: compteur_shifts[e["nom"]])
                nb_preps = 1 if jour == "mercredi" else 2
                for prep in preps_dispo[:nb_preps]:
                    planning_genere[jour][shift].append(prep["nom"])
                    compteur_shifts[prep["nom"]] += 1

        if remplacer_existant:
            store = self.repository.load_store()
            store["planning"] = planning_genere
            # Notifier toute l'équipe
            self.repository.add_notification(store, "TOUS",
                "Le planning de la semaine vient d'être mis à jour. Consultez vos shifts.",
                "info")
            self.repository.log_action(store, "generate_planning", {"remplace": True, "shifts_par_employe": compteur_shifts})
            self.repository.save_store(store)
            return {
                "succes": True,
                "message": "Planning généré et sauvegardé. L'équipe a été notifiée.",
                "planning": planning_genere,
                "shifts_par_employe": compteur_shifts
            }
        return {
            "succes": True,
            "message": "Proposition de planning (non sauvegardée). Confirmez pour l'appliquer.",
            "planning": planning_genere,
            "shifts_par_employe": compteur_shifts
        }

    def handle_save_planning_as_reference(self) -> dict:
        """
        Sauvegarde le planning courant comme planning de référence.
        Ce planning servira de base pour les semaines récurrentes.
        """
        self.repository.lock()
        store = self.repository.load_store()
        store["planning_reference"] = deepcopy(store["planning"])
        self.repository.log_action(store, "save_planning_reference", {
            "jours_couverts": list(store["planning_reference"].keys())
        })
        self.repository.save_store(store)
        return {
            "succes": True,
            "message": "Planning actuel sauvegardé comme référence récurrente. "
                       "Utilisez 'apply_reference_planning' chaque début de semaine pour l'appliquer.",
            "jours_couverts": list(store["planning_reference"].keys())
        }

    def handle_apply_reference_planning(self) -> dict:
        """
        Applique le planning de référence à la semaine courante.
        C'est l'équivalent de 'copier la semaine dernière'.
        """
        self.repository.lock()
        store = self.repository.load_store()

        if not store.get("planning_reference"):
            return {
                "succes": False,
                "erreur": "Aucun planning de référence enregistré. "
                          "Utilisez 'save_planning_as_reference' d'abord."
            }

        store["planning"] = deepcopy(store["planning_reference"])
        self.repository.add_notification(store, "TOUS",
            "Le planning de la semaine a été réinitialisé avec le planning habituel.",
            "info")
        self.repository.log_action(store, "apply_reference_planning", {
            "jours_appliques": list(store["planning"].keys())
        })
        self.repository.save_store(store)

        return {
            "succes": True,
            "message": "Planning de référence appliqué à la semaine courante. Équipe notifiée.",
            "planning": store["planning"]
        }

