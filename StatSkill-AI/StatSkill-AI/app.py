"""
StatSkill AI - learning platform for statistical officers.

Run with:   python app.py      then open http://127.0.0.1:5000
"""
import csv
import io
import json
import os
import random
import re
import threading
import urllib.error
import urllib.request
import uuid
import webbrowser
from collections import Counter
from datetime import datetime, timedelta

from docx import Document
from flask import (Flask, Response, abort, flash, redirect, render_template,
                   request, url_for)
from pypdf import PdfReader
from werkzeug.utils import secure_filename

import database as db

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}
MAX_UPLOAD_MB = 5
STRONG, WEAK = 75, 50            # score thresholds in percent
OFFICER_NAME = os.environ.get("OFFICER_NAME", "Officer")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "statskill-local-demo-key")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
os.makedirs(UPLOAD_DIR, exist_ok=True)
db.init_db()

SKILLS = [
    {"slug": "data-analytics", "name": "Data Analytics", "blurb": "Cleaning, exploring and summarising data to answer questions."},
    {"slug": "statistics", "name": "Statistics", "blurb": "Averages, spread, sampling, correlation and hypothesis tests."},
    {"slug": "excel", "name": "Excel", "blurb": "Formulas, lookups, pivot tables and data validation."},
    {"slug": "data-visualization", "name": "Data Visualization", "blurb": "Choosing and designing clear, honest charts."},
    {"slug": "research-methods", "name": "Research Methods", "blurb": "Survey design, sampling frames, data sources and bias."},
]
SKILL_BY_SLUG = {s["slug"]: s for s in SKILLS}
LEVEL_LABEL = {"strong": "Strong", "moderate": "Developing", "weak": "Needs work", "unrated": "Not assessed"}
LEVEL_COLOR = {"strong": "#1B9E77", "moderate": "#FF9933", "weak": "#D64545", "unrated": "#C5CCD6"}
DIFFICULTY_ORDER = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log_activity(kind, detail):
    db.execute("INSERT INTO activity_log (kind, detail, created_at) VALUES (?,?,?)", (kind, detail, now_text()))


def level_for(percent):
    if percent is None:
        return "unrated"
    if percent >= STRONG:
        return "strong"
    return "moderate" if percent >= WEAK else "weak"


def skill_rows():
    """One entry per skill with the latest assessment result (or None)."""
    latest = {r["skill"]: r for r in db.query(
        "SELECT * FROM assessments WHERE id IN (SELECT MAX(id) FROM assessments GROUP BY skill)")}
    rows = []
    for s in SKILLS:
        a = latest.get(s["name"])
        pct = a["percent"] if a else None
        level = level_for(pct)
        rows.append({**s, "percent": pct, "score": a["score"] if a else None,
                     "total": a["total"] if a else None, "level": level,
                     "label": LEVEL_LABEL[level], "taken_at": a["taken_at"] if a else None,
                     "assessment_id": a["id"] if a else None})
    return rows


def load_courses():
    """
    The ONE place that supplies the course catalogue.

    Today it reads the sample courses stored in SQLite. For a future iGOT Karmayogi
    integration, replace the body of this function so it fetches the official
    catalogue and returns dicts with the same keys: id, title, provider, hours,
    difficulty, skills (comma separated), description, source ('igot'), url,
    completed, completed_at. The rest of the website will work unchanged.
    """
    courses = []
    for r in db.query("SELECT * FROM courses ORDER BY id"):
        c = dict(r)
        c["skill_list"] = [x.strip() for x in c["skills"].split(",")]
        courses.append(c)
    return courses


def recommend_courses(rows, courses, limit=3):
    """Pick courses that target the weakest skills (not yet completed)."""
    open_courses = [c for c in courses if not c["completed"]]
    assessed = [r for r in rows if r["percent"] is not None]
    if not assessed:
        picks = sorted([c for c in open_courses if c["difficulty"] == "Beginner"], key=lambda c: c["hours"])
        for c in picks:
            c["reason"] = "Good starting point. Take an assessment to get personalised picks."
        return picks[:limit] if limit else picks

    needs = {r["name"]: r["percent"] for r in assessed if r["percent"] < STRONG}
    scored = []
    for c in open_courses:
        matched = [s for s in c["skill_list"] if s in needs]
        if matched:
            gap = sum(STRONG - needs[s] for s in matched)
            worst = min(needs[s] for s in matched)
            order = DIFFICULTY_ORDER[c["difficulty"]]
            c["reason"] = "Targets: " + ", ".join(f"{s} ({needs[s]}%)" for s in matched)
            scored.append((-gap, order if worst < WEAK else -order, c))
    if scored:
        scored.sort(key=lambda x: (x[0], x[1]))
        picks = [x[2] for x in scored]
    else:
        picks = [c for c in open_courses if c["difficulty"] == "Advanced"] or open_courses
        for c in picks:
            c["reason"] = "A stretch course to build on your strong results."
    return picks[:limit] if limit else picks


def build_learning_plan(rows, recs):
    """Turn weak/unassessed skills into a simple week-by-week plan."""
    steps, week, used = [], 1, set()
    weak = sorted([r for r in rows if r["percent"] is not None and r["percent"] < STRONG], key=lambda r: r["percent"])
    for r in weak:
        course = next((c for c in recs if r["name"] in c["skill_list"] and c["id"] not in used), None)
        tasks = []
        if course:
            used.add(course["id"])
            tasks.append(f"Complete the course: {course['title']} ({course['hours']} hours)")
        else:
            tasks.append(f"Revisit the explanations from your {r['name']} assessment")
        tasks.append(f"Practise, then retake the {r['name']} assessment and aim for {STRONG}% or more")
        tasks.append("Upload your own notes in the Quiz Generator and answer the questions")
        steps.append({"week": f"Week {week}", "title": f"Strengthen {r['name']} (now {r['percent']}%)", "tasks": tasks})
        week += 1
    for r in rows:
        if r["percent"] is None:
            steps.append({"week": f"Week {week}", "title": f"Check your {r['name']} level",
                          "tasks": [f"Take the {r['name']} assessment to find out where you stand"]})
            week += 1
    if steps:
        steps.append({"week": f"Week {week}", "title": "Review your progress",
                      "tasks": ["Retake weak assessments", "Open the Progress page and compare your scores"]})
    return steps


def pretty_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").strftime("%d %b %Y, %H:%M")
    except (TypeError, ValueError):
        return value or ""


app.jinja_env.filters["pretty_date"] = pretty_date


@app.context_processor
def inject_globals():
    pending = db.query("SELECT COUNT(*) AS n FROM generated_questions WHERE status='pending'", one=True)["n"]
    return {"officer": OFFICER_NAME, "pending_count": pending}


# ----------------------------------------------------------------------------
# Dashboard
# ----------------------------------------------------------------------------
@app.route("/")
def dashboard():
    rows = skill_rows()
    courses = load_courses()
    assessed = [r for r in rows if r["percent"] is not None]
    overall = round(sum(r["percent"] for r in assessed) / len(assessed)) if assessed else None
    completed = sum(1 for c in courses if c["completed"])
    # Learning goal: assess all 5 skills (50%) and complete 5 courses (50%).
    progress = round(50 * len(assessed) / len(SKILLS) + 50 * min(completed, 5) / 5)
    chart = {"type": "bar", "labels": [r["name"] for r in rows],
             "datasets": [{"label": "Latest score (%)", "data": [r["percent"] or 0 for r in rows]}],
             "colors": [LEVEL_COLOR[r["level"]] for r in rows]}
    hour = datetime.now().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    return render_template("dashboard.html", rows=rows, overall=overall, assessed=len(assessed),
                           total_skills=len(SKILLS), completed=completed, total_courses=len(courses),
                           progress=progress, chart=chart, has_scores=bool(assessed),
                           recs=recommend_courses(rows, courses, 3), greeting=greeting)


# ----------------------------------------------------------------------------
# Competency assessment
# ----------------------------------------------------------------------------
@app.route("/assessment")
def assessment():
    rows = skill_rows()
    for r in rows:
        r["count"] = db.query("SELECT COUNT(*) AS n FROM questions WHERE skill=?", (r["name"],), one=True)["n"]
    return render_template("assessment.html", skill=None, rows=rows)


@app.route("/assessment/<slug>", methods=["GET", "POST"])
def take_assessment(slug):
    skill = SKILL_BY_SLUG.get(slug)
    if skill is None:
        abort(404)

    if request.method == "POST":
        ids = [int(i) for i in request.form.get("qids", "").split(",") if i.strip().isdigit()]
        if not ids:
            flash("No questions were submitted. Please try the assessment again.", "error")
            return redirect(url_for("take_assessment", slug=slug))
        marks = ",".join("?" * len(ids))
        found = {r["id"]: r for r in db.query(
            f"SELECT * FROM questions WHERE skill=? AND id IN ({marks})", [skill["name"], *ids])}
        details, score = [], 0
        for qid in ids:
            q = found.get(qid)
            if q is None:
                continue
            raw = request.form.get(f"q{qid}")
            chosen = int(raw) if raw is not None and raw.isdigit() else None
            options = json.loads(q["options"])
            ok = chosen == q["correct"]
            score += ok
            details.append({"question": q["text"], "options": options, "chosen": chosen,
                            "correct": q["correct"], "ok": ok, "explanation": q["explanation"]})
        total = len(details)
        if total == 0:
            flash("Those questions could not be found. Please start again.", "error")
            return redirect(url_for("assessment"))
        percent = round(score / total * 100)          # scoring is done here in Python
        aid = db.execute(
            "INSERT INTO assessments (skill, score, total, percent, details, taken_at) VALUES (?,?,?,?,?,?)",
            (skill["name"], score, total, percent, json.dumps(details), now_text()))
        log_activity("assessment", f"{skill['name']}: {score}/{total}")
        flash(f"{skill['name']} assessment submitted: {score} of {total} correct ({percent}%).", "success")
        return redirect(url_for("report", a=aid))

    questions = []
    for q in db.query("SELECT id, text, options FROM questions WHERE skill=? ORDER BY RANDOM()", (skill["name"],)):
        questions.append({"id": q["id"], "text": q["text"], "options": json.loads(q["options"])})
    if not questions:
        flash("There are no questions for this skill yet.", "error")
        return redirect(url_for("assessment"))
    return render_template("assessment.html", skill=skill, questions=questions)


# ----------------------------------------------------------------------------
# Skill gap report
# ----------------------------------------------------------------------------
@app.route("/report")
def report():
    rows = skill_rows()
    courses = load_courses()
    assessed = [r for r in rows if r["percent"] is not None]
    recs = recommend_courses(rows, courses, 4) if assessed else []
    strong = [r for r in assessed if r["level"] == "strong"]
    focus = sorted([r for r in assessed if r["level"] != "strong"], key=lambda r: r["percent"])
    review = None
    sel = request.args.get("a", type=int)
    if sel:
        a = db.query("SELECT * FROM assessments WHERE id=?", (sel,), one=True)
        if a:
            review = {**dict(a), "details": json.loads(a["details"])}
    return render_template("report.html", rows=rows, assessed=assessed, strong=strong, focus=focus,
                           recs=recs, plan=build_learning_plan(rows, recs) if assessed else [],
                           review=review, strong_at=STRONG, weak_at=WEAK)


# ----------------------------------------------------------------------------
# Courses
# ----------------------------------------------------------------------------
@app.route("/courses")
def courses():
    rows = skill_rows()
    all_courses = load_courses()
    rec_ids = {c["id"] for c in recommend_courses(rows, all_courses, 4)} if any(r["percent"] is not None for r in rows) else set()
    for c in all_courses:
        c["recommended"] = c["id"] in rec_ids
    all_courses.sort(key=lambda c: (not c["recommended"], c["completed"], c["id"]))
    return render_template("courses.html", courses=all_courses, skills=SKILLS)


@app.route("/courses/<int:course_id>/toggle", methods=["POST"])
def toggle_course(course_id):
    c = db.query("SELECT * FROM courses WHERE id=?", (course_id,), one=True)
    if c is None:
        abort(404)
    if c["completed"]:
        db.execute("UPDATE courses SET completed=0, completed_at=NULL WHERE id=?", (course_id,))
        db.execute("DELETE FROM activity_log WHERE id = (SELECT MAX(id) FROM activity_log WHERE kind='course' AND detail=?)", (c["title"],))
        flash(f"'{c['title']}' moved back to your to-do list.", "info")
    else:
        db.execute("UPDATE courses SET completed=1, completed_at=? WHERE id=?", (now_text(), course_id))
        log_activity("course", c["title"])
        flash(f"Well done! '{c['title']}' is marked as completed.", "success")
    return redirect(request.form.get("next") or url_for("courses"))


# ----------------------------------------------------------------------------
# AI quiz generator
# ----------------------------------------------------------------------------
STOPWORDS = set("""a an the and or but if then else of to in on at by for with from as is are was were be been being
this that these those it its into than also such which who whom whose not no can may might will would should could have
has had do does did their there they them he she we you our your his her about over under between among during after
before more most other some any each per via using use used within without when where while what how why very many much
only both either neither same other than then thus however therefore because since""".split())
WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-']+|\d[\d,.]*\d%?|\d%?")
FILLERS = ["analysis", "sample", "variable", "method", "population", "survey", "indicator", "estimate", "dataset"]


def extract_text(path, ext):
    """Read text from a PDF, DOCX or TXT file."""
    if ext == "pdf":
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ValueError("This PDF is password protected. Please upload an unlocked copy.")
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if ext == "docx":
        doc = Document(path)
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" ".join(cell.text for cell in row.cells))
        return "\n".join(parts)
    with open(path, "rb") as f:
        return f.read().decode("utf-8", errors="replace")


def split_sentences(text):
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"(])', text)
    return [p.strip() for p in parts if 8 <= len(p.split()) <= 45 and p.strip()[-1:] in ".!?"]


def candidate_terms(sentence):
    """Words or numbers in a sentence that could be hidden to make a question."""
    terms = []
    for m in WORD_RE.finditer(sentence):
        word = m.group(0).strip(".,'-")
        if not word or m.start() == 0 or word.lower() in STOPWORDS:
            continue
        if word[0].isdigit() or len(word) >= 5:
            terms.append(word)
    return terms


def numeric_variants(answer):
    """Wrong-but-plausible numbers for a numeric answer."""
    suffix = "%" if answer.endswith("%") else ""
    try:
        value = float(answer.replace(",", "").rstrip("%"))
    except ValueError:
        return []
    out = []
    for v in (value * 2, value / 2, value + 10, value - 5, value * 10):
        text = str(int(v)) if float(v).is_integer() else f"{v:.1f}"
        out.append(text + suffix)
    return out


def generate_demo(text, count, difficulty):
    """
    Local demo mode (no API key, no internet). It picks the most informative
    sentences, hides a key term and uses other terms from the document as wrong
    options. Easy hides frequent terms; hard hides rare ones and uses look-alike options.
    """
    sentences = split_sentences(text)
    if not sentences:
        raise ValueError("The file does not contain enough full sentences to build questions.")
    freq = Counter(t.lower() for s in sentences for t in candidate_terms(s))
    vocab = {}
    for s in sentences:
        for t in candidate_terms(s):
            vocab.setdefault(t.lower(), t)
    scored = []
    for pos, s in enumerate(sentences):
        terms = candidate_terms(s)
        if terms:
            score = sum(freq[t.lower()] for t in set(terms)) / (len(s.split()) ** 0.5)
            scored.append((score, pos, s, terms))
    scored.sort(key=lambda x: -x[0])
    chosen = sorted(scored[:count], key=lambda x: x[1])
    rng = random.Random(len(text))
    questions = []
    for _, _, s, terms in chosen:
        unique = list(dict.fromkeys(terms))
        if difficulty == "easy":
            answer = sorted(unique, key=lambda t: (-freq[t.lower()], -len(t)))[0]
        elif difficulty == "hard":
            answer = sorted(unique, key=lambda t: (freq[t.lower()], -len(t)))[0]
        else:
            answer = sorted(unique, key=lambda t: -(freq[t.lower()] + len(t) / 3))[0]
        pattern = r"(?<!\w)" + re.escape(answer) + r"(?!\w)"
        blanked = re.sub(pattern, "_______", s, count=1)
        if blanked == s:
            continue
        is_num = answer[0].isdigit()
        sentence_low = s.lower()
        pool = [v for k, v in vocab.items() if k != answer.lower() and k not in sentence_low]
        same = [v for v in pool if v[0].isdigit() == is_num]
        pool = same if len(same) >= 3 else pool
        rng.shuffle(pool)
        if difficulty == "hard":
            pool.sort(key=lambda v: abs(len(v) - len(answer)))
        wrong = []
        for v in pool[:12]:
            if not is_num:
                v = v[0].upper() + v[1:] if answer[0].isupper() else v[0].lower() + v[1:]
            if v.lower() not in [w.lower() for w in wrong] and v.lower() != answer.lower():
                wrong.append(v)
            if len(wrong) == 3:
                break
        extras = numeric_variants(answer) if is_num else FILLERS[:]
        for v in extras:
            if len(wrong) == 3:
                break
            if v.lower() not in [w.lower() for w in wrong] and v.lower() != answer.lower() and v.lower() not in sentence_low:
                wrong.append(v)
        if len(wrong) < 3:
            continue
        options = wrong + [answer]
        rng.shuffle(options)
        questions.append({"question": "Fill in the blank: " + blanked, "options": options,
                          "correct": options.index(answer),
                          "explanation": f'The notes state: "{s}"', "difficulty": difficulty})
    if not questions:
        raise ValueError("Questions could not be built from this text. Try a longer file with full sentences.")
    return questions


def generate_with_ai(text, count, difficulty):
    """
    Optional real AI mode. The API key is read from the ANTHROPIC_API_KEY
    environment variable on the SERVER and is never sent to the browser.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("No API key is configured on the server.")
    model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    prompt = (
        f"Create {count} {difficulty}-level multiple-choice questions from the study notes below. "
        "Use only facts found in the notes. Reply with ONLY a JSON array. Each item must be "
        '{"question": str, "options": [4 strings], "correct": index 0-3, "explanation": str}.\n\n'
        "NOTES:\n" + text[:12000])
    body = json.dumps({"model": model, "max_tokens": 4000,
                       "messages": [{"role": "user", "content": prompt}]}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body, method="POST",
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    out = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    items = json.loads(out[out.find("["): out.rfind("]") + 1])
    clean = []
    for it in items:
        opts = it.get("options")
        if (isinstance(opts, list) and len(opts) == 4 and isinstance(it.get("correct"), int)
                and 0 <= it["correct"] <= 3 and it.get("question")):
            clean.append({"question": str(it["question"]), "options": [str(o) for o in opts],
                          "correct": it["correct"], "explanation": str(it.get("explanation", "")),
                          "difficulty": difficulty})
    if not clean:
        raise ValueError("The AI reply did not contain usable questions.")
    return clean[:count]


@app.route("/quiz-generator", methods=["GET", "POST"])
def quiz_generator():
    ai_available = bool(os.environ.get("ANTHROPIC_API_KEY"))
    if request.method == "POST":
        file = request.files.get("file")
        difficulty = request.form.get("difficulty", "medium")
        mode = request.form.get("mode", "demo")
        count = request.form.get("count", type=int)
        if file is None or not file.filename:
            flash("Please choose a PDF, DOCX or TXT file to upload.", "error")
            return redirect(url_for("quiz_generator"))
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in ALLOWED_EXTENSIONS:
            flash("Unsupported file type. Please upload a PDF, DOCX or TXT file.", "error")
            return redirect(url_for("quiz_generator"))
        if count is None or not 3 <= count <= 15:
            flash("Choose between 3 and 15 questions.", "error")
            return redirect(url_for("quiz_generator"))
        if difficulty not in ("easy", "medium", "hard"):
            difficulty = "medium"

        safe_name = secure_filename(file.filename) or f"notes.{ext}"
        path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex[:8]}_{safe_name}")
        file.save(path)
        try:
            text = extract_text(path, ext)
        except Exception:
            flash("This file could not be read. It may be damaged or not a real " + ext.upper() + " file.", "error")
            return redirect(url_for("quiz_generator"))
        if len(re.sub(r"\s+", " ", text).strip()) < 200:
            flash("Very little text was found. Scanned PDFs (images) are not supported; "
                  "upload a file with selectable text.", "error")
            return redirect(url_for("quiz_generator"))

        used_mode, questions = "demo", None
        if mode == "ai":
            try:
                questions, used_mode = generate_with_ai(text, count, difficulty), "ai"
            except (ValueError, KeyError, urllib.error.URLError, json.JSONDecodeError, TimeoutError):
                flash("AI mode was not available, so the local demo generator was used instead.", "info")
        if questions is None:
            try:
                questions = generate_demo(text, count, difficulty)
            except ValueError as err:
                flash(str(err), "error")
                return redirect(url_for("quiz_generator"))

        batch = uuid.uuid4().hex[:8]
        for q in questions:
            db.execute(
                "INSERT INTO generated_questions (batch_id, source_file, question, options, correct, explanation,"
                " difficulty, mode, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (batch, safe_name, q["question"], json.dumps(q["options"]), q["correct"], q["explanation"],
                 q["difficulty"], used_mode, now_text()))
        log_activity("quiz", f"{len(questions)} questions from {safe_name}")
        msg = f"Generated {len(questions)} questions. Review them below."
        if len(questions) < count:
            msg += f" (The file only had enough material for {len(questions)}.)"
        flash(msg, "success")
        return redirect(url_for("review", batch=batch, status="pending"))

    batches = db.query(
        "SELECT batch_id, source_file, mode, COUNT(*) AS n, MAX(created_at) AS created_at FROM generated_questions"
        " GROUP BY batch_id ORDER BY MAX(id) DESC LIMIT 5")
    return render_template("quiz_generator.html", ai_available=ai_available, batches=batches, max_mb=MAX_UPLOAD_MB)


@app.route("/review")
def review():
    status = request.args.get("status", "pending")
    batch = request.args.get("batch")
    where, args = [], []
    if batch:
        where.append("batch_id=?")
        args.append(batch)
    counts = {s: 0 for s in ("pending", "approved", "rejected")}
    for r in db.query("SELECT status, COUNT(*) AS n FROM generated_questions" +
                      (" WHERE batch_id=?" if batch else "") + " GROUP BY status", args):
        counts[r["status"]] = r["n"]
    if status in counts:
        where.append("status=?")
        args.append(status)
    rows = db.query("SELECT * FROM generated_questions" + (" WHERE " + " AND ".join(where) if where else "") +
                    " ORDER BY id", args)
    items = [{**dict(r), "options": json.loads(r["options"])} for r in rows]
    return render_template("review.html", items=items, status=status, batch=batch, counts=counts)


@app.route("/review/<int:qid>", methods=["POST"])
def review_update(qid):
    q = db.query("SELECT * FROM generated_questions WHERE id=?", (qid,), one=True)
    if q is None:
        abort(404)
    back = url_for("review", status=request.form.get("return_status", "pending"),
                   batch=request.form.get("return_batch") or None)
    action = request.form.get("action", "save")
    question = request.form.get("question", "").strip()
    options = [request.form.get(f"opt{i}", "").strip() for i in range(4)]
    correct = request.form.get("correct", type=int)
    explanation = request.form.get("explanation", "").strip()
    if not question or not all(options) or correct not in (0, 1, 2, 3):
        flash("Each question needs question text, four options and one correct answer.", "error")
        return redirect(back)
    status = {"approve": "approved", "reject": "rejected", "pending": "pending"}.get(action, q["status"])
    db.execute("UPDATE generated_questions SET question=?, options=?, correct=?, explanation=?, status=? WHERE id=?",
               (question, json.dumps(options), correct, explanation, status, qid))
    log_activity("review", f"Question {qid}: {status}")
    flash({"approved": "Question approved.", "rejected": "Question rejected.",
           "pending": "Question moved back to pending."}.get(status, "Changes saved."), "success")
    return redirect(back)


@app.route("/review/export")
def review_export():
    """Download approved questions as a CSV file."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Question", "Option A", "Option B", "Option C", "Option D", "Correct", "Explanation", "Difficulty", "Source"])
    for r in db.query("SELECT * FROM generated_questions WHERE status='approved' ORDER BY id"):
        o = json.loads(r["options"])
        writer.writerow([r["question"], *o, "ABCD"[r["correct"]], r["explanation"], r["difficulty"], r["source_file"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=approved_questions.csv"})


# ----------------------------------------------------------------------------
# Progress dashboard
# ----------------------------------------------------------------------------
@app.route("/progress")
def progress():
    history = db.query("SELECT id, skill, score, total, percent, taken_at FROM assessments ORDER BY id DESC")
    chrono = list(reversed(history))
    labels = [f"#{i + 1} {a['taken_at'][5:10]}" for i, a in enumerate(chrono)]
    trend_sets = []
    for s in SKILLS:
        data = [a["percent"] if a["skill"] == s["name"] else None for a in chrono]
        if any(v is not None for v in data):
            trend_sets.append({"label": s["name"], "data": data})
    trend = {"type": "line", "labels": labels, "datasets": trend_sets}

    today = datetime.now().date()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    since = days[0].strftime("%Y-%m-%d")
    counts = Counter((r["created_at"][:10], r["kind"]) for r in db.query(
        "SELECT kind, created_at FROM activity_log WHERE created_at >= ?", (since,)))
    kinds = [("assessment", "Assessments"), ("course", "Courses completed"),
             ("quiz", "Quizzes generated"), ("review", "Questions reviewed")]
    weekly = {"type": "stacked", "labels": [d.strftime("%a %d") for d in days],
              "datasets": [{"label": label, "data": [counts[(d.strftime("%Y-%m-%d"), k)] for d in days]}
                           for k, label in kinds]}
    weekly_total = sum(sum(d["data"]) for d in weekly["datasets"])

    done_courses = [c for c in load_courses() if c["completed"]]
    done_courses.sort(key=lambda c: c["completed_at"] or "", reverse=True)

    rows = skill_rows()
    assessed = sum(1 for r in rows if r["percent"] is not None)
    best = max([a["percent"] for a in history], default=0)
    improved = False
    for s in SKILLS:
        scores = [a["percent"] for a in chrono if a["skill"] == s["name"]]
        if len(scores) >= 2 and scores[-1] > scores[0]:
            improved = True
    generated = db.query("SELECT COUNT(DISTINCT batch_id) AS n FROM generated_questions", one=True)["n"]
    approved = db.query("SELECT COUNT(*) AS n FROM generated_questions WHERE status='approved'", one=True)["n"]
    milestones = [
        ("First assessment", "Complete any skill assessment.", bool(history)),
        ("Full skills profile", "Assess all five skills.", assessed == len(SKILLS)),
        ("Strong result", f"Score {STRONG}% or more in a skill.", best >= STRONG),
        ("Level up", "Retake a skill and improve your score.", improved),
        ("First course done", "Mark a course as completed.", len(done_courses) >= 1),
        ("Three courses done", "Complete three courses.", len(done_courses) >= 3),
        ("Quiz creator", "Generate questions from your own notes.", generated >= 1),
        ("Quality reviewer", "Approve five generated questions.", approved >= 5),
    ]
    checklist = db.query("SELECT * FROM checklist ORDER BY id")
    return render_template("progress.html", history=history, trend=trend, weekly=weekly,
                           weekly_total=weekly_total, done_courses=done_courses, milestones=milestones,
                           checklist=checklist)


@app.route("/checklist/<int:item_id>", methods=["POST"])
def toggle_checklist(item_id):
    db.execute("UPDATE checklist SET done = 1 - done WHERE id=?", (item_id,))
    return redirect(url_for("progress") + "#checklist")


@app.route("/reset", methods=["POST"])
def reset():
    db.reset_demo_data()
    flash("Demo data cleared. You can start the demonstration again.", "info")
    return redirect(url_for("dashboard"))


# ----------------------------------------------------------------------------
# Error pages (rendered with base.html so no extra template is needed)
# ----------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(_):
    return render_template("base.html", error_title="Page not found",
                           error_text="That page does not exist. Use the menu to go back."), 404


@app.errorhandler(413)
def too_large(_):
    flash(f"That file is too large. The limit is {MAX_UPLOAD_MB} MB.", "error")
    return redirect(url_for("quiz_generator"))


@app.errorhandler(500)
def server_error(_):
    return render_template("base.html", error_title="Something went wrong",
                           error_text="An unexpected error occurred. Please go back and try again."), 500


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG") == "1"
    if not debug:
        threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000, debug=debug)
