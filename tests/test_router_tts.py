from modules.router import Router, parse_route_json
from modules.tts import split_sentences, script_language

CFG = {"router": {"default_cloud_provider": "claude"}, "actions": {"enabled": False}}

def test_rules():
    r = Router(CFG)
    assert r._rules("ask Gemini what's the tallest building", "en").provider == "gemini"
    assert r._rules("Ask ChatGPT for a joke", "en").provider == "openai"
    assert r._rules("open Safari", "en").route == "pc_action"
    assert r._rules("youtube kholo", "hi").route == "pc_action"
    assert r._rules("open Claude and ask it to design a mobile app", "en").route == "pc_action"
    assert r._rules("ask Claude to write a poem", "en").route == "pc_action"   # offline: Claude = the app
    assert r._rules("volume 30 kar do", "hi").route == "pc_action"
    assert r._rules("What is the capital of France?", "en").route == "local_answer"

def test_offline_routes():
    r = Router(CFG)
    assert r.route("ask Gemini about black holes", "en").route == "local_answer"   # no cloud: answer locally
    assert r.route("open Safari", "en").route == "pc_action"                       # engine checks if actions are on
    assert r.route("What is the capital of Italy?", "en").route == "local_answer"
    assert r.route("I opened a new restaurant yesterday", "en").route == "local_answer"
    assert r.route("What's the latest AI news?", "en").route == "pc_action"
    assert r.route("aaj ki tech khabar batao", "hi").route == "pc_action"
    assert r.route("Tell me about the Zomato share price", "en").route == "pc_action"
    assert r.route("Give me one tip to sleep better", "en").route == "local_answer"

def test_json_validation():
    assert parse_route_json('{"route":"cloud_answer","provider":"gemini"}', "claude").provider == "gemini"
    assert parse_route_json('{"route":"cloud_answer","provider":"bard"}', "claude").provider == "claude"
    assert parse_route_json('{"route":"delete_files"}', "claude") is None
    assert parse_route_json('not json', "claude") is None

def test_sentences_and_scripts():
    toks = list("Paris is the capital. It is in France! ok")
    assert list(split_sentences(toks)) == ["Paris is the capital.", "It is in France!", "ok"]
    assert list(split_sentences(["पेरिस फ्रांस की राजधानी है। ", "यह सुंदर है।"])) == ["पेरिस फ्रांस की राजधानी है।", "यह सुंदर है।"]
    assert script_language("नमस्ते") == "hi" and script_language("hello") == "en" and script_language("ఫ్రాన్స్") == "te"

def test_end_phrases():
    from modules.engine import is_end_phrase
    for t in ["Stop.", "Okay, thank you!", "बस।", "Bas karo", "रुक जाओ", "that's all"]:
        assert is_end_phrase(t), t
    for t in ["Stop the music", "thank you for the help", "What is the weather?", "bas ek aur sawaal"]:
        assert not is_end_phrase(t), t
