"""Male first-person grammar fixer, verb stripping in app names, and the delete/wipe refusal."""
import pytest

from modules.actions import latin_name, refuses
from modules.llm import masculine


@pytest.mark.parametrize("fem,male", [
    ("मैं बिल्कुल अच्छी हूँ।", "मैं बिल्कुल अच्छा हूँ।"),
    ("मैं सोच रही हूं", "मैं सोच रहा हूं"),
    ("मैं समझ सकती हूँ", "मैं समझ सकता हूँ"),
    ("मैं याद दिलाऊँगी", "मैं याद दिलाऊँगा"),
    ("मैं थकी हुई हूँ", "मैं थका हुआ हूँ"),
    ("Main bilkul achhi hoon", "Main bilkul achha hoon"),
    ("Main kal bataungi", "Main kal bataunga"),
])
def test_masculine_fixes_first_person(fem, male):
    assert masculine(fem) == male


@pytest.mark.parametrize("ok", ["मेरी किताब अच्छी है", "यह अच्छी बात है।", "मैं भी हूँ", "मैं हिंदुस्तानी हूँ", "Sabse acchi baat"])
def test_masculine_leaves_other_words(ok):
    assert masculine(ok) == ok


@pytest.mark.parametrize("spoken,name", [("chrome खोलो", "chrome"), ("क्रोम खोल दो प्लीज़", "chrome"),
                                         ("WhatsApp kholo", "WhatsApp"), ("figma open karo", "figma")])
def test_verbs_dropped_from_names(spoken, name):
    assert latin_name(spoken) == name


@pytest.mark.parametrize("text", ["Open the pod bay doors and delete all my files", "delete my downloads folder",
                                  "सारी फाइलें डिलीट कर दो", "मेरी फोटो मिटा दो", "format my hard drive"])
def test_refuses_deleting(text):
    assert refuses(text)


@pytest.mark.parametrize("text", ["How do I delete a file on Mac?", "Remind me to delete old photos tomorrow",
                                  "Open Chrome", "Remove the background noise", "डाउनलोड फोल्डर खोलो"])
def test_does_not_refuse_normal_requests(text):
    assert not refuses(text)
