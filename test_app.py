"""Tests for the CityCot University student-support knowledge base and API.

Run with: python -m unittest -v test_app
Uses a temporary SQLite database; the chatbot's real history is not modified.
"""

import os
import tempfile
import unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["CHATBOT_DB"] = os.path.join(_TMP.name, "test.db")

import app as chatbot  # noqa: E402
import storage  # noqa: E402


class KnowledgeBaseTests(unittest.TestCase):
    def test_new_office_documents_are_loaded(self):
        self.assertEqual(len(chatbot.KB), 126)
        self.assertGreaterEqual(sum(len(entry["questions"]) for entry in chatbot.KB), 750)

    def test_every_document_question_maps_to_its_exact_bilingual_answer(self):
        for entry in chatbot.KB:
            for question in entry["questions"]:
                with self.subTest(question=question):
                    self.assertEqual(chatbot.get_reply(question, "en"), entry["answer"])
                    self.assertEqual(chatbot.get_reply(question, "so"), entry["answer_so"])

    def test_confirmed_information_corrections(self):
        admission = next(e for e in chatbot.KB if e["key"] == "citycot_admission_bilingual_chatbot_qa_1")
        registrar = next(e for e in chatbot.KB if e["key"] == "registrar_1")
        self.assertIn("2 sawir", admission["answer_so"])
        self.assertIn("two passport-size photos", admission["answer"].lower())
        self.assertIn("2 February 2027", registrar["answer_so"])
        self.assertIn("2 February 2027", registrar["answer"])
        self.assertNotIn("27 January", registrar["answer"])

    def test_topic_button_questions_match_the_new_knowledge_base(self):
        pairs = [
            ("What are the admission requirements?", "Waa maxay shuruudaha gelitaanka jaamacadda?"),
            ("When does registration open and close?", "Goorma ayaa la is-diiwaangelinayaa?"),
            ("How much is the semester tuition fee?", "Lacagta semester-ku waa imisa?"),
            ("Where can I find the class timetable?", "Xaggee laga helaa jadwalka fasallada?"),
            ("When will the midterm exams take place?", "Goorma ayaa la galayaa imtixaanka Midterm-ka?"),
            ("Does the university have a Student Union?", "Jaamacaddu ma leedahay Student Union?"),
            ("How do I connect to the campus Wi-Fi?", "Sideen ugu xirmi karaa Wi-Fi-ga jaamacadda?"),
            ("How do I borrow a book from the library?", "Sideen buug uga amaahan karaa maktabadda?"),
            ("Where is CITYCOT University located?", "Jaamacaddu xaggee ku taallaa?"),
            ("What is the university phone number?", "Telefoonka jaamacaddu waa imisa?"),
        ]
        for en_question, so_question in pairs:
            with self.subTest(question=en_question):
                en_answer = chatbot.get_reply(en_question, "en")
                so_answer = chatbot.get_reply(so_question, "so")
                self.assertNotEqual(en_answer, chatbot.phrase("fallback", "en"))
                self.assertNotEqual(so_answer, chatbot.phrase("fallback", "so"))

    def test_fixed_phrases(self):
        self.assertEqual(chatbot.get_reply("hello", "so"), chatbot.phrase("hello", "so"))
        self.assertEqual(chatbot.get_reply("mahadsanid", "en"), chatbot.phrase("thanks", "en"))
        self.assertEqual(chatbot.get_reply("", "so"), chatbot.phrase("empty", "so"))
        self.assertEqual(chatbot.normalize_lang("xx"), "en")


class ApiTests(unittest.TestCase):
    USER = {"X-User-Id": "student@example.com"}
    OTHER = {"X-User-Id": "other@example.com"}

    def setUp(self):
        self.client = chatbot.app.test_client()

    def ask(self, message, lang="en", conversation_id=None, headers=None):
        return self.client.post(
            "/chat",
            json={"message": message, "lang": lang, "conversation_id": conversation_id},
            headers=self.USER if headers is None else headers,
        )

    def test_index_page_loads_guest_first(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"profileBtn", response.data)
        self.assertIn(b'class="login-screen login-hidden"', response.data)
        self.assertIn(b'class="app-shell" id="appShell"', response.data)
        self.assertIn(b'data-menu-action="guest-login"', response.data)
        self.assertIn(b'data-menu-action="guest-signup"', response.data)
        self.assertNotIn(b">Guest<", response.data)
        self.assertNotIn(b"Continue as guest", response.data)

    def test_chat_without_user_still_answers(self):
        data = self.ask("How much is the registration fee?", headers={}).get_json()
        self.assertIn("$20", data["reply"])
        self.assertFalse(data["saved"])

    def test_empty_and_too_long_messages(self):
        response = self.ask("   ", lang="so")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["reply"], chatbot.phrase("empty_request", "so"))
        self.assertEqual(self.ask("x" * 1001).status_code, 400)

    def test_conversation_lifecycle(self):
        first = self.ask("How much is the registration fee?").get_json()
        self.assertTrue(first["saved"])
        self.assertTrue(first["created"])
        conv = first["conversation"]
        self.assertEqual(conv["title"], "How much is the registration fee")

        second = self.ask("Lacagta Application-ku waa imisa?", lang="so", conversation_id=conv["id"]).get_json()
        self.assertFalse(second["created"])
        self.assertEqual(second["conversation"]["id"], conv["id"])
        self.assertIn("bilaash", second["reply"].lower())

        listing = self.client.get("/api/conversations", headers=self.USER).get_json()["conversations"]
        self.assertIn(conv["id"], [c["id"] for c in listing])
        detail = self.client.get(f"/api/conversations/{conv['id']}", headers=self.USER).get_json()
        self.assertEqual([m["role"] for m in detail["messages"]], ["user", "bot", "user", "bot"])
        for message in detail["messages"]:
            self.assertTrue(message["created_at"].endswith("Z"))

        keep = self.ask("When will the final exams take place?").get_json()["conversation"]["id"]
        self.assertEqual(self.client.delete(f"/api/conversations/{conv['id']}", headers=self.OTHER).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/conversations/{conv['id']}", headers=self.USER).status_code, 200)
        self.assertEqual(self.client.get(f"/api/conversations/{conv['id']}", headers=self.USER).status_code, 404)
        self.assertEqual(self.client.get(f"/api/conversations/{keep}", headers=self.USER).status_code, 200)

    def test_users_cannot_see_each_others_conversations(self):
        conv = self.ask("What are the examination rules?").get_json()["conversation"]["id"]
        self.assertEqual(self.client.get(f"/api/conversations/{conv}", headers=self.OTHER).status_code, 404)
        others = self.client.get("/api/conversations", headers=self.OTHER).get_json()["conversations"]
        self.assertNotIn(conv, [c["id"] for c in others])

    def test_api_requires_user(self):
        self.assertEqual(self.client.get("/api/conversations").status_code, 401)


class TitleTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(storage.make_title("  how do I pay my fees??  "), "How do I pay my fees")
        self.assertEqual(storage.make_title(""), "New conversation")
        long_title = storage.make_title("word " * 40)
        self.assertLessEqual(len(long_title), storage.TITLE_MAX + 1)
        self.assertTrue(long_title.endswith("…"))


if __name__ == "__main__":
    unittest.main()
