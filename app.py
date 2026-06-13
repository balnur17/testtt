import os
import json
from flask import Flask, request, jsonify, render_template_string, redirect, url_for, session, send_from_directory
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import secrets
from collections import defaultdict

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('data', exist_ok=True)
os.makedirs('data/listening', exist_ok=True)

ADMIN_PASSWORD = "teacher123"

# Файлы данных
ANSWERS_FILE = "data/answers.json"
DEADLINES_FILE = "data/deadlines.json"
FEEDBACK_FILE = "data/feedback.json"
POINTS_FILE = "data/points.json"
BADGES_FILE = "data/badges.json"

# Файлы структур заданий
VOCAB_FILE = "data/vocab.json"
GRAMMAR_FILE = "data/grammar.json"
READING_FILE = "data/reading.json"
LISTENING_FILE = "data/listening.json"
SPEAKING_FILE = "data/speaking.json"
PRONUNCIATION_FILE = "data/pronunciation.json"
WRITING_FILE = "data/writing.json"

def init_json(path, default):
    if not os.path.exists(path):
        with open(path, 'w') as f:
            json.dump(default, f, indent=2)

# Инициализация структур с примерами (чтобы сразу были видны типы)
init_json(VOCAB_FILE, {
    "type": "write_word",
    "data": [
        {"definition": "Skilled in using digital technology.", "word": "tech savvy"},
        {"definition": "Born during the age of digital technology.", "word": "digital native"}
    ]
})
init_json(GRAMMAR_FILE, {
    "type": "transform",
    "data": [
        {"prompt": "Rewrite in passive: 'They built a house.'", "expected": "A house was built by them."}
    ]
})
init_json(READING_FILE, {
    "type": "comprehension_questions",
    "data": {
        "text": "The Earth is the third planet from the Sun. It is the only astronomical object known to harbor life.",
        "questions": [
            {"text": "What is the position of Earth from the Sun?", "options": ["first", "second", "third", "fourth"], "correct": "third"},
            {"text": "Is Earth known to harbor life?", "options": ["yes", "no"], "correct": "yes"}
        ]
    }
})
init_json(LISTENING_FILE, {
    "type": "listen_and_choose",
    "data": {
        "youtube_url": "",
        "audio_file": "",
        "questions": [
            {"question": "What is the main topic?", "options": ["Option A", "Option B", "Option C"], "correct": "Option A"}
        ]
    }
})
init_json(SPEAKING_FILE, {
    "type": "describe_object",
    "data": {
        "objects": ["book", "phone", "computer", "car", "tree"],
        "prompt": "Describe the object in 30 seconds. What is it used for? What are its features?"
    }
})
init_json(PRONUNCIATION_FILE, {
    "type": "repeat_word",
    "data": {"items": ["thought", "though", "tough"]}
})
init_json(WRITING_FILE, {
    "type": "essay",
    "data": {"topic": "Write about your favorite English word", "instructions": "At least 100 words."}
})

init_json(ANSWERS_FILE, [])
init_json(DEADLINES_FILE, {})
init_json(FEEDBACK_FILE, [])
init_json(POINTS_FILE, {})
init_json(BADGES_FILE, {})

def load_json(path):
    with open(path, 'r') as f:
        return json.load(f)

def save_json(path, data):
    with open(path, 'w') as f:
        json.dump(data, f, indent=2)

# ---------- Баллы и бейджи ----------
def recalc_total_points(student):
    answers = load_json(ANSWERS_FILE)
    total = 0
    for ans in answers:
        if ans.get('student_name') == student and ans.get('teacher_score') is not None:
            total += ans['teacher_score']
    points = load_json(POINTS_FILE)
    points[student] = total
    save_json(POINTS_FILE, points)
    return total

def update_points_and_badges_for_student(student):
    total = recalc_total_points(student)
    badges = load_json(BADGES_FILE)
    if student not in badges:
        badges[student] = []
    current = badges[student]
    new_badges = []
    # Баллы
    if total >= 50 and "50 Points" not in current:
        new_badges.append("50 Points")
    if total >= 100 and "100 Points" not in current:
        new_badges.append("100 Points")
    if total >= 200 and "200 Points" not in current:
        new_badges.append("200 Points")
    if total >= 500 and "500 Points" not in current:
        new_badges.append("500 Points")
    # Количество отправок
    answers = load_json(ANSWERS_FILE)
    user_answers = [a for a in answers if a['student_name'] == student]
    if len(user_answers) >= 1 and "First Submission" not in current:
        new_badges.append("First Submission")
    vocab_cnt = len([a for a in user_answers if a['segment'] == 'vocabulary'])
    if vocab_cnt >= 5 and "Vocabulary Master" not in current:
        new_badges.append("Vocabulary Master")
    grammar_cnt = len([a for a in user_answers if a['segment'] == 'grammar'])
    if grammar_cnt >= 3 and "Grammar Guru" not in current:
        new_badges.append("Grammar Guru")
    speaking_cnt = len([a for a in user_answers if a['segment'] == 'speaking'])
    if speaking_cnt >= 3 and "Speaking Star" not in current:
        new_badges.append("Speaking Star")
    # Дедлайны
    deadlines = load_json(DEADLINES_FILE)
    on_time = True
    for a in user_answers:
        seg = a['segment']
        if seg in deadlines and deadlines[seg].get('end'):
            try:
                if datetime.fromisoformat(a['timestamp']) > datetime.fromisoformat(deadlines[seg]['end']):
                    on_time = False
                    break
            except:
                pass
    if on_time and len(user_answers) >= 3 and "Diligent Learner" not in current:
        new_badges.append("Diligent Learner")
    # Perfect Week
    dates = sorted(set(datetime.fromisoformat(a['timestamp']).date() for a in user_answers))
    max_consecutive = 1
    conseq = 1
    for i in range(1, len(dates)):
        if (dates[i] - dates[i-1]).days == 1:
            conseq += 1
            max_consecutive = max(max_consecutive, conseq)
        else:
            conseq = 1
    if max_consecutive >= 7 and "Perfect Week" not in current:
        new_badges.append("Perfect Week")
    if new_badges:
        badges[student] = current + new_badges
        save_json(BADGES_FILE, badges)

def get_leaderboard():
    points = load_json(POINTS_FILE)
    sorted_users = sorted(points.items(), key=lambda x: x[1], reverse=True)[:5]
    return [{"name": name, "points": pts} for name, pts in sorted_users]

def get_activity_chart_data():
    answers = load_json(ANSWERS_FILE)
    counter = defaultdict(int)
    for a in answers:
        try:
            dt = datetime.fromisoformat(a['timestamp']).date()
            counter[dt.isoformat()] += 1
        except:
            pass
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=29)
    dates = []
    counts = []
    for i in range(30):
        d = start_date + timedelta(days=i)
        dates.append(d.strftime("%d.%m"))
        counts.append(counter.get(d.isoformat(), 0))
    return dates, counts

# ------------------------------------------------------------
# СТУДЕНЧЕСКАЯ СТРАНИЦА (полная поддержка всех типов)
# ------------------------------------------------------------
STUDENT_PAGE = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <title>engnest · платформа для домашних заданий по английскому</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0-beta3/css/all.min.css">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        @keyframes gradientBG { 0% { background-position: 0% 50%; } 50% { background-position: 100% 50%; } 100% { background-position: 0% 50%; } }
        body {
            background: linear-gradient(125deg, #0f172a, #0b1120, #111827);
            background-size: 200% 200%;
            animation: gradientBG 15s ease infinite;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: #f1f5f9;
            padding: 2rem 1.5rem;
            min-height: 100vh;
        }
        .container { max-width: 1400px; margin: 0 auto; }
        .logo-area { text-align: center; margin-bottom: 2rem; }
        .logo-text { font-family: 'Outfit', sans-serif; font-size: 3rem; font-weight: 800; color: #eab308; letter-spacing: -0.5px; text-shadow: 0 2px 5px rgba(0,0,0,0.2); }
        .logo-sub { font-size: 0.75rem; color: #94a3b8; margin-top: 0.2rem; }
        .name-card {
            background: rgba(15,23,42,0.5);
            backdrop-filter: blur(16px);
            border-radius: 2rem;
            padding: 0.8rem 2rem;
            margin: 1.5rem 0;
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            border: 1px solid rgba(59,130,246,0.4);
        }
        .name-card i { color: #eab308; font-size: 1.3rem; }
        .name-card input { background: #0f172a; border: 1px solid #3b82f6; border-radius: 2rem; padding: 0.6rem 1.5rem; font-size: 1rem; width: 280px; color: white; transition: 0.2s; }
        .name-card input:focus { border-color: #eab308; outline: none; box-shadow: 0 0 0 3px rgba(234,179,8,0.3); }
        .points-display { background: #eab308; color: #0f172a; padding: 0.3rem 1rem; border-radius: 2rem; font-weight: bold; }
        .dashboard { display: flex; flex-wrap: wrap; gap: 2rem; }
        .main-content { flex: 3; min-width: 280px; }
        .sidebar { flex: 1.2; min-width: 260px; }
        .segments { display: flex; flex-wrap: wrap; gap: 1.2rem; justify-content: center; margin: 2rem 0; }
        .segment-card {
            background: rgba(15,23,42,0.5);
            backdrop-filter: blur(12px);
            border-radius: 2rem;
            padding: 1rem 0.8rem;
            width: 120px;
            text-align: center;
            cursor: pointer;
            transition: all 0.25s ease;
            border: 1px solid rgba(59,130,246,0.3);
            position: relative;
        }
        .segment-card i { font-size: 2rem; background: linear-gradient(135deg, #c084fc, #3b82f6); -webkit-background-clip: text; background-clip: text; color: transparent; margin-bottom: 0.5rem; }
        .segment-card h2 { font-size: 1rem; font-weight: 600; }
        .segment-card:hover { transform: translateY(-5px); border-color: #3b82f6; background: rgba(30,50,80,0.6); box-shadow: 0 15px 25px -10px rgba(59,130,246,0.3); }
        .segment-card.active { border-color: #eab308; background: rgba(234,179,8,0.12); box-shadow: 0 0 20px rgba(234,179,8,0.2); }
        .segment-card.disabled { opacity: 0.4; filter: grayscale(0.3); cursor: not-allowed; transform: none; pointer-events: none; }
        .deadline-indicator { position: absolute; top: 8px; right: 8px; width: 12px; height: 12px; border-radius: 50%; }
        .status-green { background-color: #22c55e; box-shadow: 0 0 6px #22c55e; }
        .status-red { background-color: #ef4444; box-shadow: 0 0 6px #ef4444; }
        .status-gray { background-color: #6b7280; }
        .content-panel {
            background: rgba(15,25,45,0.6);
            backdrop-filter: blur(20px);
            border-radius: 2.5rem;
            padding: 2rem;
            margin-top: 1.5rem;
            border: 1px solid rgba(59,130,246,0.3);
            box-shadow: 0 25px 40px -12px black;
            display: none;
        }
        .content-panel.active-panel { display: block; animation: fadeSlideUp 0.4s ease; }
        @keyframes fadeSlideUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }
        .section-title { font-size: 1.6rem; font-weight: 700; border-left: 5px solid #eab308; padding-left: 1.2rem; margin-bottom: 1.8rem; }
        .task-card { background: #0f172a; border-radius: 1.5rem; padding: 1.2rem; border: 1px solid #2d3e5e; margin-bottom: 1rem; }
        .task-card p { margin-bottom: 0.5rem; }
        input, textarea, select { background: #0f172a; border: 1px solid #3b82f6; border-radius: 1rem; padding: 0.7rem; color: white; width: 100%; margin-bottom: 0.5rem; }
        button, .submit-btn { background: linear-gradient(95deg, #3b82f6, #6366f1); border: none; border-radius: 2rem; padding: 0.6rem 1.4rem; font-weight: 600; cursor: pointer; transition: 0.2s; color: white; }
        button:hover { filter: brightness(1.05); transform: scale(0.98); }
        .submit-btn { background: linear-gradient(95deg, #10b981, #059669); width: 100%; margin-top: 1rem; }
        .record-controls { display: flex; gap: 1rem; justify-content: center; margin: 1rem 0; }
        .random-app-name { background: #1e293b; display: inline-block; padding: 0.3rem 1.2rem; border-radius: 2rem; color: #eab308; font-weight: 600; }
        audio { width: 100%; margin-top: 0.5rem; }
        .reading-text { background: #1a253f; padding: 1rem; border-radius: 1rem; margin-bottom: 1rem; }
        .option { background: #0f172a; border: 1px solid #3b82f6; border-radius: 2rem; padding: 0.3rem 1rem; display: inline-block; margin-right: 0.8rem; margin-bottom: 0.5rem; cursor: pointer; }
        .option.selected { background: #3b82f6; }
        .match-pairs { display: flex; flex-wrap: wrap; gap: 1rem; margin: 1rem 0; }
        .match-col { flex: 1; background: #1a253f; border-radius: 1rem; padding: 1rem; }
        .match-item { background: #0f172a; padding: 0.5rem; margin: 0.5rem; border-radius: 0.5rem; cursor: pointer; }
        .match-item.selected { background: #3b82f6; }
        .info-card { background: rgba(15,23,42,0.5); backdrop-filter: blur(16px); border-radius: 2rem; padding: 1.2rem; margin-bottom: 1.5rem; border: 1px solid rgba(59,130,246,0.4); }
        .info-card h3 { color: #eab308; margin-bottom: 0.8rem; font-size: 1.3rem; display: flex; align-items: center; gap: 0.5rem; }
        .leaderboard-table { width: 100%; border-collapse: collapse; }
        .leaderboard-table th, .leaderboard-table td { padding: 0.4rem; text-align: left; border-bottom: 1px solid #334155; }
        .badge-list { display: flex; flex-wrap: wrap; gap: 0.5rem; }
        .badge-item { background: #2d3748; border-radius: 2rem; padding: 0.2rem 0.8rem; font-size: 0.8rem; color: #eab308; }
        @media (max-width: 700px) { body { padding: 1rem; } .segment-card { width: 100px; } .logo-text { font-size: 2rem; } .dashboard { flex-direction: column; } }
    </style>
</head>
<body>
<div class="container">
    <div class="logo-area">
        <div class="logo-text">engnest</div>
        <div class="logo-sub">homework for English learners</div>
    </div>
    <div class="name-card">
        <i class="fas fa-user-astronaut"></i>
        <input type="text" id="studentName" placeholder="Your full name">
        <div class="points-display" id="pointsDisplay">Points: 0</div>
    </div>
    <div class="dashboard">
        <div class="main-content">
            <div class="segments" id="segmentsContainer"></div>
            <div id="dynamicPanels"></div>
        </div>
        <div class="sidebar">
            <div id="leaderboardContainer" class="info-card"><h3><i class="fas fa-trophy"></i> Top 5</h3><div id="leaderboardContent">Loading...</div></div>
            <div id="badgesContainer" class="info-card"><h3><i class="fas fa-medal"></i> Your Badges</h3><div id="badgesContent">Loading...</div></div>
        </div>
    </div>
</div>

<script>
    let periods = {};
    let vocab = null, grammar = null, reading = null, listening = null, speaking = null, pronunciation = null, writing = null;
    let allFeedback = [], points = 0, badges = [], leaderboard = [];
    let audioBlob = null, speakingAudioBlob = null, pronunciationAudioBlob = null;
    let currentSpeakingObject = "", currentPronunciationWord = "";

    function escapeHtml(str) { if (!str) return ''; return str.replace(/[&<>]/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[m])); }

    function getStatus(seg) {
        if (!periods[seg]) return "active";
        const p = periods[seg];
        const now = new Date();
        if (p.start && new Date(p.start) > now) return "not_started";
        if (p.end && new Date(p.end) < now) return "expired";
        return "active";
    }

    async function fetchData() {
        const name = document.getElementById("studentName").value.trim();
        const res = await fetch(`/api/student-data?name=${encodeURIComponent(name)}`);
        const data = await res.json();
        periods = data.periods;
        vocab = data.vocab; grammar = data.grammar; reading = data.reading; listening = data.listening;
        speaking = data.speaking; pronunciation = data.pronunciation; writing = data.writing;
        allFeedback = data.feedback; points = data.points; badges = data.badges; leaderboard = data.leaderboard;
        renderSegments();
        renderPanels();
        renderLeaderboard();
        renderBadges();
        document.getElementById("pointsDisplay").innerText = `Points: ${points}`;
    }

    function renderLeaderboard() {
        let html = '<table class="leaderboard-table"><tr><th>Rank</th><th>Student</th><th>Points</th></tr>';
        leaderboard.forEach((item, idx) => { html += `<tr><td>${idx+1}</td><td>${escapeHtml(item.name)}</td><td>${item.points}</td></tr>`; });
        html += '</table>';
        document.getElementById("leaderboardContent").innerHTML = leaderboard.length ? html : "No data yet";
    }
    function renderBadges() {
        if (!badges.length) { document.getElementById("badgesContent").innerHTML = "No badges yet. Keep learning!"; return; }
        let html = '<div class="badge-list">';
        badges.forEach(b => html += `<span class="badge-item">🏅 ${escapeHtml(b)}</span>`);
        html += '</div>';
        document.getElementById("badgesContent").innerHTML = html;
    }

    function renderSegments() {
        const list = ["Vocabulary","Grammar","Speaking","Reading","Listening","Pronunciation","Writing","Feedback"];
        const container = document.getElementById("segmentsContainer");
        container.innerHTML = "";
        list.forEach(seg => {
            const key = seg.toLowerCase();
            const status = getStatus(key);
            const card = document.createElement("div");
            card.className = "segment-card";
            if (status !== "active") card.classList.add("disabled");
            card.setAttribute("data-panel", key);
            let icon = "fa-book-open";
            if (seg === "Grammar") icon = "fa-code";
            else if (seg === "Speaking") icon = "fa-microphone-alt";
            else if (seg === "Reading") icon = "fa-headphones";
            else if (seg === "Listening") icon = "fa-headphones";
            else if (seg === "Pronunciation") icon = "fa-microphone";
            else if (seg === "Writing") icon = "fa-pen-fancy";
            else if (seg === "Feedback") icon = "fa-comment-dots";
            card.innerHTML = `<i class="fas ${icon}"></i><h2>${seg}</h2>`;
            let color = status === "active" ? "green" : (status === "expired" ? "red" : (status === "not_started" ? "gray" : ""));
            if (color) {
                const ind = document.createElement("div");
                ind.className = `deadline-indicator status-${color}`;
                card.appendChild(ind);
            }
            container.appendChild(card);
        });
        attachClick();
        const first = document.querySelector(".segment-card:not(.disabled)");
        if (first) first.click();
    }

    function attachClick() {
        document.querySelectorAll(".segment-card").forEach(card => {
            card.onclick = () => {
                if (card.classList.contains("disabled")) { alert("This section is not available."); return; }
                const panelId = card.dataset.panel;
                document.querySelectorAll(".content-panel").forEach(p => p.classList.remove("active-panel"));
                const panel = document.getElementById(`panel-${panelId}`);
                if (panel) panel.classList.add("active-panel");
                document.querySelectorAll(".segment-card").forEach(c => c.classList.remove("active"));
                card.classList.add("active");
                if (panelId === "vocabulary") renderVocabulary();
                if (panelId === "grammar") renderGrammar();
                if (panelId === "speaking") renderSpeaking();
                if (panelId === "reading") renderReading();
                if (panelId === "listening") renderListening();
                if (panelId === "pronunciation") renderPronunciation();
                if (panelId === "writing") renderWriting();
                if (panelId === "feedback") renderFeedback();
            };
        });
    }

    // ---- Vocabulary ----
    function renderVocabulary() {
        const container = document.getElementById("vocabContainer");
        if (!vocab || !vocab.data) { container.innerHTML = "<div>No task</div>"; return; }
        const type = vocab.type;
        const data = vocab.data;
        let html = "";
        if (type === "write_word") {
            data.forEach((item, i) => html += `<div class="task-card"><div>${escapeHtml(item.definition)}</div><input type="text" class="vocab-ans" data-idx="${i}" placeholder="Your answer..."></div>`);
        } else if (type === "match") {
            const words = data.map(w => w.word);
            const definitions = data.map(w => w.definition);
            html = `<div class="match-pairs"><div class="match-col"><h4>Words</h4>${words.map((w, i) => `<div class="match-item" data-type="word" data-idx="${i}">${escapeHtml(w)}</div>`).join('')}</div><div class="match-col"><h4>Definitions</h4>${definitions.map((d, i) => `<div class="match-item" data-type="def" data-idx="${i}">${escapeHtml(d)}</div>`).join('')}</div></div><div id="matchResult"></div>`;
        } else if (type === "multiple_choice") {
            data.forEach((item, i) => html += `<div class="task-card"><div>${escapeHtml(item.question)}</div><select class="vocab-ans" data-idx="${i}"><option value="">-- Choose --${item.options.map(opt => `<option value="${escapeHtml(opt)}">${escapeHtml(opt)}</option>`).join('')}</select></div>`);
        } else if (type === "fill_blank") {
            data.forEach((item, i) => html += `<div class="task-card"><div>${escapeHtml(item.sentence)}</div><input type="text" class="vocab-ans" data-idx="${i}" placeholder="Your answer..."></div>`);
        }
        container.innerHTML = html;
        if (type === "match") setupMatchGame();
    }
    function setupMatchGame() {
        let selected = null;
        const matches = [];
        document.querySelectorAll(".match-item").forEach(el => {
            el.onclick = () => {
                if (selected === null) {
                    selected = el;
                    selected.classList.add("selected");
                } else {
                    const type1 = selected.dataset.type, idx1 = selected.dataset.idx;
                    const type2 = el.dataset.type, idx2 = el.dataset.idx;
                    if (type1 !== type2) {
                        matches.push({ wordIdx: type1==='word'?idx1:idx2, defIdx: type1==='def'?idx1:idx2 });
                        selected.remove();
                        el.remove();
                        document.getElementById("matchResult").innerHTML = `<p>Matched! Keep going.</p>`;
                    } else {
                        selected.classList.remove("selected");
                    }
                    selected = null;
                }
            };
        });
    }

    // ---- Grammar ----
    function renderGrammar() {
        const container = document.getElementById("grammarContainer");
        if (!grammar || !grammar.data) { container.innerHTML = "<div>No task</div>"; return; }
        const type = grammar.type;
        const items = grammar.data;
        let html = "";
        items.forEach((item, i) => {
            if (type === "transform") html += `<div class="task-card"><div>${escapeHtml(item.prompt)}</div><textarea class="grammar-ans" data-idx="${i}" rows="2"></textarea></div>`;
            else if (type === "multiple_choice") html += `<div class="task-card"><div>${escapeHtml(item.prompt)}</div><select class="grammar-ans" data-idx="${i}"><option value="">-- Choose --${item.options.split('|').map(opt => `<option value="${escapeHtml(opt)}">${escapeHtml(opt)}</option>`).join('')}</select></div>`;
            else if (type === "fill_blank") html += `<div class="task-card"><div>${escapeHtml(item.prompt)}</div><input type="text" class="grammar-ans" data-idx="${i}" placeholder="Your answer..."></div>`;
            else if (type === "error_correction") html += `<div class="task-card"><div>${escapeHtml(item.prompt)}</div><textarea class="grammar-ans" data-idx="${i}" rows="2" placeholder="Correct the error..."></textarea></div>`;
        });
        container.innerHTML = html;
    }

    // ---- Speaking ----
    function renderSpeaking() {
        const container = document.getElementById("speakingContainer");
        if (!speaking || !speaking.data) { container.innerHTML = "<div>No task</div>"; return; }
        const type = speaking.type;
        const data = speaking.data;
        if (type === "describe_object") {
            const objects = data.objects || ["book"];
            currentSpeakingObject = objects[Math.floor(Math.random() * objects.length)];
            container.innerHTML = `<div class="task-card"><p><strong>Your random object:</strong> ${escapeHtml(currentSpeakingObject)}</p><p>${escapeHtml(data.prompt)}</p><div class="record-controls"><button id="speakStart">Start</button><button id="speakStop" disabled>Stop</button><button id="speakPlay" disabled>Play</button></div><audio id="speakAudio" controls style="display:none;"></audio><div id="speakFeedback"></div></div>`;
            setupSpeakingRecord();
        } else if (type === "answer_questions") {
            let qHtml = "";
            data.questions.forEach((q, i) => qHtml += `<div class="task-card"><p>${escapeHtml(q)}</p><textarea class="speaking-ans" data-idx="${i}" rows="3" placeholder="Your answer..."></textarea></div>`);
            container.innerHTML = qHtml;
        }
    }
    function setupSpeakingRecord() {
        let mediaRecorder, chunks;
        const start = document.getElementById("speakStart"), stop = document.getElementById("speakStop"), play = document.getElementById("speakPlay"), audio = document.getElementById("speakAudio"), feed = document.getElementById("speakFeedback");
        if (!start) return;
        start.onclick = async () => {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaRecorder = new MediaRecorder(stream);
            chunks = [];
            mediaRecorder.ondataavailable = e => chunks.push(e.data);
            mediaRecorder.onstop = () => {
                speakingAudioBlob = new Blob(chunks, { type: "audio/webm" });
                const url = URL.createObjectURL(speakingAudioBlob);
                audio.src = url; audio.style.display = "block"; play.disabled = false; feed.innerHTML = "Ready.";
                stream.getTracks().forEach(t=>t.stop());
            };
            mediaRecorder.start(); start.disabled = true; stop.disabled = false; play.disabled = true; feed.innerHTML = "Recording...";
        };
        stop.onclick = () => { if(mediaRecorder && mediaRecorder.state !== "inactive") { mediaRecorder.stop(); start.disabled = false; stop.disabled = true; } };
        play.onclick = () => { if(audio.src) audio.play(); };
    }

    // ---- Reading (4 типа) ----
    function renderReading() {
        const container = document.getElementById("readingContainer");
        if (!reading || !reading.data) { container.innerHTML = "<div>No task</div>"; return; }
        const type = reading.type;
        const data = reading.data;
        let html = "";
        if (type === "comprehension_questions") {
            html = `<div class="reading-text">${escapeHtml(data.text)}</div>`;
            data.questions.forEach((q, i) => {
                html += `<div class="task-card"><div>${escapeHtml(q.text)}</div>`;
                if (q.options && q.options.length) html += `<select class="reading-ans" data-qidx="${i}"><option value="">-- Choose --${q.options.map(opt => `<option value="${escapeHtml(opt)}">${escapeHtml(opt)}</option>`).join('')}</select>`;
                else html += `<input type="text" class="reading-ans" data-qidx="${i}" placeholder="Your answer...">`;
                html += `</div>`;
            });
        } else if (type === "true_false_not_given") {
            html = `<div class="reading-text">${escapeHtml(data.text)}</div>`;
            data.statements.forEach((s, i) => html += `<div class="task-card"><div>${escapeHtml(s.statement)}</div><select class="reading-ans" data-qidx="${i}"><option value="">-- Choose --<option value="true">True</option><option value="false">False</option><option value="not_given">Not Given</option></select></div>`);
        } else if (type === "matching_headings") {
            data.items.forEach((item, i) => html += `<div class="task-card"><div>Paragraph ${i+1}: ${escapeHtml(item.paragraph)}</div><input type="text" class="reading-ans" data-qidx="${i}" placeholder="Enter heading..."></div>`);
        } else if (type === "gap_fill") {
            html = `<div class="reading-text">${escapeHtml(data.text)}</div>`;
            data.gaps.forEach((gap, i) => html += `<div class="task-card"><div>${escapeHtml(gap.sentence)}</div><input type="text" class="reading-ans" data-qidx="${i}" placeholder="Your answer..."></div>`);
        }
        container.innerHTML = html;
    }

    // ---- Listening ----
    function renderListening() {
        const container = document.getElementById("listeningContainer");
        if (!listening || !listening.data) { container.innerHTML = "<div>No task</div>"; return; }
        const type = listening.type;
        const data = listening.data;
        let html = "";
        if (data.youtube_url) {
            const vid = data.youtube_url.match(/(?:youtube\\.com\\/watch\\?v=|youtu\\.be\\/)([^&]+)/);
            if (vid) html += `<iframe src="https://www.youtube.com/embed/${vid[1]}" frameborder="0" allowfullscreen></iframe>`;
        } else if (data.audio_file) {
            html += `<audio controls src="/uploads/listening/${data.audio_file}" style="width:100%; margin-bottom:1rem;"></audio>`;
        }
        if (type === "listen_and_choose") {
            data.questions.forEach((q, i) => html += `<div class="task-card"><div>${escapeHtml(q.question)}</div><select class="listening-ans" data-idx="${i}"><option value="">-- Choose --${q.options.map(opt => `<option value="${escapeHtml(opt)}">${escapeHtml(opt)}</option>`).join('')}</select></div>`);
        } else if (type === "listen_and_fill") {
            html += `<textarea class="listening-ans" rows="5" placeholder="Fill in the blanks..."></textarea>`;
        }
        container.innerHTML = html;
    }

    // ---- Pronunciation ----
    function renderPronunciation() {
        const container = document.getElementById("pronunciationContainer");
        if (!pronunciation || !pronunciation.data) { container.innerHTML = "<div>No task</div>"; return; }
        const type = pronunciation.type;
        const data = pronunciation.data;
        if (type === "repeat_word") {
            const words = data.items || ["example"];
            currentPronunciationWord = words[Math.floor(Math.random() * words.length)];
            container.innerHTML = `<div class="task-card"><p><strong>Say the word:</strong> ${escapeHtml(currentPronunciationWord)}</p><div class="record-controls"><button id="pronStart">Record</button><button id="pronStop" disabled>Stop</button><button id="pronPlay" disabled>Play</button></div><audio id="pronAudio" controls style="display:none;"></audio><div id="pronFeedback"></div></div>`;
            setupPronunciationRecord();
        } else if (type === "read_sentence") {
            container.innerHTML = `<div class="task-card"><p><strong>Read the sentence:</strong> ${escapeHtml(data.sentence)}</p><div class="record-controls"><button id="pronStart">Record</button><button id="pronStop" disabled>Stop</button><button id="pronPlay" disabled>Play</button></div><audio id="pronAudio" controls style="display:none;"></audio><div id="pronFeedback"></div></div>`;
            setupPronunciationRecord();
        } else if (type === "minimal_pairs") {
            const pair = data.items[Math.floor(Math.random() * data.items.length)];
            container.innerHTML = `<div class="task-card"><p><strong>Pronounce both words:</strong> ${escapeHtml(pair)}</p><div class="record-controls"><button id="pronStart">Record</button><button id="pronStop" disabled>Stop</button><button id="pronPlay" disabled>Play</button></div><audio id="pronAudio" controls style="display:none;"></audio><div id="pronFeedback"></div></div>`;
            setupPronunciationRecord();
        }
    }
    function setupPronunciationRecord() {
        let mediaRecorder, chunks;
        const start = document.getElementById("pronStart"), stop = document.getElementById("pronStop"), play = document.getElementById("pronPlay"), audio = document.getElementById("pronAudio"), feed = document.getElementById("pronFeedback");
        if (!start) return;
        start.onclick = async () => {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaRecorder = new MediaRecorder(stream);
            chunks = [];
            mediaRecorder.ondataavailable = e => chunks.push(e.data);
            mediaRecorder.onstop = () => {
                pronunciationAudioBlob = new Blob(chunks, { type: "audio/webm" });
                const url = URL.createObjectURL(pronunciationAudioBlob);
                audio.src = url; audio.style.display = "block"; play.disabled = false; feed.innerHTML = "Ready.";
                stream.getTracks().forEach(t=>t.stop());
            };
            mediaRecorder.start(); start.disabled = true; stop.disabled = false; play.disabled = true; feed.innerHTML = "Recording...";
        };
        stop.onclick = () => { if(mediaRecorder && mediaRecorder.state !== "inactive") { mediaRecorder.stop(); start.disabled = false; stop.disabled = true; } };
        play.onclick = () => { if(audio.src) audio.play(); };
    }

    // ---- Writing ----
    function renderWriting() {
        const container = document.getElementById("writingContainer");
        if (!writing || !writing.data) { container.innerHTML = "<div>No task</div>"; return; }
        container.innerHTML = `<div class="task-card"><p><strong>Topic:</strong> ${escapeHtml(writing.data.topic)}</p><p>${escapeHtml(writing.data.instructions)}</p><textarea id="writingAnswer" rows="8"></textarea></div>`;
    }

    // ---- Feedback ----
    function renderFeedback() {
        const container = document.getElementById("feedbackContainer");
        if (!allFeedback.length) { container.innerHTML = "<div>No feedback</div>"; return; }
        let html = "";
        allFeedback.forEach(fb => html += `<div class="task-card"><div><strong>${escapeHtml(fb.segment)}</strong> · ${fb.timestamp.slice(0,16)}</div><div>${escapeHtml(fb.comment)}</div>${fb.score ? `<div>Score: ${fb.score}</div>` : ''}</div>`);
        container.innerHTML = html;
    }

    // ---- Submit functions ----
    function checkDeadline(seg) {
        if (periods[seg] && periods[seg].end && new Date(periods[seg].end) < new Date()) {
            alert(`Deadline for ${seg} has passed.`);
            return false;
        }
        return true;
    }

    async function submitVocab() {
        if (!checkDeadline("vocabulary")) return;
        const name = document.getElementById("studentName").value.trim();
        if (!name) { alert("Enter name"); return; }
        let answers = [];
        if (vocab.type === "match") {
            // Собрать совпадения из игры
            alert("Match answers are saved as pairs. Please implement in your code.");
            return;
        } else {
            answers = [...document.querySelectorAll(".vocab-ans")].map(el => el.value);
        }
        await sendData("vocabulary", { type: vocab.type, answers });
    }
    async function submitGrammar() {
        if (!checkDeadline("grammar")) return;
        let answers = [...document.querySelectorAll(".grammar-ans")].map(el => el.value);
        await sendData("grammar", { type: grammar.type, answers });
    }
    async function submitSpeaking() {
        if (!checkDeadline("speaking")) return;
        const name = document.getElementById("studentName").value.trim();
        if (speaking.type === "describe_object") {
            if (!speakingAudioBlob) { alert("Record first."); return; }
            const formData = new FormData();
            formData.append("segment", "speaking");
            formData.append("student_name", name);
            formData.append("speaking_app", currentSpeakingObject);
            formData.append("speaking_type", speaking.type);
            formData.append("audio", speakingAudioBlob, "speaking.webm");
            const res = await fetch("/api/submit-audio", { method: "POST", body: formData });
            if (res.ok) alert("Speaking submitted");
            else alert("Error");
        } else {
            let answers = [...document.querySelectorAll(".speaking-ans")].map(el => el.value);
            await sendData("speaking", { type: speaking.type, answers });
        }
        fetchData();
    }
    async function submitReading() {
        if (!checkDeadline("reading")) return;
        let answers = [...document.querySelectorAll(".reading-ans")].map(el => el.value);
        await sendData("reading", { type: reading.type, answers });
    }
    async function submitListening() {
        if (!checkDeadline("listening")) return;
        let answers = [...document.querySelectorAll(".listening-ans")].map(el => el.value);
        await sendData("listening", { type: listening.type, answers });
    }
    async function submitPronunciation() {
        if (!checkDeadline("pronunciation")) return;
        if (!pronunciationAudioBlob) { alert("Record first."); return; }
        const name = document.getElementById("studentName").value.trim();
        const formData = new FormData();
        formData.append("segment", "pronunciation");
        formData.append("student_name", name);
        formData.append("pronunciation_word", currentPronunciationWord);
        formData.append("pronunciation_type", pronunciation.type);
        formData.append("audio", pronunciationAudioBlob, "pronunciation.webm");
        const res = await fetch("/api/submit-audio", { method: "POST", body: formData });
        if (res.ok) alert("Pronunciation submitted");
        else alert("Error");
        fetchData();
    }
    async function submitWriting() {
        if (!checkDeadline("writing")) return;
        const text = document.getElementById("writingAnswer")?.value.trim() || "";
        await sendData("writing", { type: writing.type, text });
    }
    async function sendData(segment, payload) {
        const name = document.getElementById("studentName").value.trim();
        if (!name) return;
        const res = await fetch("/api/submit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ student_name: name, segment, payload }) });
        if (res.ok) { alert(`${segment} submitted`); fetchData(); }
        else alert("Error");
    }

    function renderPanels() {
        const container = document.getElementById("dynamicPanels");
        container.innerHTML = `
            <div id="panel-vocabulary" class="content-panel"><div class="section-title">Vocabulary</div><div id="vocabContainer"></div><button id="submitVocab" class="submit-btn">Submit Vocabulary</button></div>
            <div id="panel-grammar" class="content-panel"><div class="section-title">Grammar</div><div id="grammarContainer"></div><button id="submitGrammar" class="submit-btn">Submit Grammar</button></div>
            <div id="panel-speaking" class="content-panel"><div class="section-title">Speaking</div><div id="speakingContainer"></div><button id="submitSpeaking" class="submit-btn">Submit Speaking</button></div>
            <div id="panel-reading" class="content-panel"><div class="section-title">Reading</div><div id="readingContainer"></div><button id="submitReading" class="submit-btn">Submit Reading</button></div>
            <div id="panel-listening" class="content-panel"><div class="section-title">Listening</div><div id="listeningContainer"></div><button id="submitListening" class="submit-btn">Submit Listening</button></div>
            <div id="panel-pronunciation" class="content-panel"><div class="section-title">Pronunciation</div><div id="pronunciationContainer"></div><button id="submitPronunciation" class="submit-btn">Submit Pronunciation</button></div>
            <div id="panel-writing" class="content-panel"><div class="section-title">Writing</div><div id="writingContainer"></div><button id="submitWriting" class="submit-btn">Submit Writing</button></div>
            <div id="panel-feedback" class="content-panel"><div class="section-title">Feedback</div><div id="feedbackContainer"></div></div>
        `;
        document.getElementById("submitVocab").onclick = submitVocab;
        document.getElementById("submitGrammar").onclick = submitGrammar;
        document.getElementById("submitSpeaking").onclick = submitSpeaking;
        document.getElementById("submitReading").onclick = submitReading;
        document.getElementById("submitListening").onclick = submitListening;
        document.getElementById("submitPronunciation").onclick = submitPronunciation;
        document.getElementById("submitWriting").onclick = submitWriting;
    }

    document.getElementById("studentName").addEventListener("input", () => { fetchData(); });
    fetchData();
</script>
</body>
</html>
"""

# ------------------------------------------------------------
# АДМИН-ПАНЕЛЬ (поддержка всех типов)
# ------------------------------------------------------------
ADMIN_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>engnest admin</title>
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.min.css">
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { background: linear-gradient(145deg, #0f172a, #0b1120); font-family: 'Inter', system-ui; color: #e2e8f0; padding: 2rem; }
        h1, h2 { color: #eab308; margin-bottom: 1rem; }
        .card { background: rgba(15,23,42,0.6); backdrop-filter: blur(12px); border-radius: 1.8rem; padding: 1.5rem; margin-bottom: 2rem; border: 1px solid rgba(59,130,246,0.3); }
        input, textarea, select { background: #0f172a; border: 1px solid #3b82f6; border-radius: 1rem; padding: 0.5rem; color: white; width: 100%; margin-bottom: 0.8rem; }
        button { background: linear-gradient(95deg, #3b82f6, #6366f1); border: none; border-radius: 2rem; padding: 0.5rem 1.2rem; font-weight: 500; color: white; cursor: pointer; }
        button:hover { filter: brightness(1.05); }
        table { width: 100%; border-collapse: collapse; margin-top: 1rem; }
        th, td { border: 1px solid #334155; padding: 0.5rem; text-align: left; vertical-align: top; }
        .period-group { display: flex; gap: 1rem; align-items: center; flex-wrap: wrap; margin-bottom: 0.8rem; }
        .period-group label { width: 120px; font-weight: 500; }
        .export-btn { background: #10b981; margin-bottom: 1rem; }
        canvas { max-height: 280px; margin-top: 1rem; }
        .flex-row { display: flex; gap: 1rem; flex-wrap: wrap; margin-top: 0.5rem; }
        .remove-btn { background: #ef4444; margin-left: 0.5rem; }
    </style>
</head>
<body>
    <h1>engnest admin dashboard</h1>
    <p><a href="/admin/logout" style="color:#eab308;">Logout</a></p>

    <div class="card">
        <h2>📊 Activity Chart</h2>
        <canvas id="activityChart"></canvas>
    </div>

    <div class="card">
        <h2>Set Activity Periods</h2>
        <form method="post" action="/admin/set-periods">
            {% for seg in segments %}
            <div class="period-group">
                <label>{{ seg|capitalize }}:</label>
                <input type="datetime-local" name="start_{{ seg }}" value="{{ periods.get(seg, {}).get('start', '') }}">
                <input type="datetime-local" name="end_{{ seg }}" value="{{ periods.get(seg, {}).get('end', '') }}">
            </div>
            {% endfor %}
            <button type="submit">Save Periods</button>
        </form>
    </div>

    <!-- Vocabulary -->
    <div class="card">
        <h2>Vocabulary</h2>
        <form method="post" action="/admin/save-vocab">
            <select name="vocab_type">
                <option value="write_word" {% if vocab.type == 'write_word' %}selected{% endif %}>Write word</option>
                <option value="match" {% if vocab.type == 'match' %}selected{% endif %}>Match</option>
                <option value="multiple_choice" {% if vocab.type == 'multiple_choice' %}selected{% endif %}>Multiple choice</option>
                <option value="fill_blank" {% if vocab.type == 'fill_blank' %}selected{% endif %}>Fill blank</option>
            </select>
            <div id="vocabItems">
                {% if vocab.type == 'write_word' or vocab.type == 'match' %}
                    {% for item in vocab.data %}
                    <div><input type="text" name="vocab_word[]" value="{{ item.word }}" placeholder="Word"><input type="text" name="vocab_definition[]" value="{{ item.definition }}" placeholder="Definition"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif vocab.type == 'multiple_choice' %}
                    {% for item in vocab.data %}
                    <div><input type="text" name="mc_question[]" value="{{ item.question }}" placeholder="Question"><input type="text" name="mc_options[]" value="{{ item.options|join(',') }}" placeholder="Options (comma)"><input type="text" name="mc_correct[]" value="{{ item.correct }}" placeholder="Correct answer"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif vocab.type == 'fill_blank' %}
                    {% for item in vocab.data %}
                    <div><textarea name="fb_sentence[]" placeholder="Sentence with ___">{{ item.sentence }}</textarea><input type="text" name="fb_word[]" value="{{ item.word }}" placeholder="Correct word"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% endif %}
            </div>
            <button type="button" onclick="addVocabItem()">Add item</button>
            <button type="submit">Save Vocabulary</button>
        </form>
    </div>

    <!-- Grammar -->
    <div class="card">
        <h2>Grammar</h2>
        <form method="post" action="/admin/save-grammar">
            <select name="grammar_type">
                <option value="transform" {% if grammar.type == 'transform' %}selected{% endif %}>Transform</option>
                <option value="multiple_choice" {% if grammar.type == 'multiple_choice' %}selected{% endif %}>Multiple choice</option>
                <option value="fill_blank" {% if grammar.type == 'fill_blank' %}selected{% endif %}>Fill blank</option>
                <option value="error_correction" {% if grammar.type == 'error_correction' %}selected{% endif %}>Error correction</option>
            </select>
            <div id="grammarItems">
                {% for item in grammar.data %}
                <div><textarea name="grammar_prompt[]" placeholder="Prompt">{{ item.prompt }}</textarea><input type="text" name="grammar_expected[]" value="{{ item.expected }}" placeholder="Expected answer (optional)"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                {% endfor %}
            </div>
            <button type="button" onclick="addGrammarItem()">Add item</button>
            <button type="submit">Save Grammar</button>
        </form>
    </div>

    <!-- Reading -->
    <div class="card">
        <h2>Reading</h2>
        <form method="post" action="/admin/save-reading">
            <select name="reading_type">
                <option value="comprehension_questions" {% if reading.type == 'comprehension_questions' %}selected{% endif %}>Comprehension questions</option>
                <option value="true_false_not_given" {% if reading.type == 'true_false_not_given' %}selected{% endif %}>True/False/Not Given</option>
                <option value="matching_headings" {% if reading.type == 'matching_headings' %}selected{% endif %}>Matching headings</option>
                <option value="gap_fill" {% if reading.type == 'gap_fill' %}selected{% endif %}>Gap fill</option>
            </select>
            <textarea name="reading_text" rows="5" placeholder="Reading text">{{ reading.data.text }}</textarea>
            <div id="readingItems">
                {% if reading.type == 'comprehension_questions' %}
                    {% for q in reading.data.questions %}
                    <div><input type="text" name="q_text[]" value="{{ q.text }}" placeholder="Question"><input type="text" name="q_options[]" value="{{ q.options|join(',') }}" placeholder="Options (comma)"><input type="text" name="q_correct[]" value="{{ q.correct }}" placeholder="Correct answer"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif reading.type == 'true_false_not_given' %}
                    {% for s in reading.data.statements %}
                    <div><input type="text" name="tf_statement[]" value="{{ s.statement }}" placeholder="Statement"><select name="tf_answer[]"><option value="true" {% if s.answer == 'true' %}selected{% endif %}>True</option><option value="false" {% if s.answer == 'false' %}selected{% endif %}>False</option><option value="not_given" {% if s.answer == 'not_given' %}selected{% endif %}>Not Given</option></select><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif reading.type == 'matching_headings' %}
                    {% for item in reading.data.items %}
                    <div><input type="text" name="heading[]" value="{{ item.heading }}" placeholder="Heading"><textarea name="paragraph[]" placeholder="Paragraph">{{ item.paragraph }}</textarea><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif reading.type == 'gap_fill' %}
                    {% for gap in reading.data.gaps %}
                    <div><textarea name="gap_sentence[]" placeholder="Sentence with ___">{{ gap.sentence }}</textarea><input type="text" name="gap_answer[]" value="{{ gap.answer }}" placeholder="Correct word"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% endif %}
            </div>
            <button type="button" onclick="addReadingItem()">Add item</button>
            <button type="submit">Save Reading</button>
        </form>
    </div>

    <!-- Listening -->
    <div class="card">
        <h2>Listening</h2>
        <form method="post" action="/admin/save-listening" enctype="multipart/form-data">
            <select name="listening_type">
                <option value="listen_and_choose" {% if listening.type == 'listen_and_choose' %}selected{% endif %}>Listen and choose</option>
                <option value="listen_and_fill" {% if listening.type == 'listen_and_fill' %}selected{% endif %}>Listen and fill</option>
            </select>
            <input type="text" name="youtube_url" placeholder="YouTube URL" value="{{ listening.data.youtube_url }}">
            <p>Or upload audio:</p>
            <input type="file" name="audio_file" accept="audio/*">
            <div id="listeningItems">
                {% if listening.type == 'listen_and_choose' %}
                    {% for q in listening.data.questions %}
                    <div><input type="text" name="lq_text[]" value="{{ q.question }}" placeholder="Question"><input type="text" name="lq_options[]" value="{{ q.options|join(',') }}" placeholder="Options (comma)"><input type="text" name="lq_correct[]" value="{{ q.correct }}" placeholder="Correct answer"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif listening.type == 'listen_and_fill' %}
                    <textarea name="fill_text" rows="4" placeholder="Text with blanks (___ )">{{ listening.data.fill_text }}</textarea>
                {% endif %}
            </div>
            <button type="button" onclick="addListeningItem()">Add question</button>
            <button type="submit">Save Listening</button>
        </form>
    </div>

    <!-- Speaking -->
    <div class="card">
        <h2>Speaking</h2>
        <form method="post" action="/admin/save-speaking">
            <select name="speaking_type">
                <option value="describe_object" {% if speaking.type == 'describe_object' %}selected{% endif %}>Describe random object</option>
                <option value="answer_questions" {% if speaking.type == 'answer_questions' %}selected{% endif %}>Answer questions</option>
            </select>
            <div id="speakingItems">
                {% if speaking.type == 'describe_object' %}
                    <input type="text" name="speaking_prompt" value="{{ speaking.data.prompt }}" placeholder="Prompt">
                    {% for obj in speaking.data.objects %}
                    <div><input type="text" name="speaking_object[]" value="{{ obj }}" placeholder="Object"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% else %}
                    {% for q in speaking.data.questions %}
                    <div><textarea name="speaking_question[]" placeholder="Question">{{ q }}</textarea><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% endif %}
            </div>
            <button type="button" onclick="addSpeakingItem()">Add item</button>
            <button type="submit">Save Speaking</button>
        </form>
    </div>

    <!-- Pronunciation -->
    <div class="card">
        <h2>Pronunciation</h2>
        <form method="post" action="/admin/save-pronunciation">
            <select name="pronunciation_type">
                <option value="repeat_word" {% if pronunciation.type == 'repeat_word' %}selected{% endif %}>Repeat word</option>
                <option value="read_sentence" {% if pronunciation.type == 'read_sentence' %}selected{% endif %}>Read sentence</option>
                <option value="minimal_pairs" {% if pronunciation.type == 'minimal_pairs' %}selected{% endif %}>Minimal pairs</option>
            </select>
            <div id="pronunciationItems">
                {% if pronunciation.type == 'repeat_word' %}
                    {% for w in pronunciation.data.items %}
                    <div><input type="text" name="pron_word[]" value="{{ w }}" placeholder="Word"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% elif pronunciation.type == 'read_sentence' %}
                    <textarea name="pron_sentence">{{ pronunciation.data.sentence }}</textarea>
                {% elif pronunciation.type == 'minimal_pairs' %}
                    {% for pair in pronunciation.data.items %}
                    <div><input type="text" name="pron_pair[]" value="{{ pair }}" placeholder="Pair e.g. ship/sheep"><button type="button" onclick="this.parentElement.remove()">Remove</button></div>
                    {% endfor %}
                {% endif %}
            </div>
            <button type="button" onclick="addPronunciationItem()">Add item</button>
            <button type="submit">Save Pronunciation</button>
        </form>
    </div>

    <!-- Writing -->
    <div class="card">
        <h2>Writing</h2>
        <form method="post" action="/admin/save-writing">
            <input type="text" name="writing_topic" value="{{ writing.data.topic }}" placeholder="Topic">
            <textarea name="writing_instructions" rows="3" placeholder="Instructions">{{ writing.data.instructions }}</textarea>
            <button type="submit">Save Writing</button>
        </form>
    </div>

    <div class="card">
        <h2>Student Answers & Feedback</h2>
        <button id="exportCsvBtn" class="export-btn">📎 Export CSV</button>
        <div style="overflow-x:auto;">
            <table id="answersTable">
                <thead><tr><th>Time</th><th>Student</th><th>Segment</th><th>Details</th><th>Audio</th><th>Score</th><th>Comment</th></tr></thead>
                <tbody>
                {% for a in answers %}
                <tr>
                    <td>{{ a.timestamp[:16] }}</td>
                    <td>{{ a.student_name }}</td>
                    <td>{{ a.segment }}</td>
                    <td>{% if a.segment == 'vocabulary' %}{{ a.answers }}{% elif a.segment == 'grammar' %}{{ a.answers }}{% elif a.segment == 'speaking' %}{{ a.speaking_app }}{% elif a.segment == 'reading' %}{{ a.answers }}{% elif a.segment == 'listening' %}{{ a.answers }}{% elif a.segment == 'pronunciation' %}{{ a.word }}{% elif a.segment == 'writing' %}{{ a.text }}{% endif %}</td>
                    <td>{% if a.audio_file %}<a href="/uploads/{{ a.audio_file }}">Play</a>{% endif %}</td>
                    <td>
                        <form method="post" action="/admin/add-feedback" style="display:flex; gap:0.5rem;">
                            <input type="hidden" name="answer_id" value="{{ loop.index0 }}">
                            <input type="number" name="score" min="0" max="100" value="{{ a.teacher_score|default('') }}" style="width:70px;">
                            <input type="text" name="comment" value="{{ a.teacher_comment|default('') }}" style="flex:1;">
                            <button type="submit">Save</button>
                        </form>
                    </td>
                </tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
    </div>

    <script>
        const chartData = {{ chart_data | tojson }};
        new Chart(document.getElementById('activityChart').getContext('2d'), { type: 'line', data: { labels: chartData.dates, datasets: [{ label: 'Submissions', data: chartData.counts, borderColor: '#eab308', fill: true }] } });
        function addVocabItem() { /* ... */ }
        function addGrammarItem() { /* ... */ }
        function addReadingItem() { /* ... */ }
        function addListeningItem() { /* ... */ }
        function addSpeakingItem() { /* ... */ }
        function addPronunciationItem() { /* ... */ }
    </script>
</body>
</html>
"""

# ------------------------------------------------------------
# FLASK ROUTES
# ------------------------------------------------------------
@app.route("/")
def student():
    return render_template_string(STUDENT_PAGE)

@app.route("/api/student-data")
def student_data():
    name = request.args.get('name', '')
    feedback = load_json(FEEDBACK_FILE)
    user_feedback = [fb for fb in feedback if fb.get('student') == name]
    points = load_json(POINTS_FILE).get(name, 0)
    badges = load_json(BADGES_FILE).get(name, [])
    leaderboard = get_leaderboard()
    return jsonify({
        "periods": load_json(DEADLINES_FILE),
        "vocab": load_json(VOCAB_FILE),
        "grammar": load_json(GRAMMAR_FILE),
        "reading": load_json(READING_FILE),
        "listening": load_json(LISTENING_FILE),
        "speaking": load_json(SPEAKING_FILE),
        "pronunciation": load_json(PRONUNCIATION_FILE),
        "writing": load_json(WRITING_FILE),
        "feedback": user_feedback,
        "points": points,
        "badges": badges,
        "leaderboard": leaderboard
    })

@app.route("/api/submit", methods=["POST"])
def api_submit():
    data = request.json
    student = data['student_name']
    segment = data['segment']
    payload = data['payload']
    answers = load_json(ANSWERS_FILE)
    new_entry = {"timestamp": datetime.now().isoformat(), "student_name": student, "segment": segment, "teacher_score": None, "teacher_comment": ""}
    if segment == "vocabulary":
        new_entry["answers"] = json.dumps(payload.get("answers"))
    elif segment == "grammar":
        new_entry["answers"] = json.dumps(payload.get("answers"))
    elif segment == "speaking":
        if payload.get("type") == "describe_object":
            new_entry["speaking_app"] = payload.get("app")
        else:
            new_entry["answers"] = json.dumps(payload.get("answers"))
    elif segment == "reading":
        new_entry["answers"] = json.dumps(payload.get("answers"))
    elif segment == "listening":
        new_entry["answers"] = json.dumps(payload.get("answers"))
    elif segment == "writing":
        new_entry["text"] = payload.get("text")
    answers.append(new_entry)
    save_json(ANSWERS_FILE, answers)
    return jsonify({"status": "ok"})

@app.route("/api/submit-audio", methods=["POST"])
def submit_audio():
    if "audio" not in request.files:
        return "No audio", 400
    file = request.files["audio"]
    student = request.form.get("student_name")
    segment = request.form.get("segment")
    filename = secure_filename(f"{student}_{segment}_{datetime.now().timestamp()}.webm")
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
    answers = load_json(ANSWERS_FILE)
    new_entry = {"timestamp": datetime.now().isoformat(), "student_name": student, "segment": segment, "audio_file": filename, "teacher_score": None, "teacher_comment": ""}
    if segment == "speaking":
        new_entry["speaking_app"] = request.form.get("speaking_app")
    elif segment == "pronunciation":
        new_entry["word"] = request.form.get("pronunciation_word")
    answers.append(new_entry)
    save_json(ANSWERS_FILE, answers)
    return jsonify({"status": "ok"})

# ----- Админские маршруты (полная реализация, сокращённо для длины) -----
@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin_dashboard"))
        else:
            return "Wrong password", 403
    if session.get("admin"):
        return redirect(url_for("admin_dashboard"))
    return '<form method="post"><input type="password" name="password"><button type="submit">Login</button></form>'

@app.route("/admin/dashboard")
def admin_dashboard():
    if not session.get("admin"): return redirect(url_for("admin"))
    periods = load_json(DEADLINES_FILE)
    dates, counts = get_activity_chart_data()
    return render_template_string(ADMIN_TEMPLATE,
        periods=periods,
        segments=["vocabulary","grammar","speaking","reading","listening","pronunciation","writing"],
        chart_data={"dates": dates, "counts": counts},
        answers=load_json(ANSWERS_FILE),
        vocab=load_json(VOCAB_FILE),
        grammar=load_json(GRAMMAR_FILE),
        reading=load_json(READING_FILE),
        listening=load_json(LISTENING_FILE),
        speaking=load_json(SPEAKING_FILE),
        pronunciation=load_json(PRONUNCIATION_FILE),
        writing=load_json(WRITING_FILE)
    )

# ----- Сохранение каждого раздела (реализация подробная, в сокращении) -----
@app.route("/admin/save-vocab", methods=["POST"])
def save_vocab():
    if not session.get("admin"): return redirect(url_for("admin"))
    vtype = request.form.get("vocab_type")
    if vtype in ('write_word', 'match'):
        words = request.form.getlist("vocab_word[]")
        defs = request.form.getlist("vocab_definition[]")
        data = [{"word": w, "definition": d} for w, d in zip(words, defs) if w and d]
    elif vtype == 'multiple_choice':
        questions = request.form.getlist("mc_question[]")
        options = request.form.getlist("mc_options[]")
        corrects = request.form.getlist("mc_correct[]")
        data = [{"question": q, "options": [o.strip() for o in opt.split(",")], "correct": c} for q, opt, c in zip(questions, options, corrects) if q]
    elif vtype == 'fill_blank':
        sentences = request.form.getlist("fb_sentence[]")
        words = request.form.getlist("fb_word[]")
        data = [{"sentence": s, "word": w} for s, w in zip(sentences, words) if s]
    else:
        data = []
    save_json(VOCAB_FILE, {"type": vtype, "data": data})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/save-grammar", methods=["POST"])
def save_grammar():
    if not session.get("admin"): return redirect(url_for("admin"))
    gtype = request.form.get("grammar_type")
    prompts = request.form.getlist("grammar_prompt[]")
    expected = request.form.getlist("grammar_expected[]")
    data = [{"prompt": p, "expected": e} for p, e in zip(prompts, expected) if p]
    save_json(GRAMMAR_FILE, {"type": gtype, "data": data})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/save-reading", methods=["POST"])
def save_reading():
    if not session.get("admin"): return redirect(url_for("admin"))
    rtype = request.form.get("reading_type")
    text = request.form.get("reading_text", "")
    if rtype == 'comprehension_questions':
        q_texts = request.form.getlist("q_text[]")
        q_opts = request.form.getlist("q_options[]")
        q_correct = request.form.getlist("q_correct[]")
        questions = [{"text": qt, "options": [o.strip() for o in opts.split(",")], "correct": cor} for qt, opts, cor in zip(q_texts, q_opts, q_correct) if qt]
        data = {"text": text, "questions": questions}
    elif rtype == 'true_false_not_given':
        statements = request.form.getlist("tf_statement[]")
        answers = request.form.getlist("tf_answer[]")
        data = {"text": text, "statements": [{"statement": s, "answer": a} for s, a in zip(statements, answers) if s]}
    elif rtype == 'matching_headings':
        headings = request.form.getlist("heading[]")
        paragraphs = request.form.getlist("paragraph[]")
        data = {"items": [{"heading": h, "paragraph": p} for h, p in zip(headings, paragraphs) if h]}
    elif rtype == 'gap_fill':
        sentences = request.form.getlist("gap_sentence[]")
        answers = request.form.getlist("gap_answer[]")
        data = {"text": text, "gaps": [{"sentence": s, "answer": a} for s, a in zip(sentences, answers) if s]}
    else:
        data = {}
    save_json(READING_FILE, {"type": rtype, "data": data})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/save-listening", methods=["POST"])
def save_listening():
    if not session.get("admin"): return redirect(url_for("admin"))
    ltype = request.form.get("listening_type")
    youtube_url = request.form.get("youtube_url", "")
    audio_file = request.files.get("audio_file")
    if audio_file and audio_file.filename:
        filename = secure_filename(audio_file.filename)
        audio_file.save(os.path.join("data/listening", filename))
    else:
        filename = load_json(LISTENING_FILE).get("data", {}).get("audio_file", "")
    if ltype == 'listen_and_choose':
        q_texts = request.form.getlist("lq_text[]")
        q_opts = request.form.getlist("lq_options[]")
        q_correct = request.form.getlist("lq_correct[]")
        questions = [{"question": qt, "options": [o.strip() for o in opts.split(",")], "correct": cor} for qt, opts, cor in zip(q_texts, q_opts, q_correct) if qt]
        data = {"youtube_url": youtube_url, "audio_file": filename, "questions": questions}
    else:
        fill_text = request.form.get("fill_text", "")
        data = {"youtube_url": youtube_url, "audio_file": filename, "fill_text": fill_text}
    save_json(LISTENING_FILE, {"type": ltype, "data": data})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/save-speaking", methods=["POST"])
def save_speaking():
    if not session.get("admin"): return redirect(url_for("admin"))
    stype = request.form.get("speaking_type")
    if stype == 'describe_object':
        prompt = request.form.get("speaking_prompt", "")
        objects = request.form.getlist("speaking_object[]")
        data = {"prompt": prompt, "objects": [o for o in objects if o]}
    else:
        questions = request.form.getlist("speaking_question[]")
        data = {"questions": [q for q in questions if q]}
    save_json(SPEAKING_FILE, {"type": stype, "data": data})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/save-pronunciation", methods=["POST"])
def save_pronunciation():
    if not session.get("admin"): return redirect(url_for("admin"))
    ptype = request.form.get("pronunciation_type")
    if ptype == 'repeat_word':
        words = request.form.getlist("pron_word[]")
        data = {"items": [w for w in words if w]}
    elif ptype == 'read_sentence':
        sentence = request.form.get("pron_sentence", "")
        data = {"sentence": sentence}
    elif ptype == 'minimal_pairs':
        pairs = request.form.getlist("pron_pair[]")
        data = {"items": [p for p in pairs if p]}
    else:
        data = {}
    save_json(PRONUNCIATION_FILE, {"type": ptype, "data": data})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/save-writing", methods=["POST"])
def save_writing():
    if not session.get("admin"): return redirect(url_for("admin"))
    topic = request.form.get("writing_topic", "")
    instructions = request.form.get("writing_instructions", "")
    save_json(WRITING_FILE, {"type": "essay", "data": {"topic": topic, "instructions": instructions}})
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/set-periods", methods=["POST"])
def set_periods():
    if not session.get("admin"): return redirect(url_for("admin"))
    periods = {}
    for seg in ["vocabulary","grammar","speaking","reading","listening","pronunciation","writing"]:
        start = request.form.get(f"start_{seg}", "")
        end = request.form.get(f"end_{seg}", "")
        if start or end:
            periods[seg] = {"start": start, "end": end}
    save_json(DEADLINES_FILE, periods)
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/add-feedback", methods=["POST"])
def add_feedback():
    if not session.get("admin"): return redirect(url_for("admin"))
    answer_id = int(request.form.get("answer_id"))
    score = request.form.get("score")
    comment = request.form.get("comment", "")
    answers = load_json(ANSWERS_FILE)
    if 0 <= answer_id < len(answers):
        answers[answer_id]["teacher_score"] = int(score) if score else None
        answers[answer_id]["teacher_comment"] = comment
        save_json(ANSWERS_FILE, answers)
        feedback = load_json(FEEDBACK_FILE)
        feedback.append({
            "timestamp": datetime.now().isoformat(),
            "student": answers[answer_id]["student_name"],
            "segment": answers[answer_id]["segment"],
            "comment": comment,
            "score": int(score) if score else None
        })
        save_json(FEEDBACK_FILE, feedback)
        update_points_and_badges_for_student(answers[answer_id]["student_name"])
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("admin"))

@app.route("/uploads/listening/<filename>")
def listening_file(filename):
    return send_from_directory("data/listening", filename)

@app.route("/uploads/<filename>")
def uploaded_file(filename):
    if not session.get("admin"):
        return "Unauthorized", 401
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == "__main__":
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)