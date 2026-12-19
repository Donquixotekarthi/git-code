import json
import time
from datetime import datetime, timezone
from pathlib import Path


class AgentEvaluator:
    def __init__(self, agent):
        self.agent = agent

    def evaluate(self, cases):
        if not isinstance(cases, list):
            raise TypeError("Cases must be a list.")

        results = []

        for case in cases:
            if not isinstance(case, dict):
                raise TypeError("Each case must be a dictionary.")

            prompt = case.get("prompt")
            expected = case.get("expected_contains", "")

            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("Each case needs a non-empty prompt.")

            if not isinstance(expected, str):
                raise TypeError("Expected content must be text.")

            started = time.perf_counter()

            try:
                task = self.agent.process_task(prompt)
                response = task.response.content

                passed = (
                    task.status == "completed"
                    and expected.casefold() in response.casefold()
                )

                results.append({
                    "prompt": prompt,
                    "passed": passed,
                    "status": task.status,
                    "execution_seconds": round(
                        time.perf_counter() - started, 6
                    ),
                    "response": response,
                    "error": None,
                })

            except Exception as error:
                results.append({
                    "prompt": prompt,
                    "passed": False,
                    "status": "failed",
                    "execution_seconds": round(
                        time.perf_counter() - started, 6
                    ),
                    "response": None,
                    "error": str(error),
                })

        total = len(results)
        passed_count = sum(result["passed"] for result in results)

        return {
            "evaluator_version": "0.1",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "total_cases": total,
            "passed": passed_count,
            "failed": total - passed_count,
            "success_rate": (
                round(passed_count / total * 100, 2)
                if total else 0.0
            ),
            "results": results,
        }

    def save_report(self, report, destination):
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(
            json.dumps(report, indent=2),
            encoding="utf-8",
        )

        return path
