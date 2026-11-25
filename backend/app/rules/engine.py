"""Migrated Rulesengine.py: original calculations with explicit input state."""
from datetime import datetime

HEURES_LEGALES_SEMAINE = 35
MAX_HEURES_JOUR = 10
CONGES_MIN_ANNUELS = 25
JOURS_OUVERTURE = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
JOURS_REPOS_OBLIGATOIRES = ["dimanche"]
DUREE_SHIFT_MATIN = 4
DUREE_SHIFT_APRES_MIDI = 4

class RulesEngine:
    def __init__(self, employees, planning, absences, metrics, pharmacy):
        self.employees = employees
        self.planning = planning
        self.absences = absences
        self.metrics = metrics
        self.pharmacy = pharmacy

    def _violation(self, code: str, message: str, niveau: str, details: dict = None) -> dict:
        """Crée une violation structurée."""
        return {
            "type": "violation",
            "code": code,
            "message": message,
            "niveau": niveau,          # "rouge" | "orange" | "vert"
            "details": details or {},
            "timestamp": datetime.now().isoformat()
        }

    def _ok(self, code: str, message: str, details: dict = None) -> dict:
        """Crée un résultat de conformité positif."""
        return {
            "type": "ok",
            "code": code,
            "message": message,
            "niveau": "vert",
            "details": details or {},
            "timestamp": datetime.now().isoformat()
        }

    def check_pde_presence(self) -> list[dict]:
        """
        Vérifie qu'un pharmacien diplômé d'État (PDE) est présent
        à chaque créneau d'ouverture (matin et après-midi).
        Règle OBLIGATOIRE selon le Code de la Santé Publique.
        """
        results = []
        pde_noms = {e["nom"] for e in self.employees if e["qualifie"]}

        for jour, shifts in self.planning.items():
            for shift, employes in shifts.items():
                pde_presents = [e for e in employes if e in pde_noms]

                if not pde_presents:
                    results.append(self._violation(
                        code="PDE_ABSENT",
                        message=f"Aucun pharmacien diplômé (PDE) présent le {jour} — {shift.replace('_', ' ')}",
                        niveau="rouge",
                        details={"jour": jour, "shift": shift, "equipe_presente": employes}
                    ))
                else:
                    results.append(self._ok(
                        code="PDE_PRESENT",
                        message=f"PDE présent le {jour} — {shift.replace('_', ' ')} : {', '.join(pde_presents)}",
                        details={"jour": jour, "shift": shift, "pde": pde_presents}
                    ))

        return results

    def check_heures_semaine(self) -> list[dict]:
        """
        Vérifie que chaque employé ne dépasse pas 35h/semaine contractuelles
        et que les heures planifiées sont cohérentes avec leur contrat.
        """
        results = []

        # Calculer les shifts planifiés par employé cette semaine
        shifts_par_employe: dict[str, int] = {}
        for jour, shifts in self.planning.items():
            for shift, employes in shifts.items():
                for nom in employes:
                    shifts_par_employe[nom] = shifts_par_employe.get(nom, 0) + 1

        heures_par_employe = {nom: count * 4 for nom, count in shifts_par_employe.items()}

        for employe in self.employees:
            nom = employe["nom"]
            heures_planifiees = heures_par_employe.get(nom, 0)
            heures_contrat = employe["heures_semaine"]

            if heures_planifiees > HEURES_LEGALES_SEMAINE:
                results.append(self._violation(
                    code="DEPASSEMENT_HEURES",
                    message=f"{nom} dépasse la durée légale : {heures_planifiees}h planifiées (max {HEURES_LEGALES_SEMAINE}h)",
                    niveau="rouge",
                    details={"employe": nom, "heures_planifiees": heures_planifiees, "limite": HEURES_LEGALES_SEMAINE}
                ))
            elif heures_planifiees < heures_contrat * 0.8:
                results.append(self._violation(
                    code="SOUS_PLANIFIE",
                    message=f"{nom} est sous-planifié : {heures_planifiees}h sur {heures_contrat}h contractuelles",
                    niveau="orange",
                    details={"employe": nom, "heures_planifiees": heures_planifiees, "heures_contrat": heures_contrat}
                ))
            else:
                results.append(self._ok(
                    code="HEURES_OK",
                    message=f"{nom} : {heures_planifiees}h planifiées — conforme",
                    details={"employe": nom, "heures_planifiees": heures_planifiees}
                ))

        return results

    def check_absences_couvertes(self) -> list[dict]:
        """
        Vérifie que chaque absence enregistrée a un remplaçant assigné
        et que ce remplaçant est disponible et qualifié si nécessaire.
        """
        results = []

        employe_map = {e["nom"]: e for e in self.employees}

        for absence in self.absences:
            nom = absence["employe"]
            remplacant = absence["remplacant"]
            date_absence = absence["date"]
            statut = absence["statut"]

            employe_absent = employe_map.get(nom, {})
            est_pde = employe_absent.get("qualifie", False)

            if remplacant is None:
                results.append(self._violation(
                    code="ABSENCE_NON_COUVERTE",
                    message=f"{nom} absent(e) le {date_absence} ({absence['type']}) — aucun remplaçant assigné",
                    niveau="rouge",
                    details={
                        "employe": nom,
                        "date": date_absence,
                        "type_absence": absence["type"],
                        "statut": statut,
                        "pde_requis": est_pde
                    }
                ))
            else:
                # Vérifier que le remplaçant est qualifié si l'absent est PDE
                remplacant_info = employe_map.get(remplacant, {})
                remplacant_qualifie = remplacant_info.get("qualifie", False)

                if est_pde and not remplacant_qualifie:
                    results.append(self._violation(
                        code="REMPLACANT_NON_QUALIFIE",
                        message=f"Remplacement invalide : {remplacant} n'est pas PDE pour remplacer {nom} (PDE) le {date_absence}",
                        niveau="rouge",
                        details={"employe_absent": nom, "remplacant": remplacant, "date": date_absence}
                    ))
                else:
                    results.append(self._ok(
                        code="ABSENCE_COUVERTE",
                        message=f"Absence de {nom} le {date_absence} couverte par {remplacant}",
                        details={"employe": nom, "remplacant": remplacant, "date": date_absence}
                    ))

        return results

    def check_conges_payes(self) -> list[dict]:
        """
        Vérifie que chaque employé dispose d'un solde de congés payés
        suffisant et signale les soldes critiquement bas.
        """
        results = []

        for employe in self.employees:
            solde = employe["jours_conge_restants"]
            nom = employe["nom"]

            if solde == 0:
                results.append(self._violation(
                    code="CONGES_EPUISES",
                    message=f"{nom} n'a plus de jours de congés disponibles",
                    niveau="rouge",
                    details={"employe": nom, "solde": solde}
                ))
            elif solde <= 3:
                results.append(self._violation(
                    code="CONGES_CRITIQUES",
                    message=f"{nom} a un solde de congés très bas : {solde} jour(s) restant(s)",
                    niveau="orange",
                    details={"employe": nom, "solde": solde}
                ))
            else:
                results.append(self._ok(
                    code="CONGES_OK",
                    message=f"{nom} : {solde} jour(s) de congés restants",
                    details={"employe": nom, "solde": solde}
                ))

        return results

    def check_disponibilites(self) -> list[dict]:
        """
        Vérifie que les employés ne sont pas planifiés sur des jours
        où ils ne sont pas disponibles selon leurs préférences déclarées.
        """
        results = []
        employe_map = {e["nom"]: e for e in self.employees}

        for jour, shifts in self.planning.items():
            tous_employes_jour = set()
            for shift_employes in shifts.values():
                tous_employes_jour.update(shift_employes)

            for nom in tous_employes_jour:
                employe = employe_map.get(nom)
                if not employe:
                    continue
                if jour not in employe["disponibilites"]:
                    results.append(self._violation(
                        code="HORS_DISPONIBILITE",
                        message=f"{nom} planifié(e) le {jour} mais non disponible ce jour",
                        niveau="orange",
                        details={"employe": nom, "jour": jour, "disponibilites": employe["disponibilites"]}
                    ))

        return results

    def check_taux_couverture(self) -> list[dict]:
        """
        Vérifie que le taux de couverture hebdomadaire est acceptable (≥ 90%).
        """
        taux = self.metrics["taux_couverture"]

        if taux < 85:
            return [self._violation(
                code="COUVERTURE_CRITIQUE",
                message=f"Taux de couverture critique : {taux}% (seuil minimum : 85%)",
                niveau="rouge",
                details={"taux": taux, "seuil": 85}
            )]
        elif taux < 95:
            return [self._violation(
                code="COUVERTURE_INSUFFISANTE",
                message=f"Taux de couverture insuffisant : {taux}% (recommandé : ≥ 95%)",
                niveau="orange",
                details={"taux": taux, "seuil_recommande": 95}
            )]
        else:
            return [self._ok(
                code="COUVERTURE_OK",
                message=f"Taux de couverture satisfaisant : {taux}%",
                details={"taux": taux}
            )]

    def run_full_compliance_check(self) -> dict:
        """
        Lance toutes les règles et retourne un rapport de conformité complet.
        C'est la fonction principale à appeler depuis le chatbot ou l'UI.
        """
        all_results = []
        all_results += self.check_pde_presence()
        all_results += self.check_heures_semaine()
        all_results += self.check_absences_couvertes()
        all_results += self.check_conges_payes()
        all_results += self.check_disponibilites()
        all_results += self.check_taux_couverture()

        violations_rouge = [r for r in all_results if r["niveau"] == "rouge" and r["type"] == "violation"]
        violations_orange = [r for r in all_results if r["niveau"] == "orange" and r["type"] == "violation"]
        conformes = [r for r in all_results if r["type"] == "ok"]

        score = round((len(conformes) / len(all_results)) * 100) if all_results else 100

        return {
            "rapport": {
                "pharmacie": self.pharmacy["nom"],
                "date_analyse": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "score_conformite": score,
                "total_verifications": len(all_results),
                "violations_critiques": len(violations_rouge),
                "violations_mineures": len(violations_orange),
                "conformes": len(conformes),
            },
            "violations_critiques": violations_rouge,
            "violations_mineures": violations_orange,
            "points_conformes": conformes,
            "toutes_verifications": all_results
        }

    def get_summary_for_chatbot(self) -> str:
        """
        Retourne un résumé textuel du rapport de conformité,
        prêt à être injecté dans le contexte du chatbot.
        """
        rapport = self.run_full_compliance_check()
        r = rapport["rapport"]

        lignes = [
            f"=== RAPPORT DE CONFORMITÉ RH — {r['pharmacie']} ===",
            f"Date : {r['date_analyse']}",
            f"Score de conformité : {r['score_conformite']}%",
            f"Vérifications : {r['total_verifications']} | ✅ {r['conformes']} OK | 🔴 {r['violations_critiques']} critiques | 🟠 {r['violations_mineures']} mineures",
            ""
        ]

        if rapport["violations_critiques"]:
            lignes.append("🔴 VIOLATIONS CRITIQUES :")
            for v in rapport["violations_critiques"]:
                lignes.append(f"  [{v['code']}] {v['message']}")
            lignes.append("")

        if rapport["violations_mineures"]:
            lignes.append("🟠 VIOLATIONS MINEURES :")
            for v in rapport["violations_mineures"]:
                lignes.append(f"  [{v['code']}] {v['message']}")
            lignes.append("")

        return "\n".join(lignes)

    def suggest_replacement(self, employe_absent: str, jour: str, shift: str) -> list[dict]:
        """
        Suggère des remplaçants disponibles pour un employé absent
        un jour et shift donnés.

        Args:
            employe_absent: Nom de l'employé absent
            jour: Jour de la semaine (ex: "lundi")
            shift: "matin" ou "apres_midi"

        Returns:
            Liste de remplaçants potentiels triés par priorité
        """
        absent_info = next((e for e in self.employees if e["nom"] == employe_absent), None)
        if not absent_info:
            return []

        besoin_pde = absent_info["qualifie"]

        # Qui est déjà planifié ce jour-là ?
        deja_planifies = set()
        if jour in self.planning:
            for s, employes in self.planning[jour].items():
                deja_planifies.update(employes)

        suggestions = []
        for employe in self.employees:
            if employe["nom"] == employe_absent:
                continue
            if employe["nom"] in deja_planifies:
                continue
            if jour not in employe["disponibilites"]:
                continue
            if besoin_pde and not employe["qualifie"]:
                continue

            # Score de priorité
            score = 0
            if employe["qualifie"]:
                score += 10
            if employe["jours_conge_restants"] > 5:
                score += 5
            if len(employe["disponibilites"]) >= 5:
                score += 3

            suggestions.append({
                "nom": employe["nom"],
                "role": employe["role"],
                "score_priorite": score,
                "jours_conge_restants": employe["jours_conge_restants"],
                "disponibilites": employe["disponibilites"]
            })

        return sorted(suggestions, key=lambda x: x["score_priorite"], reverse=True)

