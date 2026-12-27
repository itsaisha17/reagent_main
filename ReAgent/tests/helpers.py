from reagent.interfaces import Diagnosis, FailureType, RecoveryAction
from reagent import prompts


class ScriptedLLM:
    """Returns prepared SQL replies in order (generation first, then repairs). Records prompts."""

    def __init__(self, *sql_replies, repeat_last=False):
        self.sql_replies, self.repeat_last = list(sql_replies), repeat_last
        self.sql_prompts = []

    def generate(self, system, user):
        if system == prompts.ANSWER_SYSTEM:
            return "Here is the answer."
        self.sql_prompts.append(user)
        if len(self.sql_replies) > 1 or not self.repeat_last:
            return self.sql_replies.pop(0)
        return self.sql_replies[0]


class AlwaysRegenerate:
    name = "always_regenerate"

    def __init__(self):
        self.seen = []

    def diagnose(self, log):
        self.seen.append(log)
        failed = log["execution_status"] != "success"
        return (Diagnosis(FailureType.OTHER, RecoveryAction.REGENERATE, 0.9) if failed
                else Diagnosis(FailureType.NONE, RecoveryAction.NONE, 0.9))


class BrokenClassifier:
    def diagnose(self, log):
        raise RuntimeError("model file missing")
