def dashboard(repository):
    meta, employees = repository.metadata(), repository.employees()
    planning = repository.planning("baseline")
    return {"pharmacy": meta["pharmacy"], "metrics": meta["metrics"], "employees": len(employees),
            "pde": sum(e["qualifie"] for e in employees),
            "compliance_score": repository.rules().run_full_compliance_check()["rapport"]["score_conformite"],
            "staffing": [{"jour": j, "matin": len(s["matin"]), "apres_midi": len(s["apres_midi"])} for j, s in planning.items()]}
