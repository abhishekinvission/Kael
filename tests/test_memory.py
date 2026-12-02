import time
from modules.memory import Memory

def mem(tmp_path):
    return Memory(tmp_path / "m.db")

def test_name_and_facts(tmp_path):
    m = mem(tmp_path)
    assert "Sam" in m.handle_command("My name is Sam", "en").reply
    assert m.name() == "Sam"
    m.handle_command("मेरा नाम राहुल है", "hi")
    assert m.name() == "राहुल"
    m.handle_command("Remember that I like masala chai", "en")
    m.handle_command("yaad rakhna ki mujhe cricket pasand hai", "hi")
    vals = [v for _, v in m.facts()]
    assert "i like masala chai" in vals and "mujhe cricket pasand hai" in vals
    assert "masala chai" in m.handle_command("What do you remember about me?", "en").reply

def test_forget(tmp_path):
    m = mem(tmp_path)
    m.set_fact("I like masala chai"); m.set_fact("My dog is called Bruno")
    assert "forgotten" in m.handle_command("forget about the chai", "en").reply
    assert [v for _, v in m.facts()] == ["My dog is called Bruno"]
    assert m.handle_command("forget everything", "en").reply == "__CONFIRM_FORGET_ALL__"
    assert m.facts()  # nothing deleted until confirmed

def test_past_chat_search_and_persistence(tmp_path):
    m = mem(tmp_path)
    m.add_turn("Which laptop should I buy for video editing?", "A MacBook Pro with 32 GB would suit you.", "en")
    m.db.execute("UPDATE turns SET ts = ts - 3600"); m.db.commit()
    m2 = Memory(tmp_path / "m.db")          # reopen = survives a restart
    ctx = m2.context_for("remind me about the laptop for editing")
    assert "MacBook Pro" in ctx
    assert m2.context_for("what is the weather") == ""

def test_not_commands(tmp_path):
    m = mem(tmp_path)
    for t in ["What is the capital of Italy?", "Do you remember the movie Inception?", "I am tired today"]:
        assert m.handle_command(t, "en") is None
