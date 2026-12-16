import json
import unittest
from types import SimpleNamespace as NS
from app.agent.agent import chat
from app.services.employees import EmployeesService
from test_parity import MemoryRepository


def response(content=None, tool_calls=None, finish_reason="stop"):
    return NS(choices=[NS(message=NS(content=content, tool_calls=tool_calls), finish_reason=finish_reason)])


def call(name="get_employee_schedule", args='{"employe":"Marie Leroy"}'):
    return NS(id="call-1", function=NS(name=name, arguments=args))


class Provider:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def complete(self, **kwargs):
        self.requests.append(kwargs)
        return next(self.responses)


class Dispatcher:
    """Only the transport boundary is replaced; the employee handler runs unchanged."""
    repository = MemoryRepository()
    role, employee = "employee", "Marie Leroy"
    schemas = []

    def execute_json(self, name, args):
        if name != "get_employee_schedule":
            raise AssertionError("Unexpected tool")
        return json.dumps(EmployeesService(self.repository).handle_get_employee_schedule(**args))


class AgentLoop(unittest.TestCase):
    def test_leave_write_is_prepared_once_without_execution(self):
        class PreparingDispatcher(Dispatcher):
            def __init__(self):
                self.prepared = []

            def prepare_chat_json(self, name, args):
                self.prepared.append((name, args))
                return json.dumps({"succes": True, "confirmation_requise": True})

            def execute_json(self, name, args):
                raise AssertionError("Chat must not execute a leave write")

        args = json.dumps({"employe": "Marie Leroy", "date": "2025-03-20", "type_absence": "Congé payé"})
        provider = Provider([response(tool_calls=[call("create_absence", args), call("create_absence", args)],
                                      finish_reason="tool_calls"), response("Confirmez la demande.")])
        dispatcher = PreparingDispatcher()

        _, actions, _ = chat(provider, dispatcher, [], "Pose un congé")

        self.assertEqual(len(dispatcher.prepared), 1)
        self.assertEqual(len(actions), 2)
        self.assertTrue(all(action["resultat"]["confirmation_requise"] for action in actions))

    def test_tool_result_reaches_final_answer_and_history(self):
        provider = Provider([response(tool_calls=[call()], finish_reason="tool_calls"), response("Voici vos shifts.")])
        answer, actions, history = chat(provider, Dispatcher(), [], "Mes shifts ?")
        self.assertEqual(answer, "Voici vos shifts.")
        self.assertEqual(actions[0]["resultat"]["solde_conges"], 15)
        self.assertTrue(all(a["employe"] == "Marie Leroy" for a in actions[0]["resultat"]["mes_absences"]))
        self.assertEqual([m["role"] for m in history], ["user", "assistant"])
        tool_result = next(m for m in provider.requests[-1]["messages"] if m["role"] == "tool")
        self.assertEqual(json.loads(tool_result["content"])["employe"], "Marie Leroy")

    def test_malformed_arguments_never_execute(self):
        provider = Provider([response(tool_calls=[call(args="{bad")], finish_reason="tool_calls"), response("Arguments invalides")])
        _, actions, _ = chat(provider, Dispatcher(), [], "Test")
        self.assertFalse(actions[0]["resultat"]["succes"])

    def test_five_round_limit_forces_summary_without_tools(self):
        provider = Provider([response(tool_calls=[call()], finish_reason="tool_calls") for _ in range(5)] + [response("Résumé")])
        answer, actions, _ = chat(provider, Dispatcher(), [], "Mes shifts")
        self.assertIn("incomplète", answer)
        self.assertEqual(len(actions), 5)
        self.assertEqual(len(provider.requests), 6)
        self.assertNotIn("tools", provider.requests[-1])


if __name__ == '__main__':
    unittest.main()
