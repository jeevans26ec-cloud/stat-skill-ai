"""
database.py - SQLite setup and small helper functions.

The database file is created automatically at instance/statskill.db
the first time the app starts. No manual setup is needed.
"""
import json
import os
import sqlite3

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
DB_PATH = os.path.join(INSTANCE_DIR, "statskill.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (          -- built-in assessment questions
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill TEXT NOT NULL,
    text TEXT NOT NULL,
    options TEXT NOT NULL,                      -- JSON list of 4 options
    correct INTEGER NOT NULL,                   -- index (0-3) of the right option
    explanation TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assessments (        -- one row per submitted assessment
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill TEXT NOT NULL,
    score INTEGER NOT NULL,
    total INTEGER NOT NULL,
    percent INTEGER NOT NULL,
    details TEXT NOT NULL,                      -- JSON: each question, answer, result
    taken_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (            -- sample course catalogue
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    provider TEXT NOT NULL,
    hours INTEGER NOT NULL,
    difficulty TEXT NOT NULL,
    skills TEXT NOT NULL,                       -- comma separated skill names
    description TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'sample',      -- 'sample' now, 'igot' after integration
    url TEXT,                                   -- stays empty for sample courses
    completed INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS generated_questions (-- AI Quiz Generator output
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    source_file TEXT NOT NULL,
    question TEXT NOT NULL,
    options TEXT NOT NULL,
    correct INTEGER NOT NULL,
    explanation TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    mode TEXT NOT NULL,                         -- 'demo' or 'ai'
    status TEXT NOT NULL DEFAULT 'pending',     -- pending / approved / rejected
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity_log (       -- feeds the weekly learning chart
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,                         -- assessment / course / quiz / review
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checklist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);
"""

# (skill, question, [4 options], index of correct option, explanation)
QUESTIONS = [
    ("Data Analytics", "What should you do first when you receive a new dataset?",
     ["Build a prediction model", "Explore the data for missing values and errors", "Publish charts straight away", "Delete every row with a blank"], 1,
     "Profiling the data first reveals quality problems that would affect every later step."),
    ("Data Analytics", "Which technique fills missing numeric values with the column average?",
     ["Mean imputation", "Normalisation", "Stratified sampling", "Pivoting"], 0,
     "Mean imputation replaces blanks with the mean of the available values."),
    ("Data Analytics", "A pivot table is mainly used to:",
     ["Encrypt a dataset", "Summarise records by categories", "Convert text to speech", "Remove file passwords"], 1,
     "Pivot tables group and summarise rows, such as totals by state and year."),
    ("Data Analytics", "Which of these is most likely an outlier in a household survey?",
     ["Income of Rs 24,000 per month", "Income 200 times larger than every other household", "A household with 4 members", "A blank cell"], 1,
     "An outlier sits far outside the pattern of the other values and should be checked."),
    ("Data Analytics", "Which file format stores plain text values separated by commas?",
     ["XLSX", "PDF", "DOCX", "CSV"], 3,
     "CSV stands for comma-separated values and opens in any spreadsheet tool."),
    ("Data Analytics", "Data cleaning includes:",
     ["Fixing duplicates, inconsistent labels and invalid entries", "Choosing chart colours", "Writing the final summary", "Backing up the server"], 0,
     "Cleaning makes the data consistent and correct before analysis."),

    ("Statistics", "What is the median of 3, 5, 7, 9 and 100?",
     ["5", "7", "24.8", "100"], 1,
     "The middle value of the ordered list is 7. The mean (24.8) is pulled up by the extreme value."),
    ("Statistics", "Standard deviation measures:",
     ["The middle value", "How spread out values are around the mean", "The most frequent value", "The sample size"], 1,
     "A larger standard deviation means the values are more spread out."),
    ("Statistics", "Which sampling method gives every unit an equal chance of selection?",
     ["Convenience sampling", "Quota sampling", "Simple random sampling", "Purposive sampling"], 2,
     "In simple random sampling each unit has the same probability of being chosen."),
    ("Statistics", "The p-value is 0.02 and the significance level is 0.05. What is the usual decision?",
     ["Accept the null hypothesis as proven", "Reject the null hypothesis", "Collect no more data", "Conclude the effect is large"], 1,
     "A p-value below the significance level leads us to reject the null hypothesis."),
    ("Statistics", "A correlation of -0.9 between two variables suggests:",
     ["No relationship", "A weak positive relationship", "A strong negative relationship", "That one variable causes the other"], 2,
     "Values near -1 show a strong negative relationship. Correlation alone does not prove causation."),
    ("Statistics", "Which measure is least affected by extreme values?",
     ["Mean", "Range", "Variance", "Median"], 3,
     "The median depends on position, so extreme values hardly change it."),

    ("Excel", "Which function looks up a value in the first column of a table and returns a value from another column?",
     ["VLOOKUP", "SUMIF", "CONCAT", "ROUND"], 0,
     "VLOOKUP searches the first column and returns a value from the same row."),
    ("Excel", "What does =AVERAGE(B2:B11) return?",
     ["The sum of B2:B11", "The mean of the 10 values in B2:B11", "The number of cells in B2:B11", "The largest value in B2:B11"], 1,
     "AVERAGE adds the numbers and divides by how many there are."),
    ("Excel", "Which cell reference stays fixed when a formula is copied?",
     ["B2", "B2:B3", "$B$2", "[B2]"], 2,
     "Dollar signs make a reference absolute, so it does not move when copied."),
    ("Excel", "Which feature highlights cells that meet a rule, such as values below 50?",
     ["Freeze Panes", "Conditional Formatting", "Data Validation", "Protect Sheet"], 1,
     "Conditional Formatting changes cell appearance automatically based on rules."),
    ("Excel", "Which function counts the cells that meet one condition?",
     ["COUNTA", "LEN", "COUNTIF", "SUMPRODUCT"], 2,
     "COUNTIF counts cells matching a condition. COUNTA only counts non-blank cells."),
    ("Excel", "Data Validation is used to:",
     ["Draw charts", "Restrict what can be entered in a cell", "Merge several workbooks", "Recover deleted sheets"], 1,
     "Validation rules, such as a drop-down list, keep entries consistent."),

    ("Data Visualization", "Which chart is best for showing change over time?",
     ["Pie chart", "Line chart", "Treemap", "Donut chart"], 1,
     "Lines connect points in order, so trends over time are easy to see."),
    ("Data Visualization", "Which chart is best for comparing totals across categories, such as population by state?",
     ["Line chart", "Gauge", "Bar chart", "Area chart"], 2,
     "Bar lengths are easy to compare across categories."),
    ("Data Visualization", "A histogram shows:",
     ["The distribution of a numeric variable", "Parts of a whole", "Geographic boundaries", "A hierarchy"], 0,
     "Histograms group numeric values into bins to show their distribution."),
    ("Data Visualization", "What is a common problem with 3D pie charts?",
     ["They cannot be printed", "They hide the title", "They need colour blind mode", "They distort proportions and make comparison harder"], 3,
     "Perspective changes how big slices look, which misleads readers."),
    ("Data Visualization", "Why should a bar chart's value axis normally start at zero?",
     ["To make bars look taller", "Bar length shows the value, so cutting the axis misleads", "It is a software default", "To save space"], 1,
     "Truncating the axis exaggerates differences between bars."),
    ("Data Visualization", "Which is good practice for accessible charts?",
     ["Rely on red and green alone", "Use clear labels, good contrast and colour-blind-safe palettes", "Use as many colours as possible", "Remove axis labels"], 1,
     "Accessible charts do not depend on colour alone and stay readable for everyone."),

    ("Research Methods", "A good research question should be:",
     ["Clear, focused and researchable", "As broad as possible", "A statement of opinion", "Impossible to measure"], 0,
     "A clear, focused question guides data collection and analysis."),
    ("Research Methods", "Which of these is a primary data source?",
     ["A census report published last year", "A survey you design and conduct", "A newspaper article", "A textbook"], 1,
     "Primary data is collected first-hand for your own study."),
    ("Research Methods", "Which description fits qualitative data?",
     ["Exact measurements", "Counts of households", "Non-numeric descriptions such as interview responses", "Calculated ratios"], 2,
     "Qualitative data captures meanings and descriptions rather than numbers."),
    ("Research Methods", "What is a sampling frame?",
     ["The list of units from which a sample is drawn", "The statistical software used", "The format of the report", "The border of a chart"], 0,
     "A good frame covers the whole target population."),
    ("Research Methods", "Which wording helps reduce response bias in a survey?",
     ["Leading wording", "Long jargon", "Neutral and clear wording", "Double-barrelled questions"], 2,
     "Neutral, simple questions do not push respondents toward an answer."),
    ("Research Methods", "Pilot testing a questionnaire helps to:",
     ["Eliminate sampling error", "Replace the sample", "Publish results early", "Find unclear questions before the full survey"], 3,
     "A small trial run exposes confusing or badly ordered questions."),
]

# (title, provider, hours, difficulty, skills, description)
# These are SAMPLE courses for the demonstration. No official links are included.
COURSES = [
    ("Data Analytics Foundations", "Sample Statistics Training Unit", 6, "Beginner", "Data Analytics",
     "An introduction to the analytics workflow: asking questions, preparing data, exploring it and sharing findings."),
    ("Cleaning and Preparing Survey Data", "Sample Statistics Training Unit", 5, "Intermediate", "Data Analytics,Statistics",
     "Practical methods for finding duplicates, missing values and outliers in survey and administrative data."),
    ("Descriptive Statistics for Officers", "Sample Statistics Training Unit", 8, "Beginner", "Statistics",
     "Averages, spread, distributions and simple indicators explained with official statistics examples."),
    ("Hypothesis Testing in Practice", "Sample Analytics Academy", 10, "Intermediate", "Statistics,Research Methods",
     "Learn how to set up hypotheses, choose a test, read p-values and report results responsibly."),
    ("Excel for Statistical Work", "Sample Digital Skills Centre", 6, "Beginner", "Excel",
     "Formulas, references, sorting, filtering and conditional formatting for everyday statistical tasks."),
    ("Advanced Excel: Pivot Tables and Lookups", "Sample Digital Skills Centre", 7, "Intermediate", "Excel,Data Analytics",
     "Summarise large tables with pivot tables and combine sheets using lookup functions."),
    ("Data Visualization Essentials", "Sample Analytics Academy", 5, "Beginner", "Data Visualization",
     "Choose the right chart, avoid misleading graphics and design clear, accessible visuals."),
    ("Dashboards for Decision Makers", "Sample Analytics Academy", 9, "Advanced", "Data Visualization,Data Analytics",
     "Plan, build and present dashboards that turn indicators into decisions."),
    ("Survey Design and Sampling", "Sample Research Methods Institute", 8, "Intermediate", "Research Methods,Statistics",
     "Questionnaire design, sampling frames, sample size and reducing bias in field surveys."),
    ("Research Methods for Policy Evidence", "Sample Research Methods Institute", 6, "Beginner", "Research Methods",
     "From research question to evidence: data sources, methods and how to interpret findings."),
    ("Python for Official Statistics", "Sample Analytics Academy", 12, "Advanced", "Data Analytics,Statistics",
     "Automate cleaning, analysis and reporting with Python and pandas on official datasets."),
]

CHECKLIST = [
    "Complete the Data Analytics assessment",
    "Review your skill gap report",
    "Explore at least one recommended course",
    "Generate a quiz from your own notes",
    "Approve five generated questions",
]


def get_connection():
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def query(sql, args=(), one=False):
    """Run a SELECT. Returns a list of rows, or a single row/None if one=True."""
    conn = get_connection()
    try:
        rows = conn.execute(sql, args).fetchall()
    finally:
        conn.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, args=()):
    """Run INSERT/UPDATE/DELETE. Returns the id of the last inserted row."""
    conn = get_connection()
    try:
        cur = conn.execute(sql, args)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def init_db():
    """Create tables and fill them with sample data (only if they are empty)."""
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO questions (skill, text, options, correct, explanation) VALUES (?,?,?,?,?)",
                [(s, t, json.dumps(o), c, e) for s, t, o, c, e in QUESTIONS])
        if conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO courses (title, provider, hours, difficulty, skills, description) VALUES (?,?,?,?,?,?)",
                COURSES)
        if conn.execute("SELECT COUNT(*) FROM checklist").fetchone()[0] == 0:
            conn.executemany("INSERT INTO checklist (label) VALUES (?)", [(c,) for c in CHECKLIST])
        conn.commit()
    finally:
        conn.close()


def reset_demo_data():
    """Clear all progress so the demonstration can be run again from scratch."""
    conn = get_connection()
    try:
        conn.execute("DELETE FROM assessments")
        conn.execute("DELETE FROM generated_questions")
        conn.execute("DELETE FROM activity_log")
        conn.execute("UPDATE courses SET completed = 0, completed_at = NULL")
        conn.execute("UPDATE checklist SET done = 0")
        conn.commit()
    finally:
        conn.close()
