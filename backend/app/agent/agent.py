"""Migrated agent.py loop: five tool rounds, then a final summary."""
import json
from app.agent.prompts import Prompts


def chat(provider, dispatcher, history, message):
    prompts = Prompts(dispatcher.repository)
    system = (prompts._build_manager_prompt() if dispatcher.role == "manager"
              else prompts._build_employee_prompt(dispatcher.employee))
    history = list(history) + [{"role": "user", "content": message}]
    messages = [{"role": "system", "content": system}] + history
    actions = []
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
            try:
                args = json.loads(call.function.arguments)
                if not isinstance(args, dict):
                    raise ValueError("Expected object")
                tool_result = dispatcher.execute_json(call.function.name, args)
            except (json.JSONDecodeError, TypeError, ValueError):
                args = {}
                tool_result = json.dumps({"succes": False, "erreur": "Arguments JSON invalides"})
            actions.append({"outil": call.function.name, "arguments": args, "resultat": json.loads(tool_result)})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": tool_result})
    messages.append({"role": "user", "content": "Résume les actions effectuées."})
    final = provider.complete(messages=messages, max_tokens=1024, temperature=0.3)
    answer = final.choices[0].message.content or ""
    return answer, actions, history + [{"role": "assistant", "content": answer}]
