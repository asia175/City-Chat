from flask import Flask, render_template, request, jsonify, session

import storage
import difflib
import re
import json
import os
import re
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path

app = Flask(__name__)
app.secret_key = os.environ.get("CITYCHAT_SECRET_KEY") or os.urandom(32)

# Fixed bot phrases (greeting, thanks, fallbacks) in both languages.
PHRASES_UI = {
    "empty": {
        "en": "Please type a question so I can help.",
        "so": "Fadlan qor su'aal si aan kuu caawiyo.",
    },
    "empty_request": {
        "en": "Please type a question first.",
        "so": "Fadlan marka hore qor su'aal.",
    },
    "too_long": {
        "en": "Your question is too long. Please keep it under 1000 characters.",
        "so": "Su'aashaadu aad bay u dheer tahay. Fadlan ka dhig wax ka yar 1000 xaraf.",
    },
    "thanks": {
        "en": "You're welcome! 😊 Feel free to ask another question.",
        "so": "Adaa mudan! 😊 Xor ayaad u tahay inaad su'aal kale i weydiiso.",
    },
    "hello": {
        "en": "Hello! 👋 Welcome to CityCot University Student Support. How can I help you today?",
        "so": "Soo dhawoow! 👋 Ku soo dhawoow Taageerada Ardayda ee Jaamacadda CityCot. Sideen maanta kuu caawin karaa?",
    },
    "did_you_mean": {
        "en": "I'm not completely sure I understood your question. Did you mean one of these?",
        "so": "Si buuxda uma hubo inaan fahmay su'aashaada. Ma waxaad u jeeddaa mid ka mid ah kuwan?",
    },
    "did_you_mean_end": {
        "en": "You can choose one of them or rephrase your question.",
        "so": "Waxaad dooran kartaa mid ka mid ah ama su'aashaada si kale u qor.",
    },
    "fallback": {
        "en": (
            "Thanks for your question. I can help with admission, registration, fees and payments, "
            "examinations, academic affairs, student affairs, the library, ICT, and university reception. "
            "Please ask in a little more detail, or contact the relevant university office for information I don't have."
        ),
        "so": (
            "Waad ku mahadsan tahay su'aashaada. Waxaan kaa caawin karaa admission-ka, diiwaangelinta, "
            "lacagaha iyo lacag bixinta, imtixaannada, arrimaha tacliinta, arrimaha ardayda, "
            "maktabadda, ICT-ga iyo soo-dhaweynta jaamacadda. Fadlan su'aasha si faahfaahsan u weydii, "
            "ama la xiriir xafiiska jaamacadda ee khuseeya macluumaadka aanan haysan."
        ),
    },
}

LANGUAGES = ("en", "so")


def normalize_lang(lang):
    lang = str(lang or "").strip().lower()
    return lang if lang in LANGUAGES else "en"


def phrase(key, lang):
    return PHRASES_UI[key][normalize_lang(lang)]


# ------------------------------ MATCHING ENGINE -----------------------------

# Multi-word expressions are unified first (applied to lowercase text).
PHRASES = [
    (r"\be[\s\-]?mails?\b", "email"),
    (r"\bwi[\s\-]?fi\b", "wifi"),
    (r"\be[\s\-]?learning\b", "elearning"),
    (r"\bmid[\s\-]?(term|semester|sem)s?\b", "midterm"),
    (r"\bre[\s\-]?(exam|examination)s?\b", "reexam"),
    (r"\bre[\s\-]?sits?\b", "resit"),
    (r"\bre[\s\-]?mark(ing)?\b", "remark"),
    (r"\bre[\s\-]?check(ing)?\b", "recheck"),
    (r"\blog[\s\-]?(in|on)\b", "login"),
    (r"\bsign[\s\-]?in\b", "login"),
    (r"\bi\.?c\.?t\b", "ict"),
    (r"\bit (support|office|department|services?|help|desk|staff|team)\b", "ict"),
    (r"\binformation technology\b", "ict"),
    (r"\b(how|where) (to|do i|can i|could i|should i|do we|can we) pay\b", "paymethod"),
    (r"\bpay(ing)? in (two|2|parts|installments?|instalments?)\b", "installment"),
    (r"\bmoney back\b", "refund"),
    (r"\bmobile money\b", "evc"),
    (r"\bfinancial aid\b", "scholarship"),
    (r"\bcomputer labs?\b", "lab"),
    (r"\bstudent id( card)?\b", "idcard"),
    (r"\bid card\b", "idcard"),
    (r"\baccount (number|no|details)s?\b", "bank"),
    (r"\b(other|additional|all) fees\b", "otherfee"),
    (r"\b(list of|all the) fees\b", "otherfee"),
    (r"\bfees? besides\b", "otherfee"),
    (r"\bfee list\b", "otherfee"),
    (r"\btop students?\b", "highperf"),
    (r"\bhigh[\s\-]?(performing|achieving) students?\b", "highperf"),
    (r"\bqiimo dhimis\b", "discount"),
    (r"\blacag celin\b", "refund"),
    (r"\bkhiyaan\w*", "cheat"),
    (r"\b(sidee|xagee)( ayaan| loo| aan)?( ku| u)? bixi\w*", "paymethod"),
    (r"\bugu yar\b", "minimum"),
    (r"\blacag(aha|o)? kale\b", "otherfee"),
]

# Single-word synonyms (English + Somali + common spellings) -> one token.
SYN = {}


def _syn(target, *words):
    for w in words:
        SYN[w] = target


_syn("wifi", "wifi", "wireless", "internet", "hotspot", "network")
_syn("email", "email", "gmail", "mail")
_syn("password", "password", "passcode", "pasword", "passwrd", "kalmad", "kalmadda")
_syn("forgot", "forgot", "forget", "forgotten", "forgetting", "ilaaway", "ilaawey", "ilaawday",
     "ilaaw", "ilowday", "reset", "recover", "recovery")
_syn("login", "login", "galaa", "gal")
_syn("portal", "portal", "portalka", "account")
_syn("lms", "lms", "elearning", "moodle", "blackboard")
_syn("online", "online", "onlayn")
_syn("lab", "lab", "laboratory", "laboratories")
_syn("ict", "ict")
_syn("connect", "connect", "connected", "connection", "join", "xir", "xirmaa", "xirmo", "xiri", "access")
_syn("open", "open", "opened", "opening", "hour", "furan", "furmaa", "furantaa", "furitaanka")
_syn("exam", "exam", "examination", "imtixaan", "imtixaanka", "imtixaanada", "imtixaanaada",
     "imtixaanno", "test", "quiz")
_syn("midterm", "midterm")
_syn("final", "final", "finals")
_syn("timetable", "timetable", "schedule", "jadwal", "jadwalka", "calendar")
_syn("date", "date", "when", "goorma", "taariikh", "taariikhda", "maalin", "day")
_syn("rule", "rule", "regulation", "xeer", "xeerarka", "xeerar", "policy")
_syn("eligible", "eligible", "eligibility", "qualify", "qualified", "allowed", "allow", "permitted")
_syn("require", "require", "required", "requirement", "need", "must", "shuruud", "shuruudaha", "looga", "baahan")
_syn("bring", "bring", "carry", "keeno", "keeni")
_syn("attendance", "attendance", "imaanshaha", "attend")
_syn("minimum", "minimum", "least", "lowest", "min")
_syn("cheat", "cheat", "cheating", "cheater", "plagiarism", "caught")
_syn("penalty", "penalty", "punishment", "punish", "consequence", "ciqaab", "ciqaabta", "sanction")
_syn("result", "result", "natiijo", "natiijada", "natiijooyinka", "natiijooyin", "score", "outcome")
_syn("gpa", "gpa", "cgpa")
_syn("grade", "grade", "grading", "daraja", "darajaynta", "letter", "pass", "passing", "fail", "failed", "failing")
_syn("mark", "mark", "dhibco", "dhibcaha", "point")
_syn("percent", "percent", "percentage")
_syn("distribution", "distribution", "distributed", "distribute", "breakdown", "qaybinta", "qaybiyaa",
     "qaybsan", "graded", "weight", "weighted")
_syn("assignment", "assignment", "homework", "activity", "activities")
_syn("appeal", "appeal", "rafcaan", "rafcaanka", "objection", "dispute", "disagree")
_syn("remark", "remark", "recheck", "review", "reviewed")
_syn("resit", "resit", "supplementary", "supplemental", "retake")
_syn("miss", "miss", "missed", "missing", "absent", "absence", "seego", "seegay", "seegtay", "maqnaa")
_syn("sick", "sick", "sickness", "illness", "ill", "jiro", "jiray", "jirro", "disease", "hospital", "emergency",
     "degdeg")
_syn("reexam", "reexam")
_syn("fee", "fee", "fees", "cost", "price", "charge", "lacag", "lacagta", "lacagaha", "lacagtiisa", "amount",
     "much", "tariff", "kharash", "imisa")
_syn("pay", "pay", "paid", "paying", "payment", "bixi", "bixiyo", "bixin", "bixinta", "bixiyaa", "bixinaa")
_syn("tuition", "tuition", "waxbarasho", "waxbarashada")
_syn("installment", "installment", "instalment", "partial", "qaybo", "75")
_syn("late", "late", "delay", "delayed", "overdue", "daahiyo", "daahay", "daahitaan", "ganaax", "fine")
_syn("deadline", "deadline", "due", "dambeeyso", "dambeeya", "dambeysa")
_syn("receipt", "receipt", "rasiid", "rasiidka", "proof", "confirmation")
_syn("balance", "balance", "owe", "owed", "outstanding", "remaining", "haraaga")
_syn("refund", "refund", "refunded", "celin", "celinaya")
_syn("scholarship", "scholarship", "deeq", "deeqo", "deeqda", "bursary", "grant")
_syn("discount", "discount", "dhimis", "reduction")
_syn("sibling", "sibling", "walaalo", "walaal", "brother", "sister", "twin")
_syn("highperf", "highperf")
_syn("bank", "bank", "bangi", "bangiga", "bankiga")
_syn("evc", "evc", "zaad", "sahal", "edahab", "mobile", "wallet")
_syn("cashier", "cashier", "cash")
_syn("method", "method", "way")
_syn("paymethod", "paymethod")
_syn("clear", "clear", "cleared", "complete", "completed", "settle", "settled", "unpaid", "dhammaystir")
_syn("sit", "sit", "enter", "geli", "galo", "gala", "take")
_syn("program", "program", "programme", "faculty", "faculties", "department", "kuliyad", "course",
     "barnaamij", "barnaamijka", "barnaamijyada")
_syn("application", "application", "apply", "applying", "codsi", "codsiga", "codsan")
_syn("registration", "registration", "register", "registering", "enrol", "enroll", "enrolment",
     "diiwaangelin", "diiwaangelinta")
_syn("graduation", "graduation", "graduate", "qalinjebin", "qalinjebinta", "qalinjabinta", "qalinjabin")
_syn("transcript", "transcript")
_syn("idcard", "idcard", "kaar", "kaarka", "kaarbadal", "id")
_syn("replace", "replace", "replacement", "replaced", "badal", "beddel", "lumay", "lost", "lumi")
_syn("otherfee", "otherfee")
_syn("service", "service", "adeeg", "adeegyada")
_syn("contact", "contact", "phone", "telephone", "telefoon", "telefoonka", "xiriir")
_syn("location", "location", "located", "address", "direction", "cinwaan", "cinwaanka")
# Extra Somali vocabulary used by the Somali interface's suggested questions.
_syn("admission", "admission", "admissions", "gelitaan", "gelitaanka", "aqbalaad", "aqbalaadda")
_syn("library", "library", "maktabad", "maktabadda", "maktabada")
_syn("contact", "xiriiri", "xiriirka", "xiriirin")
_syn("reception", "reception", "dhaweyn", "dhaweynta", "soodhaweynta")
_syn("class", "class", "fasal", "fasalka", "fasallada", "fasalada")
_syn("password", "sirta")

STOP = set("""
a an the is are was were be been am do does did i me my mine we our you your it its this that these those
to of for in on at by with from and or but if then so as about into can could should would will shall may might
have has had get got there here any some what where which who how why whom tell please want like know
not no don t didn haven hasn isn doesn won cannot cant ve ll re d m s yes also just than more most ever still
again now today
university campus citycot jaamacadda jaamacadeed jamacada jaamacad
ma waa waxa waxaa maxay maxaa sidee sideen isu xagee ayaa ayay ayaan aan aad loo la laga ku ka u iyo ee oo ah yihiin yahay
jirtaa jira jiraan ugu in inta intee eg le kale ayuu ayey ayaad lahaa hadii haddii hadda bay baan aniga adiga
ii igu lagu leeyahay leeyihiin
""".split())


def _clean(text):
    t = str(text or "").lower().replace("’", "'").replace("`", "'")
    t = re.sub(r"'s\b", "", t)
    for pattern, repl in PHRASES:
        t = re.sub(pattern, " " + repl + " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.split()


def _stem(w):
    if len(w) > 4 and w.endswith("s") and not w.endswith("ss") and w not in SYN:
        return w[:-1]
    return w


def _raw_words(text):
    return [_stem(w) for w in _clean(text)]


def _canon(words):
    out = set()
    for w in words:
        c = SYN.get(w, w)
        if c in STOP or c == "":
            continue
        out.add(c)
    return out


# --------------------------- DOCUMENT KNOWLEDGE BASE --------------------------
# The previous FAQ entries have been fully replaced. All student questions and
# bilingual answers below are loaded from the supplied office documents.
import json
import os
import re
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path

_KB_PATH = Path(__file__).resolve().parent / "knowledge_base.json"
with _KB_PATH.open("r", encoding="utf-8") as _file:
    _SOURCE_RECORDS = json.load(_file)

KB = []
for _record in _SOURCE_RECORDS:
    _entry = {
        "key": _record["id"],
        "answer": _record["en"],
        "answer_so": _record["so"],
        "questions": _record["questions"],
        "questions_so": _record.get("questions_so", []),
        "questions_en": _record.get("questions_en", []),
        "must": [],
        "block": set(),
        "w": 1.0,
    }
    _entry["_ex"] = [_canon(_raw_words(_q)) for _q in _entry["questions"]]
    _entry["_raw_ex"] = [tuple(_raw_words(_q)) for _q in _entry["questions"]]
    KB.append(_entry)

EXACT_QUESTION_LOOKUP = {}
for _entry in KB:
    for _raw_question in _entry["_raw_ex"]:
        EXACT_QUESTION_LOOKUP.setdefault(_raw_question, _entry)

VOCAB = set(SYN.keys())
for _entry in KB:
    for _question in _entry["questions"]:
        VOCAB.update(_raw_words(_question))
VOCAB.update(["registrar", "finance", "admission", "admissions", "library", "dean",
              "reception", "student", "affairs", "office", "credits", "internship",
              "faculty", "campus", "clubs", "sports", "complaint", "certificate",
              "transcript", "semester", "programme", "program", "nursing", "pharmacy"])
VOCAB = {v for v in VOCAB if v not in STOP}

def _fix_typos(words):
    fixed = []
    for w in words:
        if w in VOCAB or w in STOP or len(w) < 4 or w.isdigit():
            fixed.append(w)
            continue
        close = difflib.get_close_matches(w, VOCAB, n=1, cutoff=0.82)
        fixed.append(close[0] if close else w)
    return fixed


def _f1(q, ex):
    if not q or not ex:
        return 0.0
    common = len(q & ex)
    if not common:
        return 0.0
    p, r = common / len(q), common / len(ex)
    return 2 * p * r / (p + r)


def match_topics(words):
    """Return (best_entry or None, score, similar_entries) for a list of cleaned words."""
    q = _canon(words)
    if not q:
        return None, 0.0, []
    strict, loose = [], []
    for e in KB:
        s = max(_f1(q, ex) for ex in e["_ex"]) * e["w"]
        if s:
            loose.append((s, e))
        if e["block"] & q:
            continue
        if not all(g & q for g in e["must"]):
            continue
        strict.append((s, e))
    strict.sort(key=lambda x: -x[0])
    loose.sort(key=lambda x: -x[0])
    similar, seen = [], set()
    for s, e in loose:
        if s >= 0.25 and e["answer"] not in seen and e["key"] != "ict_overview":
            seen.add(e["answer"])
            similar.append(e)
        if len(similar) == 3:
            break
    if strict and strict[0][0] >= 0.42 and len(q) >= 2:
        return strict[0][1], strict[0][0], similar
    return None, 0.0, similar


# ------------------------------ REPLY LOGIC ---------------------------------

def _example_question(entry, lang):
    preferred = entry["questions_so"] if lang == "so" else entry["questions_en"]
    return preferred[0] if preferred else entry["questions"][0]


def answer_question(message, lang="en"):
    """Match a student's question to the new bilingual office knowledge base."""
    lang = normalize_lang(lang)
    raw = str(message or "").strip()
    if not raw:
        return phrase("empty", lang), []

    original_words = _raw_words(raw)
    exact_entry = EXACT_QUESTION_LOOKUP.get(tuple(original_words))
    if exact_entry:
        return (exact_entry["answer_so"] if lang == "so" else exact_entry["answer"]), []

    words = _fix_typos(original_words)
    raw_words = set(words)
    if raw_words & {"thank", "thanks", "mahadsanid", "mahadsan", "shukran", "mahadsantahay"}:
        return phrase("thanks", lang), []
    if len(raw_words) <= 4 and raw_words & {"hello", "hi", "hey", "salaan", "asc", "assalamu", "salam", "hola",
                                            "salaam", "salaamu", "nabad", "warran", "subax", "galab"}:
        return phrase("hello", lang), []

    entry, _score, similar = match_topics(words)
    if entry:
        return (entry["answer_so"] if lang == "so" else entry["answer"]), []

    if similar:
        suggestions = [_example_question(e, lang) for e in similar]
        lines = "\n".join("• " + q for q in suggestions)
        reply = phrase("did_you_mean", lang) + "\n" + lines + "\n\n" + phrase("did_you_mean_end", lang)
        return reply, suggestions
    return phrase("fallback", lang), []


def get_reply(message, lang="en"):
    """Backward-compatible helper: return only the reply text."""
    return answer_question(message, lang)[0]


# ------------------------------ WEB ROUTES ----------------------------------

MAX_MESSAGE_LENGTH = 1000
MAX_USER_ID_LENGTH = 254


def _current_user():
    """Return the authenticated account email from the signed Flask session."""
    user = session.get("user") or {}
    email = str(user.get("email", "")).strip().lower()
    return email or None


def _error(message, status):
    return jsonify({"error": message}), status


@app.route("/")
def index():
    return render_template("chat.html")




@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if len(name) < 2 or len(name) > 80:
        return _error("Please enter your full name (2–80 characters).", 400)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return _error("Please enter a valid email address.", 400)
    if len(password) < 8 or len(password) > 128:
        return _error("Password must be at least 8 characters.", 400)
    if not storage.create_user(name, email, generate_password_hash(password)):
        return _error("An account with this email already exists.", 409)
    session.clear()
    session["user"] = {"name": name, "email": email}
    return jsonify({"user": session["user"]}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    user = storage.get_user_by_email(email)
    if not user or not check_password_hash(user["password_hash"], password):
        return _error("Incorrect email or password. Please try again.", 401)
    session.clear()
    session["user"] = {"name": user["name"], "email": user["email"]}
    return jsonify({"user": session["user"]})


@app.route("/api/me", methods=["GET"])
def current_account():
    return jsonify({"user": session.get("user")})


@app.route("/api/logout", methods=["POST"])
def server_logout():
    session.clear()
    return jsonify({"logged_out": True})


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    lang = normalize_lang(data.get("lang"))
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify({"reply": phrase("empty_request", lang)}), 400
    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify({"reply": phrase("too_long", lang)}), 400

    reply, suggestions = answer_question(message, lang)
    result = {"reply": reply, "suggestions": suggestions, "lang": lang, "saved": False}

    user = _current_user()
    if user:
        conversation_id = str(data.get("conversation_id") or "").strip() or None
        try:
            result.update(storage.save_exchange(user, conversation_id, message, reply, lang))
            result["saved"] = True
        except Exception:  # the answer is still useful even if saving fails
            app.logger.exception("Could not save the conversation")
    return jsonify(result)


@app.route("/api/conversations", methods=["GET"])
def conversations_list():
    user = _current_user()
    if not user:
        return _error("Not signed in.", 401)
    try:
        return jsonify({"conversations": storage.list_conversations(user)})
    except Exception:
        app.logger.exception("Could not list conversations")
        return _error("Could not load conversations.", 500)


@app.route("/api/conversations/<conversation_id>", methods=["GET"])
def conversation_detail(conversation_id):
    user = _current_user()
    if not user:
        return _error("Not signed in.", 401)
    try:
        found = storage.get_conversation(user, conversation_id)
    except Exception:
        app.logger.exception("Could not load conversation")
        return _error("Could not load the conversation.", 500)
    if found is None:
        return _error("Conversation not found.", 404)
    return jsonify(found)


@app.route("/api/conversations/<conversation_id>", methods=["DELETE"])
def conversation_delete(conversation_id):
    user = _current_user()
    if not user:
        return _error("Not signed in.", 401)
    try:
        deleted = storage.delete_conversation(user, conversation_id)
    except Exception:
        app.logger.exception("Could not delete conversation")
        return _error("Could not delete the conversation.", 500)
    if not deleted:
        return _error("Conversation not found.", 404)
    return jsonify({"deleted": True, "id": conversation_id})


storage.init_db()

if __name__ == "__main__":
    app.run(debug=True)
