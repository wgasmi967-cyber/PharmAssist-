"""Original data.py context formatting, with explicit database inputs."""
import json

def build_context(PHARMACIE, EMPLOYES, PLANNING_SEMAINE, ABSENCES, ALERTES, METRIQUES):
    """Retourne toutes les données sous forme de texte pour l'agent IA"""
    return f"\n    PHARMACIE: {PHARMACIE['nom']} — {PHARMACIE['ville']}\n    HORAIRES: {PHARMACIE['horaires']}\n    \n    ÉQUIPE ({len(EMPLOYES)} employés):\n    {json.dumps(EMPLOYES, ensure_ascii=False, indent=2)}\n    \n    PLANNING SEMAINE EN COURS:\n    {json.dumps(PLANNING_SEMAINE, ensure_ascii=False, indent=2)}\n    \n    ABSENCES:\n    {json.dumps(ABSENCES, ensure_ascii=False, indent=2)}\n    \n    ALERTES ACTIVES:\n    {json.dumps(ALERTES, ensure_ascii=False, indent=2)}\n    \n    MÉTRIQUES:\n    {json.dumps(METRIQUES, ensure_ascii=False, indent=2)}\n    \n    RÈGLES LÉGALES (Convention Collective Pharmacie — IDCC 1996):\n    - Durée légale: 35h/semaine, max 10h/jour\n    - Un pharmacien diplômé d'État (PDE) OBLIGATOIRE à tout moment d'ouverture\n    - Repos hebdomadaire obligatoire (dimanche)\n    - Congés payés: 25 jours ouvrés/an minimum\n    "
