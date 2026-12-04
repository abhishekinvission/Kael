"""Learning memory without the AI models: tasks, habits, read-back grammar, deleting and migration."""
import sqlite3
import time

from modules.memory import Memory, _to_you


def test_to_you():
    assert _to_you("The user now lives in Mumbai.") == "you now live in Mumbai."
    assert _to_you("The user goes to the gym every evening.") == "you go to the gym every evening."
    assert _to_you("The user's sister lives in Pune.") == "your sister lives in Pune."
    assert _to_you("The user is a designer.") == "you are a designer."


def test_habits_and_declines(tmp_path):
    m = Memory(tmp_path / "m.db")
    for _ in range(4):
        m.add_task("Open Figma", "open_app", {"app": "Figma"}, "done")
    m.add_task("Open Notes", "open_app", {"app": "Notes"}, "done")
    for _ in range(2):
        m.add_task("search music", "web_search", {"query": "music"}, "cancelled")
    h = " ".join(m.habits())
    assert "open Figma (4 times" in h
    assert "Notes" not in h                      # once isn't a habit
    assert "Said no 2 times" in h and "web search music" in h
    assert "Often asks you to open Figma" in m.context_for("hello")


def test_learned_facts_listed_and_deleted(tmp_path):
    m = Memory(tmp_path / "m.db")
    m.set_fact("Abhishek", key="name")
    m._add_learned("The user prefers short answers")
    facts = m.all_facts()
    assert {f["text"] for f in facts} == {"Your name is Abhishek", "You prefer short answers."}
    learned = [f for f in facts if f["learned"]][0]
    m.delete_fact(learned["id"])
    assert [f["text"] for f in m.all_facts()] == ["Your name is Abhishek"]
    reply = m.handle_command("what do you remember about me", "en").reply
    assert reply == "Here's what I remember: your name is Abhishek."


def test_old_database_is_upgraded(tmp_path):
    db = sqlite3.connect(tmp_path / "old.db")
    db.executescript("CREATE TABLE facts (id INTEGER PRIMARY KEY, key TEXT, value TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);"
                     "CREATE TABLE turns (id INTEGER PRIMARY KEY, ts REAL NOT NULL, lang TEXT, user_text TEXT NOT NULL, assistant_text TEXT NOT NULL);")
    db.execute("INSERT INTO facts(key, value, created, updated) VALUES (NULL, 'likes chai', ?, ?)", (time.time(), time.time()))
    db.commit(); db.close()
    m = Memory(tmp_path / "old.db")
    assert m.all_facts()[0]["learned"] is False
    m.add_turn("hello there friend", "hi", "en")
    assert m.turn_count() == 1


def test_forget_everything_clears_tasks(tmp_path):
    m = Memory(tmp_path / "m.db")
    m.add_task("Open Figma", "open_app", {"app": "Figma"}, "done")
    m.forget_everything()
    assert m.db.execute("SELECT count(*) FROM tasks").fetchone()[0] == 0
