"""Migrated agent.py loop: five tool rounds, then a final summary."""
import json
from app.agent.prompts import Prompts
from app.services.dispatch import needs_chat_confirmation


def chat(provider, dispatcher, history, message):
    prompts = Prompts(dispatcher.repository)
    system = (prompts._build_manager_prompt() if dispatcher.role == "manager"
              else prompts._build_employee_prompt(dispatcher.employee))
    history = [{"role": m["role"], "content": str(m.get("content", ""))[:8000]}
               for m in history[-12:] if m.get("role") in {"user", "assistant"}]
    history += [{"role": "user", "content": message}]
    messages = [{"role": "system", "content": system}] + history
    actions = []
    executed = {}
    for _ in range(5):
        response = provider.complete(messages=messages, tools=dispatcher.schemas, tool_choice="auto",
                                     max_tokens=2048, temperature=0.3)
        choice = response.choices[0]
        result = choice.message
        if choice.finish_reason == "stop" or not result.tool_calls:
            answer = result.content or ""
            return answer, actions, history + [{"role": "assistant", "content": answer}]
        messages.append({"role": "assistant", "content": result.content, "tool_calls": [
            {"id": tc.id, "type": "function", "function": {"name": tc.function.name,
             "arguments": tc.function.arguments}} for tc in result.tool_calls]})
        for call in result.tool_calls:
            if len(actions) >= 20:
                answer = "Limite d'exécution atteinte. La demande peut être incomplète; consultez les actions effectuées."
                return answer, actions, history + [{"role": "assistant", "content": answer}]
            try:
                args = json.loads(call.function.arguments)
                if not isinstance(args, dict):
                    raise ValueError("Expected object")
                key = (call.function.name, json.dumps(args, sort_keys=True))
                writes = {"modify_planning", "create_absence", "approve_absence", "reject_absence",
                          "save_planning_as_reference", "apply_reference_planning", "create_shift_exchange",
                          "prepare_attendance_action"}
                mutating = call.function.name in writes or (call.function.name == "generate_planning" and args.get("remplacer_existant"))
                if mutating and key in executed:
                    tool_result = executed[key]
                else:
                    if needs_chat_confirmation(call.function.name, args):
                        tool_result = dispatcher.prepare_chat_json(call.function.name, args)
                    else:
                        tool_result = dispatcher.execute_json(call.function.name, args)
                    if mutating:
                        executed[key] = tool_result
            except (json.JSONDecodeError, TypeError, ValueError):
                args = {}
                tool_result = json.dumps({"succes": False, "erreur": "Arguments JSON invalides"})
            actions.append({"outil": call.function.name, "arguments": args, "resultat": json.loads(tool_result)})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": tool_result})
    messages.append({"role": "user", "content": "Résume les actions effectuées."})
    final = provider.complete(messages=messages, max_tokens=1024, temperature=0.3)
    answer = "Limite de cinq tours atteinte; tâche potentiellement incomplète.\n" + (final.choices[0].message.content or "")
    return answer, actions, history + [{"role": "assistant", "content": answer}]
