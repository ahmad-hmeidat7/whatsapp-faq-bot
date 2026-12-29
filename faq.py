# FAQ knowledge base in SQLite, searched with Whoosh (Sections 3 and 4).
import re
import sqlite3

from whoosh.fields import ID, TEXT, Schema
from whoosh.filedb.filestore import RamStorage
from whoosh.qparser import OrGroup, QueryParser

THRESHOLD = 2.0

CLINIC_FAQS = [
    ("ما هي ساعات دوام العيادة؟", "من السبت إلى الخميس، من 9 صباحًا حتى 5 مساءً. الجمعة عطلة."),
    ("كيف أحجز موعدًا؟", "أرسل اسمك الكامل واليوم المناسب، وسيؤكد لك موظف الاستقبال الموعد."),
    ("كيف ألغي موعدي أو أؤجله؟", "أبلغنا قبل الموعد بـ 24 ساعة على الأقل، وسنحدد لك موعدًا آخر."),
    ("أين تقع العيادة وما العنوان؟", "العيادة في الخليل، شارع عين سارة، الطابق الثاني."),
    ("كم سعر الكشفية أو المعاينة؟", "كشفية الطبيب 60 شيكل، والمراجعة خلال أسبوع مجانية."),
    ("هل تقبلون التأمين الصحي؟", "نعم، نتعامل مع معظم شركات التأمين. أحضر بطاقة التأمين معك."),
    ("كم تكلفة تنظيف الأسنان؟", "تنظيف الأسنان 120 شيكل، ويستغرق نصف ساعة تقريبًا."),
    ("هل يوجد تبييض أسنان وكم سعره؟", "نعم، جلسة التبييض 500 شيكل بعد فحص الطبيب."),
    ("هل تعالجون الأطفال؟", "نعم، لدينا طبيبة أسنان أطفال أيام الأحد والثلاثاء."),
    ("ما طرق الدفع المتاحة؟", "الدفع نقدًا أو ببطاقة فيزا، والتقسيط متاح لتقويم الأسنان."),
    ("كم مدة تقويم الأسنان؟", "عادة من سنة إلى سنتين، ويحدد الطبيب المدة بعد الفحص والصورة."),
    ("هل يوجد موقف سيارات؟", "نعم، موقف مجاني خلف المبنى."),
]


# ---------- database ----------
def init_faq_db(path):
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS faqs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL UNIQUE, answer TEXT NOT NULL)""")
    conn.executemany("INSERT OR IGNORE INTO faqs (question, answer) VALUES (?, ?)", CLINIC_FAQS)
    conn.commit()
    return conn


def get_faqs(conn):
    return conn.execute("SELECT question, answer FROM faqs").fetchall()


# ---------- search ----------
STOP_WORDS = set("ما هي هو كيف كم هل يوجد في من الي علي او و اين وين شو عندكم بدي".split())


def simplify(text):
    """Remove tashkeel and common prefixes, so that الموعد / موعدي / موعدا match each other."""
    text = re.sub(r"[\u064B-\u0652\u0640]", "", text.lower())
    text = re.sub(r"[أإآ]", "ا", text).replace("ى", "ي").replace("ة", "ه")
    words = []
    for word in re.findall(r"[a-z0-9]+|[\u0621-\u064A]+", text):
        if word in STOP_WORDS:
            continue
        word = re.sub(r"^(وال|بال|لل|ال)(?=\w{3})", "", word)
        word = re.sub(r"(?<=\w{3})(ها|ات|ين|ون|ه|ي|ا)$", "", word)
        words.append(word)
    return " ".join(words)


def build_faq_index(rows):
    schema = Schema(doc_id=ID(stored=True), question=TEXT, answer=TEXT(stored=True))
    index = RamStorage().create_index(schema)
    writer = index.writer()
    for i, (question, answer) in enumerate(rows):
        writer.add_document(doc_id=str(i), question=simplify(question), answer=answer)
    writer.commit()
    return index


def make_parser(index):
    return QueryParser("question", index.schema, group=OrGroup)


def find_answer(question, index, parser, threshold=THRESHOLD):
    query = parser.parse(simplify(question))
    with index.searcher() as searcher:
        results = searcher.search(query, limit=1)
        if not results or results.score(0) < threshold:
            return None
        return results[0]["answer"]
