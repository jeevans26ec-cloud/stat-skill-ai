# StatSkill AI

An AI-enabled learning platform for Indian government statistical officers. It finds competency gaps, recommends
courses, generates multiple-choice quizzes from uploaded notes (with teacher review) and tracks learning progress.

Built with **Python Flask**, **SQLite**, **HTML/CSS** and **vanilla JavaScript**. Charts use Chart.js. No paid services are needed.

## Run on Windows (PowerShell)

1. Install Python 3.10 or newer from python.org (tick "Add python.exe to PATH").
2. Open PowerShell in the project folder:

```powershell
cd path\to\StatSkill-AI
python -m pip install -r requirements.txt
python app.py
```

The site opens at **http://127.0.0.1:5000** (a browser tab also opens automatically). Stop it with `Ctrl + C`.

The SQLite database (`instance/statskill.db`) is created automatically on first run.
Chart.js loads from a CDN; with no internet the charts fall back to simple bars and everything else still works.

## Hackathon demonstration (about 5 minutes)

1. Open the **Dashboard**.
2. Click **Start Assessment** and choose **Data Analytics**.
3. Answer the questions one at a time (Next / Previous) and click **Submit**.
4. Read the **Skill Gap Report**: colour-coded bars, strengths, focus areas, recommended courses and learning plan.
5. Open **Courses** and use **Explore Course** on a recommended card.
6. Open **Quiz Generator** and upload a notes file. A ready-made `sample_notes.txt` is included.
7. Generate questions, then on **Review Questions** edit, approve or reject them.
8. Back in **Courses**, click **Mark Completed**.
9. Open **Progress** to see the updated chart, history, milestones and checklist.

Tip: use **Reset demo data** on the Progress page to start again from a clean state.

## Pages

| Page | What it does |
|------|--------------|
| Dashboard | Overall score, skills assessed, courses completed, progress %, skill chart, recommendations |
| Assessment | Five skills, 6 MCQs each, one question at a time, scored in Python and saved to SQLite |
| Skill Gap Report | Scores per skill, strong/weak lists, recommended courses, week-by-week plan, answer review |
| Courses | Sample course cards with details dialog, skill filter and Mark Completed |
| Quiz Generator | Upload PDF, DOCX or TXT (max 5 MB), choose count and difficulty, generate MCQs |
| Review Questions | Edit, approve or reject generated questions; download approved ones as CSV |
| Progress | History, score trend, weekly activity, completed courses, milestones, checklist |

## How things are calculated

- **Level of a skill** (latest assessment): Strong 75% or more, Developing 50-74%, Needs work under 50%.
- **Overall competency score**: average of the latest result for each assessed skill.
- **Learning progress**: 50% for skills assessed (out of 5) plus 50% for courses completed (goal of 5).
- **Recommendations**: uncompleted courses that cover weak or developing skills, biggest gap first.

## AI Quiz Generator modes

- **Local demo mode (default)**: works offline with no key. It chooses important sentences, hides a key term and builds wrong options from the same document.
- **AI mode (optional)**: set an API key on the server before starting the app. The key is read from the environment and never sent to the browser.

```powershell
$env:ANTHROPIC_API_KEY = "your-key-here"
$env:ANTHROPIC_MODEL = "claude-sonnet-5-5"   # optional
python app.py
```

If AI mode fails, the app falls back to demo mode and tells the user.

## Preparing for iGOT Karmayogi integration

All courses come from one function, `load_courses()` in `app.py`. Today it reads the **sample courses** in SQLite
(clearly labelled "Sample course", with no links). To connect the real catalogue, change that function to fetch and
return courses with the same fields (`title`, `provider`, `hours`, `difficulty`, `skills`, `description`, `source`, `url`).
When a course has a `url`, the details dialog automatically shows an **Open course** button. No official links are invented.

## Project structure

```text
StatSkill-AI/
├── app.py              Flask routes, scoring, recommendations, quiz generation
├── database.py         SQLite schema, sample questions and courses
├── requirements.txt
├── sample_notes.txt    Example notes for the quiz generator demo
├── templates/          base.html plus one template per page
├── static/css/style.css
├── static/js/script.js
├── uploads/            Uploaded files are saved here
└── instance/statskill.db   Created automatically
```

## Notes and limits

- Scanned PDFs (images of text) cannot be read. Use files with selectable text.
- This is a single-user local demonstration. There is no login.
- Set the `SECRET_KEY` environment variable if you deploy it anywhere beyond a local machine.
- Set `FLASK_DEBUG=1` to enable Flask debug mode while developing.
