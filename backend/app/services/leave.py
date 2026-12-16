"""Migrated tools.py handlers; original business logic."""
from datetime import datetime
from copy import deepcopy
from app.services.base import Service

class LeaveService(Service):
    def handle_create_absence(self, employe: str, date: str, type_absence: str) -> dict:
        self.repository.lock()
        emp_info = next((e for e in self.employees if e["nom"].lower() == employe.lower()), None)
        if not emp_info:
            return {"succes": False, "erreur": f"Employé '{employe}' introuvable"}

        employe_nom = emp_info["nom"]
        store = self.repository.load_store()

        # Vérifier doublon
        existante = next(
            (a for a in store["absences"] if a["employe"] == employe_nom and a["date"] == date),
            None
        )
        if existante:
            return {"succes": False, "erreur": f"Absence déjà enregistrée le {date} (statut: {existante['statut']})"}

        # Vérifier solde depuis le STORE (pas data.py) — c'est la correction clé
        solde_actuel = store["employes_soldes"].get(employe_nom, 0)
        if type_absence == "Congé payé" and solde_actuel <= 0:
            return {"succes": False, "erreur": f"{employe_nom} n'a plus de congés (solde: {solde_actuel}j)"}

        nouvelle_absence = {
            "employe": employe_nom,
            "date": date,
            "type": type_absence,
            "statut": "En attente",
            "remplacant": None
        }
        store["absences"].append(nouvelle_absence)
        self.repository.log_action(store, "create_absence", nouvelle_absence)
        self.repository.save_store(store)

        return {
            "succes": True,
            "message": f"Demande créée pour {employe_nom} le {date} ({type_absence}). En attente de validation.",
            "absence": nouvelle_absence,
            "solde_restant": solde_actuel
        }

    def handle_approve_absence(self, employe: str, date: str) -> dict:
        """
        Approuve une absence :
        1. Trouve l'absence dans le store
        2. Si Congé payé → déduit 1 jour du solde dans le store
        3. Trouve le meilleur remplaçant via rules engine
        4. Envoie une notification au remplaçant
        5. Envoie une notification à l'employé absent (confirmation)
        """
        self.repository.lock()
        store = self.repository.load_store()

        absence = next(
            (a for a in store["absences"] if a["employe"] == employe and a["date"] == date),
            None
        )
        if not absence:
            return {"succes": False, "erreur": f"Aucune absence pour {employe} le {date}"}
        if absence["statut"] != "En attente":
            if absence["statut"] == "Validée":
                error = f"Déjà validée (remplaçant: {absence['remplacant']})"
            else:
                error = f"Impossible d'approuver une absence qui n'est pas en attente (statut : {absence['statut']})."
            return {"succes": False, "erreur": error}

        # ── ÉTAPE 1 : Déduction congés si Congé payé ──
        solde_apres = None
        if absence["type"] == "Congé payé":
            succes_deduction = self.repository.deduire_conge(store, employe, jours=1)
            if not succes_deduction:
                solde_actuel = store["employes_soldes"].get(employe, 0)
                return {
                    "succes": False,
                    "erreur": f"Impossible d'approuver : solde congés insuffisant ({solde_actuel}j)"
                }
            solde_apres = store["employes_soldes"][employe]

        # ── ÉTAPE 2 : Trouver le remplaçant ──
        try:
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            jours_fr = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
            jour = jours_fr[date_obj.weekday()]
        except Exception:
            jour = "lundi"

        suggestions = self.rules.suggest_replacement(employe, jour, "matin")
        remplacant = suggestions[0]["nom"] if suggestions else None

        # ── ÉTAPE 3 : Mettre à jour l'absence ──
        absence["statut"] = "Validée"
        absence["remplacant"] = remplacant

        # ── ÉTAPE 4 : Notifications ──
        # Notifier l'employé absent
        self.repository.add_notification(store, employe,
            f"Votre absence du {date} ({absence['type']}) a été approuvée."
            + (f" Solde congés restant : {solde_apres}j." if solde_apres is not None else ""),
            "success")

        # Notifier le remplaçant
        if remplacant:
            self.repository.add_notification(store, remplacant,
                f"Vous êtes désigné(e) remplaçant(e) de {employe} le {date} ({jour}).",
                "urgent")

        # Notifier toute l'équipe si pas de remplaçant trouvé
        if not remplacant:
            emp_info = next((e for e in self.employees if e["nom"] == employe), {})
            if emp_info.get("qualifie"):
                self.repository.add_notification(store, "TOUS",
                    f"URGENT: Aucun PDE disponible pour remplacer {employe} le {date}. Action requise.",
                    "urgent")

        self.repository.log_action(store, "approve_absence", {
            "employe": employe, "date": date,
            "remplacant": remplacant,
            "conge_deduit": absence["type"] == "Congé payé",
            "solde_apres": solde_apres
        })
        self.repository.save_store(store)

        msg = f"Absence de {employe} le {date} approuvée."
        if remplacant:
            msg += f" Remplaçant: {remplacant} (notifié)."
        if solde_apres is not None:
            msg += f" Solde congés restant: {solde_apres}j."
        if not remplacant:
            emp_info = next((e for e in self.employees if e["nom"] == employe), {})
            msg += " ⚠️ Aucun remplaçant disponible — action requise." if emp_info.get("qualifie") else " Aucun remplaçant disponible."

        return {
            "succes": True,
            "message": msg,
            "absence": absence,
            "remplacant": remplacant,
            "solde_apres_deduction": solde_apres
        }

    def handle_reject_absence(self, employe: str, date: str, motif: str = "") -> dict:
        """
        Rejette une absence.
        Si le congé avait déjà été déduit (cas rare), le restitue.
        Notifie l'employé du refus avec le motif.
        """
        self.repository.lock()
        store = self.repository.load_store()

        absence = next(
            (a for a in store["absences"] if a["employe"] == employe and a["date"] == date),
            None
        )
        if not absence:
            return {"succes": False, "erreur": f"Aucune absence pour {employe} le {date}"}
        if absence["statut"] != "En attente":
            return {
                "succes": False,
                "erreur": f"Impossible de rejeter une absence qui n'est pas en attente (statut : {absence['statut']}).",
            }

        absence["statut"] = "Refusée"
        if motif:
            absence["motif_refus"] = motif

        # Notifier l'employé
        msg_notif = f"Votre demande d'absence du {date} a été refusée."
        if motif:
            msg_notif += f" Motif : {motif}."
        self.repository.add_notification(store, employe, msg_notif, "warning")

        self.repository.log_action(store, "reject_absence", {"employe": employe, "date": date, "motif": motif})
        self.repository.save_store(store)

        msg = f"Absence de {employe} le {date} refusée."
        if motif:
            msg += f" Motif: {motif}."
        msg += " Employé notifié."
        return {"succes": True, "message": msg, "absence": absence}

    def handle_get_absences(self, statut: str = None) -> dict:
        store = self.repository.load_store()
        absences = store["absences"]
        if statut:
            absences = [a for a in absences if a["statut"] == statut]
        return {"absences": absences, "total": len(absences)}

