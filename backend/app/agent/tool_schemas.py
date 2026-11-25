"""Original twelve JSON tool schemas from tools.py."""
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_planning",
            "description": "Retourne le planning de la semaine en cours. Peut filtrer par jour.",
            "parameters": {
                "type": "object",
                "properties": {
                    "jour": {
                        "type": "string",
                        "description": "Jour optionnel. Si absent, retourne toute la semaine.",
                        "enum": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "modify_planning",
            "description": "Ajoute ou retire un employé d'un shift (matin ou apres_midi) d'un jour donné.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employe": {"type": "string", "description": "Nom complet de l'employé"},
                    "jour": {
                        "type": "string",
                        "enum": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
                    },
                    "shift": {"type": "string", "enum": ["matin", "apres_midi"]},
                    "action": {"type": "string", "enum": ["ajouter", "retirer"]}
                },
                "required": ["employe", "jour", "shift", "action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_planning",
            "description": "Génère automatiquement un planning valide (PDE obligatoire, disponibilités, 35h max).",
            "parameters": {
                "type": "object",
                "properties": {
                    "remplacer_existant": {
                        "type": "boolean",
                        "description": "Si true, remplace le planning actuel. Si false, retourne seulement une proposition."
                    }
                },
                "required": ["remplacer_existant"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_absence",
            "description": "Enregistre une nouvelle demande d'absence pour un employé.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employe": {"type": "string"},
                    "date": {"type": "string", "description": "Format YYYY-MM-DD"},
                    "type_absence": {
                        "type": "string",
                        "enum": ["Maladie", "Congé payé", "Congé sans solde", "Formation", "Autre"]
                    }
                },
                "required": ["employe", "date", "type_absence"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "approve_absence",
            "description": "Approuve une absence, déduit les congés si applicable, notifie le remplaçant.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employe": {"type": "string"},
                    "date": {"type": "string", "description": "Format YYYY-MM-DD"}
                },
                "required": ["employe", "date"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "reject_absence",
            "description": "Rejette une demande d'absence et restitue les congés si déjà déduits.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employe": {"type": "string"},
                    "date": {"type": "string", "description": "Format YYYY-MM-DD"},
                    "motif": {"type": "string", "description": "Raison du refus (optionnel)"}
                },
                "required": ["employe", "date"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_absences",
            "description": "Retourne la liste des absences, filtrable par statut.",
            "parameters": {
                "type": "object",
                "properties": {
                    "statut": {
                        "type": "string",
                        "enum": ["En attente", "Validée", "Refusée"]
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_compliance_check",
            "description": "Lance le moteur de règles et retourne le rapport de conformité IDCC 1996.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "save_planning_as_reference",
            "description": "Sauvegarde le planning de la semaine courante comme planning de référence récurrent. Ce planning pourra être réappliqué chaque semaine.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "apply_reference_planning",
            "description": "Applique le planning de référence à la semaine courante. Utile pour réinitialiser la semaine avec le planning habituel.",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee_schedule",
            "description": "Retourne les shifts d'un employé pour la semaine en cours. Utilisé pour la vue employé.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employe": {"type": "string", "description": "Nom complet de l'employé"}
                },
                "required": ["employe"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_notifications",
            "description": "Récupère les notifications destinées à un employé.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employe": {"type": "string", "description": "Nom complet de l'employé"}
                },
                "required": ["employe"]
            }
        }
    }
]
