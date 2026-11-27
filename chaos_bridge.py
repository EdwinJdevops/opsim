"""Chaos Toolkit Python providers. The trusted harness supplies a local fixture."""
from lab import apply_repair, assess_recovery, inject_failure

state = {}


def contract_probe():
    fixture = state["fixture"]
    if not state.get("injected"):
        return all(fixture.checks()[0].values())
    report = assess_recovery(fixture, state["strategy"])
    state["report"] = report
    return report["recovery_contract_pass"]


def inject():
    inject_failure(state["fixture"])
    state["injected"] = True
    return {"fault_confirmed": True}


def repair():
    apply_repair(state["fixture"], state["strategy"])
    return {"repair": state["strategy"]}


def cleanup():
    state["fixture"].stop()
    return {"fixture_stopped": True}
