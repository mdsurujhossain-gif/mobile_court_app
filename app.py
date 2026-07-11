import os
import io
import csv
import logging
from logging.handlers import RotatingFileHandler
from weasyprint import HTML
from datetime import timedelta
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, session, Response
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix
from flask import Flask, render_template, request, redirect,url_for, flash, session, Response, jsonify



app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
csrf = CSRFProtect(app)
load_dotenv() 

app.secret_key = os.environ.get('SECRET_KEY')

app.permanent_session_lifetime = timedelta(minutes=15)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True, 
    SESSION_COOKIE_SECURE=False,   
    SESSION_COOKIE_SAMESITE='Lax',
)

@app.before_request
def make_session_permanent():
    session.permanent = True

# ── লগিং সেটআপ ─────────────────────────────────────────────
log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(log_dir, exist_ok=True)

log_handler = RotatingFileHandler(
    os.path.join(log_dir, "app.log"),
    maxBytes=5 * 1024 * 1024,   # প্রতি ফাইল সর্বোচ্চ ৫MB
    backupCount=5,               # পুরনো ৫টি ফাইল রাখা হবে (app.log.1 ... app.log.5)
    encoding="utf-8"
)
log_handler.setFormatter(logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s"
))
log_handler.setLevel(logging.INFO)

app.logger.addHandler(log_handler)
app.logger.setLevel(logging.INFO)

# কনসোলেও লগ দেখতে চাইলে (ডেভেলপমেন্টের সময় সুবিধাজনক)
console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
app.logger.addHandler(console_handler)


@app.errorhandler(Exception)
def handle_unexpected_error(e):
    app.logger.error(f"Unhandled exception: {e} | path={request.path} | user={getattr(current_user, 'username', 'anonymous')}", exc_info=True)
    return "একটি অপ্রত্যাশিত সমস্যা হয়েছে। অনুগ্রহ করে কিছুক্ষণ পর আবার চেষ্টা করুন।", 500
# ─────────────────────────────────────────────────────────

app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_super_admin = db.Column(db.Boolean, default=False, nullable=False)
    is_active_user = db.Column(db.Boolean, default=True, nullable=False) 

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class CourtRecord(db.Model):
    __tablename__ = 'court_records'
    id = db.Column(db.Integer, primary_key=True)
    division = db.Column(db.String(50))
    district = db.Column(db.String(50))
    upazila = db.Column(db.String(50))
    law_name = db.Column(db.String(255))
    magistrate_info = db.Column(db.String(100))
    court_count = db.Column(db.String(20))
    case_count = db.Column(db.String(20))
    fine_amount = db.Column(db.String(50))
    fined_persons_count = db.Column(db.String(10))
    jail_count = db.Column(db.String(20))
    court_location = db.Column(db.String(255))
    accused_info = db.Column(db.Text)  
    nid_number = db.Column(db.String(50))
    mobile_number = db.Column(db.String(50))
    appeal_information = db.Column(db.Text)
    jail_duration = db.Column(db.Text)
    court_date = db.Column(db.Date) 

LAWS = [
 "দণ্ডবিধি,১৮৬০", "সর্বজনীন জুয়া আইন,১৮৬৭", "সরাই আইন,১৮৬৭", "দালাল আইন,১৮৭৯", "ফেরি আইন,১৮৮৫",
 "রেলওয়ে আইন,১৮৯০", "বন্দর আইন,১৯০৮", "বিদ্যুৎ আইন,২০১৮", "চলচ্চিত্র আইন,১৯১৮", " কিশোর ধূমপান আইন,১৯১৯",
 "বিষ আইন,১৯১৯", "পশু নিষ্ঠুরতা আইন,১৯২০", "পাসপোর্ট আইন,১৯২০", "ক্যান্টনমেন্ট আইন,২০১৮", "মহাসড়ক আইন,২০২১",
 "বন আইন,১৯২৭", "শব্দ দূষণ নিয়ন্ত্রণ বিধিমালা ২০২৫", "বাল্যবিবাহ নিরোধ আইন,২০১৭", "সর্বসাধারণের বিনোদনের স্থান আইন,১৯৩৩",
 "পেট্রোলিয়াম আইন,২০১৬", "ফৌজদারি আইন (শিল্প এলাকা) সংশোধন আইন,১৯৪২", "বন্দর সংরক্ষণ (বিশেষ ব্যবস্থা) আইন,১৯৪৮",
 "মৎস্য সংরক্ষণ ও রক্ষণ আইন,১৯৫০", "প্রবেশ নিয়ন্ত্রণ আইন,১৯৫২", "ভবন নির্মাণ আইন,১৯৫২", "অত্যাবশ্যকীয় পণ্য নিয়ন্ত্রণ আইন,১৯৫৬",
 "পশু জবাই ও মাংসের মান নিয়ন্ত্রণ আইন,২০১১", "নিরাপদ খাদ্য আইন,২০১৩", "বেসামরিক বিমান চলাচল অধ্যাদেশ,১৯৬০",
 "বন্দর কর্তৃপক্ষের জমি ও ভবন (দখল পুনরুদ্ধার) অধ্যাদেশ,১৯৬২", "চলচ্চিত্র সেন্সরশিপ আইন,১৯৬৩", "কৃষি পণ্য বাজার নিয়ন্ত্রণ আইন,১৯৬৪",
 "পাইলটেজ অধ্যাদেশ,১৯৬৯", "সরকার ও স্থানীয় কর্তৃপক্ষের জমি ও ভবন (দখল পুনরুদ্ধার) অধ্যাদেশ,১৯৭০", "বালাইনাশক আইন ২০১৮",
 "জনপ্রতিনিধিত্ব আদেশ,১৯৭২", "মুদ্রণযন্ত্র ও প্রকাশনা (ঘোষণা ও নিবন্ধন) আইন,১৯৭৩", "বাংলাদেশ বন্যপ্রাণী (সংরক্ষণ) আদেশ,১৯৭৩",
 "আঞ্চলিক সমুদ্র ও সামুদ্রিক অঞ্চল আইন,১৯৭৪", "চট্টগ্রাম বন্দর কর্তৃপক্ষ অধ্যাদেশ,১৯৭৬", "মংলা বন্দর কর্তৃপক্ষ আইন,২০২২",
 "অভ্যন্তরীণ নৌচলাচল অধ্যাদেশ,১৯৭৬", "বীজ আইন,২০১৮ ", "নোট-বুক (নিষিদ্ধ)আইন,১৯৮০", "বাংলাদেশ মেডিকেল ও ডেন্টাল কাউন্সিল আইন,২০১০",
 "পাবলিক পরীক্ষা (অপরাধ) আইন,১৯৮০", "চিকিৎসা অনুশীলন ও বেসরকারি ক্লিনিক এবং পরীক্ষাগার (নিয়ন্ত্রণ) অধ্যাদেশ,১৯৮২",
 "ঔষধ ও কসমেটিক্স আইন,২০২৩", "ওজন ও পরিমাপ মানদণ্ড আইন,২০১৮", "মৎস্য ও মৎস্যপণ্য আইন,২০২০", "বাংলাদেশ বণিক জাহাজ চলাচল অধ্যাদেশ,১৯৮৩",
 "বাংলাদেশ ইউনানি ও আয়ুর্বেদিক চিকিৎসক অধ্যাদেশ,১৯৮৩", "বাংলাদেশ হোমিওপ্যাথিক চিকিৎসক অধ্যাদেশ,১৯৮৩", "সড়ক পরিবহন আইন,২০১৮",
 "মাতৃদুগ্ধ বিকল্প (বিপণন নিয়ন্ত্রণ) অধ্যাদেশ,১৯৮৪", "বাংলাদেশ স্ট্যান্ডার্ডস ও টেস্টিং ইনস্টিটিউশন আইন,২০১৮", "অস্থাবর সম্পত্তি হুকুম দখল আইন,১৯৮৮",
 "ইট প্রস্তুত ও ভাটা স্থাপন (নিয়ন্ত্রণ) আইন,২০১৩", "আয়োডিন অভাবজনিত রোগ প্রতিরোধ আইন,১৯৮৯", "মাদকদ্রব্য নিয়ন্ত্রণ আইন,২০১৮",
 "খনি ও খনিজ সম্পদ (নিয়ন্ত্রণ ও উন্নয়ন) আইন,১৯৯২", "বাংলাদেশ পরিবেশ সংরক্ষণ আইন,১৯৫৬(সংশোধিত-২০১০)৫", "পানি সরবরাহ ও পয়ঃনিষ্কাশন কর্তৃপক্ষ আইন,১৯৯৬",
 "বিমানে-নিরাপত্তা বিরোধী অপরাধ দমন আইন,১৯৯৭", "মানবদেহে অঙ্গ-প্রত্যঙ্গ সংযোজন আইন,১৯৯৯", "এসিড নিয়ন্ত্রণ আইন,২০০২",
 "নিরাপদ রক্ত পরিসঞ্চালন আইন,২০০২", "অগ্নি প্রতিরোধ ও নির্বাপণ আইন,২০০৩", "জন্ম ও মৃত্যু নিবন্ধন আইন,২০০৪",
 "ধূমপান ও তামাকজাত দ্রব্য ব্যবহার (নিয়ন্ত্রণ) আইন,২০০৫", "সার ব্যবস্থাপনা আইন,২০০৬", "বাংলাদেশ অ্যাক্রেডিটেশন আইন,২০০৬",
 "কেবল টেলিভিশন নেটওয়ার্ক পরিচালনা আইন,২০০৬", "বাংলাদেশ শ্রম আইন,২০০৬", "ভোক্তা অধিকার সংরক্ষণ আইন,২০০৯",
 "উপজেলা পরিষদ আইন,১৯৮৮", "স্থানীয় সরকার (পৌরসভা) আইন,২০০৯", "স্থানীয় সরকার (সিটি কর্পোরেশন) আইন,২০০৯",
 "স্থানীয় সরকার (ইউনিয়ন পরিষদ) আইন,২০০৯", "পাট অধ্যাদেশ,১৯৬২", "বাংলাদেশ জাতীয় সংগীত, পতাকা ও প্রতীক আদেশ,১৯৭২",
 "বাংলাদেশ গ্যাস আইন,২০১০", "দণ্ডবিধি,১৮৬০,ধারা ৫০৯", "মহনগরী,বিভাগীয় শহর ও জেলা শহরের পৌর এলাকাসহ দেশের সকল পৌর এলাকার খেলার মাঠ, উন্মুক্ত স্থান, উদ্যান এবং প্রাকৃতিক জলাধার সংরক্ষণ আইন,২০০০",
 "রিয়েল এস্টেট উন্নয়ন ও ব্যবস্থাপনা আইন,২০১০", "বায়ুমহাল ও মাটি ব্যবস্থাপনা আইন,২০১০", "দেওয়াল লিখন ও পোস্টার লাগানো (নিয়ন্ত্রণ) আইন,২০১২",
 "বন্যপ্রাণী (সংরক্ষণ ও নিরাপত্তা) আইন,২০১২", "দুর্যোগ ব্যবস্থাপনা আইন,২০১২", "পণ্যে পাটজাত মোড়কের বাধ্যতামূলক ব্যবহার আইন,২০১০",
 "বৈদেশিক কর্মসংস্থান ও অভিবাসী আইন,২০১৩", "মৎস্যখাদ্য ও পশুখাদ্য আইন,২০১০", "মৎস্য হ্যাচারি আইন,২০১০",
 "ভবঘুরে ও নিরাশ্রয় ব্যক্তি (পুনর্বাসন) আইন,২০১১", "বাংলাদেশ ট্রাভেল এজেন্সি (নিবন্ধন ও নিয়ন্ত্রণ) আইন,২০১৩", "বাংলাদেশ হোটেল ও রেস্তোরাঁ আইন,২০১৪",
 "পশুরোগ আইন,২০০৫", "বাংলাদেশ পশু ও পশুজাত পণ্য সঙ্গনিরোধ আইন,২০০৫", "ভোজ্যতেলে ভিটামিন 'এ' সমৃদ্ধকরণ আইন,২০১৩",
 "পর্নোগ্রাফি নিয়ন্ত্রণ আইন,২০১২", "কৃষি বিপণন আইন,২০১৮", "বিস্ফোরক আইন,১৮৮৪", "চট্টগ্রাম উন্নয়ন কর্তৃপক্ষ আইন,২০১৮",
 "রাজশাহী উন্নয়ন কর্তৃপক্ষ আইন,২০১৮", "খুলনা উন্নয়ন কর্তৃপক্ষ আইন,২০১৮", "কক্সবাজার উন্নয়ন কর্তৃপক্ষ আইন,২০১৬",
 "সংক্রামক রোগ (প্রতিরোধ, নিয়ন্ত্রণ ও নির্মূল) আইন,২০১৮", "ফরমালিন নিয়ন্ত্রণ আইন,২০১৫", "বাংলাদেশ টেলিযোগাযোগ নিয়ন্ত্রণ আইন,২০০১ এর ধারা ৭০",
 "চা আইন,২০১৬", "বাংলাদেশ ভেটেরিনারি কাউন্সিল আইন,২০১৯", "দণ্ডবিধি,১৮৬০,ধারা ২২৮;", "দণ্ডবিধি,১৮৬০,ধারা ১৭০ ও ১৭১;",
 "বয়লার আইন,২০২২", "বাংলাদেশ টেলিযোগাযোগ নিয়ন্ত্রণ আইন,২০০১ এর ৬৯,৭০,৭১ ধারা", "খাদ্যদ্রব্য উৎপাদন, মজুত, স্থানান্তর,পরিবহণ, সরবরাহ, বিরতণ ও বিপণন (ক্ষতিকর কার্যক্রম প্রতিরোধ) আইন,২০২৩ ",
 "বাংলাদেশ সরকারী কর্ম কমিশন আইন,২০২৩ ", "ভূমি অপরাধ প্রতিরোধ ও প্রতিকার আইন,২০২৩", "দণ্ডবিধি,১৮৬০,ধারা ২৬২", "কপিরাইট আইন,২০২৩ ", "বাংলাদেশ পানি আইন,২০১৩ "
]
LAW_LINKS = {
    "অত্যাবশ্যকীয় পণ্য নিয়ন্ত্রণ আইন,১৯৫৬": "http://bdlaws.minlaw.gov.bd/act-262.html",
    "দণ্ডবিধি,১৮৬০": "http://bdlaws.minlaw.gov.bd/act-11/section-1945.html",
    "সর্বজনীন জুয়া আইন,১৮৬৭": "http://bdlaws.minlaw.gov.bd/act-16.html",
    "সরাই আইন,১৮৬৭": "http://bdlaws.minlaw.gov.bd/act-details-18.html",
    "দালাল আইন,১৮৭৯": "http://bdlaws.minlaw.gov.bd/act-details-40.html",
    "ফেরি আইন,১৮৮৫": "http://bdlaws.minlaw.gov.bd/act-54.html",
    "রেলওয়ে আইন,১৮৯০": "http://bdlaws.minlaw.gov.bd/act-65.html",
    "বন্দর আইন,১৯০৮": "http://bdlaws.minlaw.gov.bd/act-89.html",
    "বিদ্যুৎ আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1228.html",
    "চলচ্চিত্র আইন,১৯১৮": "http://bdlaws.minlaw.gov.bd/act-details-108.html",
    " কিশোর ধূমপান আইন,১৯১৯": "http://bdlaws.minlaw.gov.bd/act-113.html",
    "বিষ আইন,১৯১৯": "http://bdlaws.minlaw.gov.bd/act-details-114.html",
    "পশু নিষ্ঠুরতা আইন,১৯২০": "http://bdlaws.minlaw.gov.bd/act-115.html",
    "পাসপোর্ট আইন,১৯২০": "http://bdlaws.minlaw.gov.bd/act-121.html",
    "ক্যান্টনমেন্ট আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1246.html",
    "মহাসড়ক আইন,২০২১": "http://bdlaws.minlaw.gov.bd/act-1393.html",
    "বন আইন,১৯২৭": "http://bdlaws.minlaw.gov.bd/act-144.html",
    "শব্দ দূষণ নিয়ন্ত্রণ বিধিমালা ২০২৫": "https://objectstorage.ap-dcc-gazipur-1.oraclecloud15.com/n/axvjbnqprylg/b/V2Ministry/o/office-moef/2025/11/b482a99e-2e2c-4438-adff-d64cc42839a0.pdf",
    "বাল্যবিবাহ নিরোধ আইন,২০১৭": "http://bdlaws.minlaw.gov.bd/act-1207.html",
    "সর্বসাধারণের বিনোদনের স্থান আইন,১৯৩৩": "http://bdlaws.minlaw.gov.bd/act-161.html",
    "পেট্রোলিয়াম আইন,২০১৬": "http://bdlaws.minlaw.gov.bd/act-1190.html",
    "ফৌজদারি আইন (শিল্প এলাকা) সংশোধন আইন,১৯৪২": "http://bdlaws.minlaw.gov.bd/act-details-193.html",
    "বন্দর সংরক্ষণ (বিশেষ ব্যবস্থা) আইন,১৯৪৮": "http://bdlaws.minlaw.gov.bd/act-details-226.html",
    "মৎস্য সংরক্ষণ ও রক্ষণ আইন,১৯৫০": "http://bdlaws.minlaw.gov.bd/act-details-233.html",
    "প্রবেশ নিয়ন্ত্রণ আইন,১৯৫২": "http://bdlaws.minlaw.gov.bd/act-details-251.html",
    "ভবন নির্মাণ আইন,১৯৫২": "http://bdlaws.minlaw.gov.bd/act-254.html",
    "অত্যাবশ্যকীয় পণ্য নিয়ন্ত্রণ আইন,১৯৫৬": "http://bdlaws.minlaw.gov.bd/act-262.html",
    "পশু জবাই ও মাংসের মান নিয়ন্ত্রণ আইন,২০১১": "http://bdlaws.minlaw.gov.bd/act-1079.html",
    "নিরাপদ খাদ্য আইন,২০১৩": "http://bdlaws.minlaw.gov.bd/act-1127.html",
    "বেসামরিক বিমান চলাচল অধ্যাদেশ,১৯৬০": "http://bdlaws.minlaw.gov.bd/act-301.html",
    "বন্দর কর্তৃপক্ষের জমি ও ভবন (দখল পুনরুদ্ধার) অধ্যাদেশ,১৯৬২": "http://bdlaws.minlaw.gov.bd/act-details-322.html",
    "চলচ্চিত্র সেন্সরশিপ আইন,১৯৬৩": "http://bdlaws.minlaw.gov.bd/act-334.html",
    "কৃষি পণ্য বাজার নিয়ন্ত্রণ আইন,১৯৬৪": "http://bdlaws.minlaw.gov.bd/act-details-1259.html",
    "পাইলটেজ অধ্যাদেশ,১৯৬৯": "http://bdlaws.minlaw.gov.bd/act-details-357.html",
    "সরকার ও স্থানীয় কর্তৃপক্ষের জমি ও ভবন (দখল পুনরুদ্ধার) অধ্যাদেশ,১৯৭০": "http://bdlaws.minlaw.gov.bd/act-363/section-20655.html",
    "বালাইনাশক আইন ২০১৮": "http://bdlaws.minlaw.gov.bd/act-1243.html",
    "জনপ্রতিনিধিত্ব আদেশ,১৯৭২": "http://bdlaws.minlaw.gov.bd/act-424.html",
    "মুদ্রণযন্ত্র ও প্রকাশনা (ঘোষণা ও নিবন্ধন) আইন,১৯৭৩": "http://bdlaws.minlaw.gov.bd/act-437/part-214.html",
    "বাংলাদেশ বন্যপ্রাণী (সংরক্ষণ) আদেশ,১৯৭৩": "http://bdlaws.minlaw.gov.bd/act-452.html",
    "আঞ্চলিক সমুদ্র ও সামুদ্রিক অঞ্চল আইন,১৯৭৪": "http://bdlaws.minlaw.gov.bd/act-details-467.html",
    "চট্টগ্রাম বন্দর কর্তৃপক্ষ অধ্যাদেশ,১৯৭৬": "http://bdlaws.minlaw.gov.bd/act-527.html",
    "মংলা বন্দর কর্তৃপক্ষ আইন,২০২২": "http://bdlaws.minlaw.gov.bd/act-details-1403.html",
    "অভ্যন্তরীণ নৌচলাচল অধ্যাদেশ,১৯৭৬": "https://mos.gov.bd/pages/laws",
    "বীজ আইন,২০১৮ ": "http://bdlaws.minlaw.gov.bd/act-details-1227.html",
    "নোট-বুক (নিষিদ্ধ)আইন,১৯৮০": "http://bdlaws.minlaw.gov.bd/act-598.html?lang=bn",
    "বাংলাদেশ মেডিকেল ও ডেন্টাল কাউন্সিল আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-details-1065.html",
    "পাবলিক পরীক্ষা (অপরাধ) আইন,১৯৮০": "http://bdlaws.minlaw.gov.bd/act-610.html",
    "চিকিৎসা অনুশীলন ও বেসরকারি ক্লিনিক এবং পরীক্ষাগার (নিয়ন্ত্রণ) অধ্যাদেশ,১৯৮২": "http://bdlaws.minlaw.gov.bd/act-620.html",
    "ঔষধ ও কসমেটিক্স আইন,২০২৩": "http://bdlaws.minlaw.gov.bd/act-details-1447.html",
    "ওজন ও পরিমাপ মানদণ্ড আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1270.html",
    "মৎস্য ও মৎস্যপণ্য আইন,২০২০": "http://bdlaws.minlaw.gov.bd/act-1348.html",
    "বাংলাদেশ বণিক জাহাজ চলাচল অধ্যাদেশ,১৯৮৩": "http://bdlaws.minlaw.gov.bd/act-642.html",
    "বাংলাদেশ ইউনানি ও আয়ুর্বেদিক চিকিৎসক অধ্যাদেশ,১৯৮৩": "http://bdlaws.minlaw.gov.bd/act-645/section-20129.html",
    "বাংলাদেশ হোমিওপ্যাথিক চিকিৎসক অধ্যাদেশ,১৯৮৩": "http://bdlaws.minlaw.gov.bd/act-649.html",
    "মাতৃদুগ্ধ বিকল্প (বিপণন নিয়ন্ত্রণ) অধ্যাদেশ,১৯৮৪": "http://bdlaws.minlaw.gov.bd/act-671.html",
    "বাংলাদেশ স্ট্যান্ডার্ডস ও টেস্টিং ইনস্টিটিউশন আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-details-1280.html",
    "অস্থাবর সম্পত্তি হুকুম দখল আইন,১৯৮৮": "http://bdlaws.minlaw.gov.bd/act-details-713.html",
    "ইট প্রস্তুত ও ভাটা স্থাপন (নিয়ন্ত্রণ) আইন,২০১৩": "http://bdlaws.minlaw.gov.bd/act-details-1140.html",
    "আয়োডিন অভাবজনিত রোগ প্রতিরোধ আইন,১৯৮৯": "http://bdlaws.minlaw.gov.bd/act-details-719.html",
    "মাদকদ্রব্য নিয়ন্ত্রণ আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1276.html",
    "খনি ও খনিজ সম্পদ (নিয়ন্ত্রণ ও উন্নয়ন) আইন,১৯৯২": "http://bdlaws.minlaw.gov.bd/act-771.html",
    "বাংলাদেশ পরিবেশ সংরক্ষণ আইন,১৯৫৬(সংশোধিত-২০১০)৫": "http://bdlaws.minlaw.gov.bd/act-details-791.html",
    "পানি সরবরাহ ও পয়ঃনিষ্কাশন কর্তৃপক্ষ আইন,১৯৯৬": "http://bdlaws.minlaw.gov.bd/act-804.html",
    "বিমানে-নিরাপত্তা বিরোধী অপরাধ দমন আইন,১৯৯৭": "http://bdlaws.minlaw.gov.bd/act-817.html",
    "মানবদেহে অঙ্গ-প্রত্যঙ্গ সংযোজন আইন,১৯৯৯": "http://bdlaws.minlaw.gov.bd/act-details-828.html",
    "এসিড নিয়ন্ত্রণ আইন,২০০২": "http://bdlaws.minlaw.gov.bd/act-882.html",
    "নিরাপদ রক্ত পরিসঞ্চালন আইন,২০০২": "http://bdlaws.minlaw.gov.bd/act-889.html",
    "অগ্নি প্রতিরোধ ও নির্বাপণ আইন,২০০৩": "http://bdlaws.minlaw.gov.bd/act-900.html",
    "জন্ম ও মৃত্যু নিবন্ধন আইন,২০০৪": "http://bdlaws.minlaw.gov.bd/act-921.html",
    "ধূমপান ও তামাকজাত দ্রব্য ব্যবহার (নিয়ন্ত্রণ) আইন,২০০৫": "http://bdlaws.minlaw.gov.bd/act-927.html",
    "সার ব্যবস্থাপনা আইন,২০০৬": "http://bdlaws.minlaw.gov.bd/act-934.html",
    "বাংলাদেশ অ্যাক্রেডিটেশন আইন,২০০৬": "http://bdlaws.minlaw.gov.bd/act-945.html",
    "কেবল টেলিভিশন নেটওয়ার্ক পরিচালনা আইন,২০০৬": "http://bdlaws.minlaw.gov.bd/act-949.html",
    "বাংলাদেশ শ্রম আইন,২০০৬": "http://bdlaws.minlaw.gov.bd/act-952.html",
    "ভোক্তা অধিকার সংরক্ষণ আইন,২০০৯": "http://bdlaws.minlaw.gov.bd/act-1014.html",
    "উপজেলা পরিষদ আইন,১৯৮৮": "http://bdlaws.minlaw.gov.bd/act-827.html",
    "স্থানীয় সরকার (পৌরসভা) আইন,২০০৯": "http://bdlaws.minlaw.gov.bd/act-1024.html",
    "স্থানীয় সরকার (সিটি কর্পোরেশন) আইন,২০০৯": "http://bdlaws.minlaw.gov.bd/act-1026.html",
    "স্থানীয় সরকার (ইউনিয়ন পরিষদ) আইন,২০০৯": "http://bdlaws.minlaw.gov.bd/act-1027.html",
    "পাট অধ্যাদেশ,১৯৬২": "http://bdlaws.minlaw.gov.bd/act-325.html",
    "বাংলাদেশ জাতীয় সংগীত, পতাকা ও প্রতীক আদেশ,১৯৭২": "http://bdlaws.minlaw.gov.bd/act-418.html",
    "বাংলাদেশ গ্যাস আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-1052.html",
    "দণ্ডবিধি,১৮৬০,ধারা ৫০৯": "http://bdlaws.minlaw.gov.bd/act-11/section-3572.html?lang=bn",
    "মহনগরী,বিভাগীয় শহর ও জেলা শহরের পৌর এলাকাসহ দেশের সকল পৌর এলাকার খেলার মাঠ, উন্মুক্ত স্থান, উদ্যান এবং প্রাকৃতিক জলাধার সংরক্ষণ আইন,২০০০": "http://bdlaws.minlaw.gov.bd/act-847.html",
    "রিয়েল এস্টেট উন্নয়ন ও ব্যবস্থাপনা আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-1055.html",
    "বায়ুমহাল ও মাটি ব্যবস্থাপনা আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-1066.html",
    "দেওয়াল লিখন ও পোস্টার লাগানো (নিয়ন্ত্রণ) আইন,২০১২": "http://bdlaws.minlaw.gov.bd/act-details-1084.html",
    "বন্যপ্রাণী (সংরক্ষণ ও নিরাপত্তা) আইন,২০১২": "http://bdlaws.minlaw.gov.bd/act-1102.html",
    "দুর্যোগ ব্যবস্থাপনা আইন,২০১২": "http://bdlaws.minlaw.gov.bd/act-1103.html",
    "পণ্যে পাটজাত মোড়কের বাধ্যতামূলক ব্যবহার আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-details-1058.html",
    "বৈদেশিক কর্মসংস্থান ও অভিবাসী আইন,২০১৩": "http://bdlaws.minlaw.gov.bd/act-1131.html",
    "মৎস্যখাদ্য ও পশুখাদ্য আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-details-1029.html",
    "মৎস্য হ্যাচারি আইন,২০১০": "http://bdlaws.minlaw.gov.bd/act-1042.html",
    "ভবঘুরে ও নিরাশ্রয় ব্যক্তি (পুনর্বাসন) আইন,২০১১": "http://bdlaws.minlaw.gov.bd/act-1078.html",
    "বাংলাদেশ ট্রাভেল এজেন্সি (নিবন্ধন ও নিয়ন্ত্রণ) আইন,২০১৩": "http://bdlaws.minlaw.gov.bd/act-1141.html",
    "বাংলাদেশ হোটেল ও রেস্তোরাঁ আইন,২০১৪": "http://bdlaws.minlaw.gov.bd/act-details-1154.html",
    "পশুরোগ আইন,২০০৫": "http://bdlaws.minlaw.gov.bd/act-details-925.html",
    "বাংলাদেশ পশু ও পশুজাত পণ্য সঙ্গনিরোধ আইন,২০০৫": "http://bdlaws.minlaw.gov.bd/act-926.html",
    "ভোজ্যতেলে ভিটামিন 'এ' সমৃদ্ধকরণ আইন,২০১৩": "hhttp://bdlaws.minlaw.gov.bd/act-details-1143.html",
    "পর্নোগ্রাফি নিয়ন্ত্রণ আইন,২০১২": "http://bdlaws.minlaw.gov.bd/act-details-1091.html",
    "কৃষি বিপণন আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1259.html",
    "বিস্ফোরক আইন,১৮৮৪": "http://bdlaws.minlaw.gov.bd/act-52/section-16585.html",
    "চট্টগ্রাম উন্নয়ন কর্তৃপক্ষ আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1249.html",
    "রাজশাহী উন্নয়ন কর্তৃপক্ষ আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-details-1225.html",
    "খুলনা উন্নয়ন কর্তৃপক্ষ আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1250.html",
    "কক্সবাজার উন্নয়ন কর্তৃপক্ষ আইন,২০১৬": "http://bdlaws.minlaw.gov.bd/act-1179.html",
    "সংক্রামক রোগ (প্রতিরোধ, নিয়ন্ত্রণ ও নির্মূল) আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-details-1274.html",
    "ফরমালিন নিয়ন্ত্রণ আইন,২০১৫": "hhttp://bdlaws.minlaw.gov.bd/act-details-1158.html",
    "বাংলাদেশ টেলিযোগাযোগ নিয়ন্ত্রণ আইন,২০০১ এর ধারা ৭০": "http://bdlaws.minlaw.gov.bd/act-857/section-33648.html",
    "চা আইন,২০১৬": "http://bdlaws.minlaw.gov.bd/act-1195.html",
    "বাংলাদেশ ভেটেরিনারি কাউন্সিল আইন,২০১৯": "http://bdlaws.minlaw.gov.bd/act-details-1293.html",
    "দণ্ডবিধি,১৮৬০,ধারা ২২৮;": "http://bdlaws.minlaw.gov.bd/act-11/section-3009.html",
    "দণ্ডবিধি,১৮৬০,ধারা ১৭০ ও ১৭১;": "http://bdlaws.minlaw.gov.bd/act-11/section-2917.html?lang=bn",
    "বয়লার আইন,২০২২": "http://bdlaws.minlaw.gov.bd/act-1402.html",
    "বাংলাদেশ টেলিযোগাযোগ নিয়ন্ত্রণ আইন,২০০১ এর ৬৯,৭০,৭১ ধারা": "http://bdlaws.minlaw.gov.bd/act-857/section-33647.html",
    "খাদ্যদ্রব্য উৎপাদন, মজুত, স্থানান্তর,পরিবহণ, সরবরাহ, বিরতণ ও বিপণন (ক্ষতিকর কার্যক্রম প্রতিরোধ) আইন,২০২৩ ": "http://bdlaws.minlaw.gov.bd/act-details-1438.html",
    "বাংলাদেশ সরকারী কর্ম কমিশন আইন,২০২৩ ": "http://bdlaws.minlaw.gov.bd/act-1419.html",
    "ভূমি অপরাধ প্রতিরোধ ও প্রতিকার আইন,২০২৩": "http://bdlaws.minlaw.gov.bd/act-details-1454.html",
    "দণ্ডবিধি,১৮৬০,ধারা ২৬২": "http://bdlaws.minlaw.gov.bd/act-11/section-3054.html?lang=bn",
    "কপিরাইট আইন,২০২৩ ": "http://bdlaws.minlaw.gov.bd/act-1452.html",
    "বাংলাদেশ পানি আইন,২০১৩ ": "http://bdlaws.minlaw.gov.bd/act-1114.html",
    "সড়ক পরিবহন আইন,২০১৮": "http://bdlaws.minlaw.gov.bd/act-1262.html"
}

DIVISIONS = ["রাজশাহী"]
DISTRICTS = ["নওগাঁ"]
UPAZILAS = ["নওগাঁ সদর", "বদলগাছী", "আত্রাই", "রানীনগর", "মান্দা", "মহাদেবপুর", "পোরশা", "সাপাহার", "পত্নীতলা", "নিয়ামতপুর", "ধামইরহাট"]
MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]

def convert_to_bn(number):
    if number is None:
        return ""
    number_str = str(number)
    en_to_bn = {
        '0': '০', '1': '১', '2': '২', '3': '৩', '4': '৪',
        '5': '৫', '6': '৬', '7': '৭', '8': '৮', '9': '৯'
    }
    result = ""
    for char in number_str:
        if char in en_to_bn:
            result += en_to_bn[char]
        else:
            result += char 
    return result

@app.template_filter('format_date_bn')
def format_date_bn(value):
    if value is None:
        return ""
    if hasattr(value, 'strftime'):
        value = value.strftime('%d-%m-%Y')
    return convert_to_bn(value)

app.jinja_env.filters['format_date_bn'] = format_date_bn
app.jinja_env.filters['convert_to_bn'] = convert_to_bn

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"]
)

@app.route('/login', methods=['GET', 'POST'])
@limiter.limit("5 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            if not user.is_active_user:                          # ✅ এই চেক যোগ করুন
                flash('আপনার অ্যাকাউন্ট নিষ্ক্রিয় করা হয়েছে। অ্যাডমিনের সাথে যোগাযোগ করুন।')
                return redirect(url_for('login'))
            login_user(user)
            app.logger.info(f"লগইন সফল — ইউজার: {username}, IP: {request.remote_addr}")
            return redirect(url_for('dashboard'))
        else:
            app.logger.warning(f"ব্যর্থ লগইন চেষ্টা — ইউজারনেম: {username}, IP: {request.remote_addr}")
            flash("ভুল ইউজারনেম অথবা পাসওয়ার্ড!", "danger")
            
    return render_template('login.html')

@app.route('/dashboard', methods=['GET', 'POST'])
@login_required
def dashboard():
    if request.method == 'POST':
        date_str = request.form.get('court_date') 
        new_record = CourtRecord(
            division=request.form.get('division'),
            district=request.form.get('district'),
            upazila=request.form.get('upazila'),
            court_location=request.form.get('court_location'),
            law_name=request.form.get('law_name'),
            magistrate_info = request.form.get('magistrate_info'),
            court_count=convert_to_bn(request.form.get('court_count')),
            case_count=convert_to_bn(request.form.get('case_count')),
            fine_amount=convert_to_bn(request.form.get('fine_amount')),
            fined_persons_count=convert_to_bn(request.form.get('fined_persons_count')),
            jail_count=convert_to_bn(request.form.get('jail_count')),
            accused_info=request.form.get('accused_info'),
            nid_number=convert_to_bn(request.form.get('nid_number')),
            mobile_number=convert_to_bn(request.form.get('mobile_number')),
            appeal_information = request.form.get('appeal_info'),
            jail_duration = request.form.get('jail_duration'), 
            court_date=datetime.strptime(date_str, '%Y-%m-%d').date()
        )
        db.session.add(new_record)
        db.session.commit()
        app.logger.info(f"নতুন রেকর্ড তৈরি — আইডি: {new_record.id}, ইউজার: {current_user.username}, IP: {request.remote_addr}")
        flash("ডাটা সফলভাবে সংরক্ষিত হয়েছে!", "success")
        return redirect(url_for('dashboard'))

    return render_template('dashboard.html',
                           laws=LAWS,
                           upazilas=UPAZILAS,
                           months=MONTHS,
                           division=DIVISIONS,
                           district=DISTRICTS)

# এটি পেজিনেশন ও ডাউনলোডের জন্য বেস কুয়েরি তৈরি করবে
def build_filtered_query(args):
    id = args.get('filter_id')
    magistrate = args.get('filter_magistrate')
    month = args.get('filter_month')
    year_input = args.get('filter_year')
    division = args.get('filter_division')
    district = args.get('filter_district')
    upazila = args.get('filter_upazila')
    law = args.get('filter_law')
    accused = args.get('filter_accused_info')
    nid_mobile = args.get('filter_nid_mobile')
    location = args.get('filter_location')
    jailed_duration = args.get('filter_jailed_duration')
    date_from = args.get('filter_date_from', '').strip()
    date_to   = args.get('filter_date_to', '').strip()

    query = CourtRecord.query

    # ── ডেট রেঞ্জ ফিল্টার ──
    if date_from:
        try:
            query = query.filter(CourtRecord.court_date >= datetime.strptime(date_from, '%Y-%m-%d').date())
        except ValueError:
            pass
    if date_to:
        try:
            query = query.filter(CourtRecord.court_date <= datetime.strptime(date_to, '%Y-%m-%d').date())
        except ValueError:
            pass

    # date range না থাকলে পুরনো month/year ফিল্টার কাজ করবে
    if not date_from and not date_to:
        if month and month.strip() != "" and month != "সকল মাস":
            if month in MONTHS:
                month_index = MONTHS.index(month) + 1
                query = query.filter(db.extract('month', CourtRecord.court_date) == month_index)

        if year_input and year_input.strip() != "" and year_input != "সকল বছর":
            trans = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
            query = query.filter(db.extract('year', CourtRecord.court_date) == year_input.translate(trans))

    if division and division != "সকল বিভাগ":
        query = query.filter(CourtRecord.division == division)
    if district and district != "সকল জেলা":
        query = query.filter(CourtRecord.district == district)
    if upazila and upazila != "সকল উপজেলা":
        query = query.filter(CourtRecord.upazila == upazila)
    if law and law != "সকল আইন":
        query = query.filter(CourtRecord.law_name == law)

    if id and id.strip() != "":
        trans = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
        eng_id = id.translate(trans) # বাংলা সংখ্যাকে ইংরেজিতে রূপান্তর
        if eng_id.isdigit():
            query = query.filter(CourtRecord.id == int(eng_id))

    if accused and accused.strip() != "":
        query = query.filter(CourtRecord.accused_info.contains(accused))

    if nid_mobile and nid_mobile.strip() != "":
        raw_term = nid_mobile.strip()
        bn_term = convert_to_bn(raw_term)
        query = query.filter(db.or_(
            CourtRecord.nid_number.contains(raw_term),
            CourtRecord.nid_number.contains(bn_term),
            CourtRecord.mobile_number.contains(raw_term),
            CourtRecord.mobile_number.contains(bn_term),
        ))

    if magistrate and magistrate.strip() != "":
        query = query.filter(CourtRecord.magistrate_info.contains(magistrate))
    
    if location and location.strip() != "":
        query = query.filter(CourtRecord.court_location.contains(location))
    if jailed_duration and jailed_duration.strip() != "":
        query = query.filter(CourtRecord.jail_duration.contains(jailed_duration))

    return query.order_by(CourtRecord.court_date.desc())

@app.route('/report')
@login_required
def report():
    page = request.args.get('page', 1, type=int)
    per_page = 10

    query = build_filtered_query(request.args)

    # this is added for overall report aggregrate

    records_all = query.all()

    bn_to_en = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

    total_courts = 0
    total_cases = 0
    total_jail = 0
    total_fine = 0
    total_fined_persons = 0

    for r in records_all:
        total_courts += int((r.court_count or "0").translate(bn_to_en))
        total_cases += int((r.case_count or "0").translate(bn_to_en))
        total_jail += int((r.jail_count or "0").translate(bn_to_en))
        total_fined_persons += int((r.fined_persons_count or "0").translate(bn_to_en))

        if r.fine_amount:
            fine = ''.join(ch for ch in str(r.fine_amount) if ch.isdigit() or ch in "০১২৩৪৫৬৭৮৯")
            total_fine += int(fine.translate(bn_to_en) or 0)

    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    # 'page' কি-টি url_args থেকে সরানো হয়েছে
    url_args = request.args.to_dict()
    url_args.pop('page', None)

    return render_template('report.html',
                           total_courts=total_courts,
                           total_cases=total_cases,
                           total_jail=total_jail,
                           total_fine=total_fine,
                           total_fined_persons=total_fined_persons,
                           pagination=pagination,
                           records=pagination.items,
                           page=page,
                           total_pages=pagination.pages,
                           total_records=pagination.total,
                           start_count=((page - 1) * per_page) + 1 if pagination.total > 0 else 0,
                           end_count=min(page * per_page, pagination.total),
                           url_args=url_args,
                           division=DIVISIONS,
                           district=DISTRICTS,
                           upazilas=UPAZILAS,
                           laws=LAWS,
                           months=MONTHS)

@app.route('/report/download')
def download_report():
    f_division = request.args.get('filter_division', 'সকল বিভাগ')
    f_district = request.args.get('filter_district', 'সকল জেলা')
    f_upazila = request.args.get('filter_upazila', 'সকল উপজেলা')
    f_month = request.args.get('filter_month', 'সকল মাস')
    f_year = request.args.get('filter_year', 'সকল বছর')

    records = build_filtered_query(request.args).all()

    output = io.StringIO()
    output.write(u'\ufeff')
    writer = csv.writer(output)

    writer.writerow(["মোবাইল কোর্ট প্রতিবেদন"])
    writer.writerow([f"বিভাগ: {f_division}", f"জেলা: {f_district}"])
    writer.writerow([f"উপজেলা: {f_upazila}", f"মাস: {f_month}", f"বছর: {convert_to_bn(f_year) if f_year != 'সকল বছর' else f_year}"])
    writer.writerow([]) 

    writer.writerow(["ক্রমিক নং", "বিভাগ", "জেলা", "উপজেলা", "আইনের নাম", "আদালতের সংখ্যা", "মামলার সংখ্যা", "জরিমানার পরিমাণ (টাকা)", "অর্থদণ্ড প্রাপ্ত ব্যক্তির সংখ্যা", "কারাদণ্ড সংখ্যা", "এনআইডি নং", "মোবাইল নং", "মাস", "বছর"])

    for index, record in enumerate(records, start=1):
        writer.writerow([
            convert_to_bn(index), record.division, record.district, record.upazila, record.law_name,
            record.court_count, record.case_count, record.fine_amount, record.fined_persons_count, record.jail_count,
            record.nid_number or "", record.mobile_number or "",
            format_date_bn(record.court_date) if record.court_date else "", record.court_date.year if record.court_date else ""
        ])

    output.seek(0)
    app.logger.info(f"CSV রিপোর্ট ডাউনলোড — IP: {request.remote_addr}, ফিল্টার: {request.args.to_dict()}")
    return Response(output.getvalue(), mimetype="text/csv", headers={"Content-disposition": "attachment; filename=Mobile_Court_Report.csv"})


@app.route('/report/pdf')
def download_pdf_report():
    f_division   = request.args.get('filter_division',    'সকল বিভাগ')
    f_district   = request.args.get('filter_district',    'সকল জেলা')
    f_upazila    = request.args.get('filter_upazila',     'সকল উপজেলা')
    # f_month      = request.args.get('filter_month',       'সকল মাস')
    # f_year       = request.args.get('filter_year',        'সকল বছর')
    f_start      = request.args.get('filter_date_from',       'সকল মাস')
    f_end       = request.args.get('filter_date_to',        'সকল বছর')
    f_location   = request.args.get('filter_location',    '')
    f_magistrate = request.args.get('filter_magistrate',  '')
    f_law        = request.args.get('filter_law',         '')
    f_id         = request.args.get('filter_id',          '')
    f_accused    = request.args.get('filter_accused_info','')
    f_nid_mobile = request.args.get('filter_nid_mobile','')

    records = build_filtered_query(request.args).all()

    bn_to_en = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
    total_courts = 0
    total_cases  = 0
    total_jail   = 0
    total_fine   = 0
    total_fined_persons = 0
    for r in records:
        total_courts += int((r.court_count or "0").translate(bn_to_en))
        total_cases  += int((r.case_count  or "0").translate(bn_to_en))
        total_jail   += int((r.jail_count  or "0").translate(bn_to_en))
        total_fined_persons += int((r.fined_persons_count or "0").translate(bn_to_en))
        if r.fine_amount:
            fine = ''.join(ch for ch in str(r.fine_amount) if ch.isdigit() or ch in "০১২৩৪৫৬৭৮৯")
            total_fine += int(fine.translate(bn_to_en) or 0)

    rendered = render_template(
        'pdf_report_template.html',
        records=records,
        f_division=f_division,
        f_district=f_district,
        f_upazila=f_upazila,
        f_start=f_start,
        f_end=f_end,
        f_location=f_location,
        f_magistrate=f_magistrate,
        f_law=f_law,
        f_id=f_id,
        f_accused=f_accused,
        f_nid_mobile=f_nid_mobile,
        total_courts=convert_to_bn(total_courts),
        total_cases=convert_to_bn(total_cases),
        total_jail=convert_to_bn(total_jail),
        total_fine=convert_to_bn(total_fine),
        total_fined_persons=convert_to_bn(total_fined_persons),
    )

    pdf = HTML(string=rendered, base_url=request.base_url).write_pdf()
    app.logger.info(f"PDF রিপোর্ট ডাউনলোড — IP: {request.remote_addr}, ফিল্টার: {request.args.to_dict()}")
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=Mobile_Court_Report.pdf"})


@app.route('/analytics')
@login_required
def analytics():
    from collections import Counter

    date_from_str = request.args.get('filter_date_from', '').strip()
    date_to_str   = request.args.get('filter_date_to', '').strip()
    nid_mobile_str = request.args.get('filter_nid_mobile', '').strip()

    # ডেট রেঞ্জ না থাকলে সব রেকর্ড; থাকলে ফিল্টার করা
    query = CourtRecord.query
    try:
        if date_from_str:
            query = query.filter(CourtRecord.court_date >= datetime.strptime(date_from_str, '%Y-%m-%d').date())
        if date_to_str:
            query = query.filter(CourtRecord.court_date <= datetime.strptime(date_to_str, '%Y-%m-%d').date())
    except ValueError:
        pass

    if nid_mobile_str:
        bn_term = convert_to_bn(nid_mobile_str)
        query = query.filter(db.or_(
            CourtRecord.nid_number.contains(nid_mobile_str),
            CourtRecord.nid_number.contains(bn_term),
            CourtRecord.mobile_number.contains(nid_mobile_str),
            CourtRecord.mobile_number.contains(bn_term),
        ))

    records = query.all()

    bn_to_en = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
    total_courts = 0
    total_cases  = 0
    total_jail   = 0
    total_fine   = 0
    total_fined_persons = 0

    law_counter      = Counter()
    location_counter = Counter()
    upazila_counter  = Counter()
    EN_MONTHS = {
        1:"জানুয়ারি", 2:"ফেব্রুয়ারি", 3:"মার্চ",
        4:"এপ্রিল",   5:"মে",          6:"জুন",
        7:"জুলাই",    8:"আগস্ট",       9:"সেপ্টেম্বর",
        10:"অক্টোবর", 11:"নভেম্বর",   12:"ডিসেম্বর"
    }
    month_counter = Counter()

    for r in records:
        total_courts += int((r.court_count or "0").translate(bn_to_en))
        total_cases  += int((r.case_count  or "0").translate(bn_to_en))
        total_jail   += int((r.jail_count  or "0").translate(bn_to_en))
        total_fined_persons += int((r.fined_persons_count or "0").translate(bn_to_en))
        if r.fine_amount:
            fine = ''.join(ch for ch in str(r.fine_amount) if ch.isdigit() or ch in "০১২৩৪৫৬৭৮৯")
            total_fine += int(fine.translate(bn_to_en) or 0)

        case_count_int = int((r.case_count or "0").translate(bn_to_en))

        if r.law_name:
            law_counter[r.law_name] += case_count_int
        if r.court_location:
            location_counter[r.court_location.strip()] += case_count_int
        if r.upazila:
            upazila_counter[r.upazila] += case_count_int
        if r.court_date:
            label = f"{EN_MONTHS.get(r.court_date.month, '')} {r.court_date.year}"
            month_counter[label] += case_count_int

    top15_laws    = law_counter.most_common(15)
    law_labels    = [l[0] for l in top15_laws]
    law_counts    = [l[1] for l in top15_laws]
    top_law       = top15_laws[0][0] if top15_laws else ""
    top_law_count = top15_laws[0][1] if top15_laws else 0

    top_locations   = location_counter.most_common(15)
    location_labels = [l[0] for l in top_locations]
    location_counts = [l[1] for l in top_locations]

    top_upazilas   = upazila_counter.most_common(15)
    upazila_labels = [u[0] for u in top_upazilas]
    upazila_counts = [u[1] for u in top_upazilas]

    def month_sort_key(item):
        parts = item[0].split()
        try:
            m_idx = list(EN_MONTHS.values()).index(parts[0]) + 1
            yr    = int(parts[1]) if len(parts) > 1 else 0
            return yr * 100 + m_idx
        except (ValueError, IndexError):
            return 0

    sorted_months = sorted(month_counter.items(), key=month_sort_key)
    month_labels  = [m[0] for m in sorted_months]
    month_counts  = [m[1] for m in sorted_months]

    # সকল আইনের তালিকা: প্রতিটি আইনের মামলা সংখ্যা, বেশি থেকে কম অনুসারে সাজানো
    # (সমান সংখ্যার ক্ষেত্রে LAWS লিস্টের মূল ক্রম বজায় থাকবে)
    all_laws_counts_raw = [law_counter.get(law, 0) for law in LAWS]
    all_laws_pairs = sorted(
        enumerate(zip(LAWS, all_laws_counts_raw)),
        key=lambda item: (-item[1][1], item[0])
    )
    all_laws_pairs = [(law, count) for _, (law, count) in all_laws_pairs]
    max_law_count = max(all_laws_counts_raw) if all_laws_counts_raw else 0

    return render_template(
        'analytics.html',
        total_courts    = total_courts,
        total_cases     = total_cases,
        total_fine      = total_fine,
        total_jail      = total_jail,
        total_fined_persons = total_fined_persons,
        top_law         = top_law,
        top_law_count   = top_law_count,
        law_labels      = law_labels,
        law_counts      = law_counts,
        location_labels = location_labels,
        location_counts = location_counts,
        upazila_labels  = upazila_labels,
        upazila_counts  = upazila_counts,
        month_labels    = month_labels,
        month_counts    = month_counts,
        filter_date_from = date_from_str,
        filter_date_to   = date_to_str,
        filter_nid_mobile = nid_mobile_str,
        all_laws_pairs   = all_laws_pairs,
        max_law_count    = max_law_count,
        law_links        = LAW_LINKS,
    )

# ── রেকর্ড খোঁজার API (AJAX) ─────────────────────────────────────
@app.route('/get_record/<int:record_id>')
@login_required
def get_record(record_id):
    record = CourtRecord.query.get(record_id)
    if not record:
        return jsonify({'error': f'আইডি {record_id} নম্বরের কোনো রেকর্ড পাওয়া যায়নি।'}), 404

    return jsonify({
        'id':                 record.id,
        'division':           record.division,
        'district':           record.district,
        'upazila':            record.upazila,
        'court_location':     record.court_location,
        'magistrate_info':    record.magistrate_info,
        'law_name':           record.law_name,
        'court_count':        record.court_count,
        'case_count':         record.case_count,
        'fine_amount':        record.fine_amount,
        'fined_persons_count': record.fined_persons_count,
        'jail_count':         record.jail_count,
        'jail_duration':      record.jail_duration,
        'appeal_information': record.appeal_information,
        'accused_info':       record.accused_info,
        'nid_number':         record.nid_number,
        'mobile_number':      record.mobile_number,
        # তারিখ HTML date input-এর জন্য YYYY-MM-DD ফরম্যাটে
        'court_date': record.court_date.strftime('%Y-%m-%d') if record.court_date else '',
    })


# ── রেকর্ড আপডেট করার route ─────────────────────────────────────
@app.route('/edit_record', methods=['POST'])
@login_required
def edit_record():
    record_id = request.form.get('record_id', type=int)
    record = CourtRecord.query.get(record_id)

    if not record:
        flash(f'আইডি {record_id} নম্বরের রেকর্ড পাওয়া যায়নি!', 'danger')
        return redirect(url_for('dashboard'))

    date_str = request.form.get('court_date')

    record.division           = request.form.get('division')
    record.district           = request.form.get('district')
    record.upazila            = request.form.get('upazila')
    record.court_location     = request.form.get('court_location')
    record.magistrate_info    = request.form.get('magistrate_info')
    record.law_name           = request.form.get('law_name')
    record.court_count        = convert_to_bn(request.form.get('court_count'))
    record.case_count         = convert_to_bn(request.form.get('case_count'))
    record.fine_amount        = convert_to_bn(request.form.get('fine_amount'))
    record.fined_persons_count = convert_to_bn(request.form.get('fined_persons_count'))
    record.jail_count         = convert_to_bn(request.form.get('jail_count'))
    record.jail_duration      = request.form.get('jail_duration')
    record.appeal_information = request.form.get('appeal_info')
    record.accused_info       = request.form.get('accused_info')
    record.nid_number         = convert_to_bn(request.form.get('nid_number'))
    record.mobile_number      = convert_to_bn(request.form.get('mobile_number'))

    if date_str:
        record.court_date = datetime.strptime(date_str, '%Y-%m-%d').date()

    db.session.commit()
    app.logger.info(f"রেকর্ড আপডেট — আইডি: {record_id}, ইউজার: {current_user.username}, IP: {request.remote_addr}")
    flash(f'রেকর্ড আইডি {record_id} সফলভাবে আপডেট হয়েছে!', 'success')
    return redirect(url_for('dashboard'))

# ── রেকর্ড প্রিভিউ (মুছে ফেলার আগে নিশ্চিত করার জন্য) ─────────────────
@app.route('/preview_record/<int:record_id>')
@login_required
def preview_record(record_id):
    record = CourtRecord.query.get(record_id)
    if not record:
        return jsonify({'error': f'আইডি {record_id} নম্বরের কোনো রেকর্ড পাওয়া যায়নি।'}), 404

    return jsonify({
        'id':              record.id,
        'division':        record.division,
        'district':        record.district,
        'upazila':         record.upazila,
        'court_location':  record.court_location,
        'magistrate_info': record.magistrate_info,
        'law_name':        record.law_name,
        'court_count':     record.court_count,
        'case_count':      record.case_count,
        'fine_amount':     record.fine_amount,
        'fined_persons_count': record.fined_persons_count,
        'jail_count':      record.jail_count,
        'accused_info':    record.accused_info,
        'nid_number':      record.nid_number,
        'mobile_number':   record.mobile_number,
        'court_date':      record.court_date.strftime('%d/%m/%Y') if record.court_date else '',
    })


# ── রেকর্ড মুছে ফেলার route ─────────────────────────────────────
@app.route('/delete_record/<int:record_id>', methods=['POST'])
@login_required
def delete_record(record_id):
    record = CourtRecord.query.get(record_id)

    if not record:
        return jsonify({'success': False, 'message': f'আইডি {record_id} নম্বরের রেকর্ড পাওয়া যায়নি!'}), 404

    db.session.delete(record)
    db.session.commit()
    app.logger.warning(f"রেকর্ড ডিলিট — আইডি: {record_id}, ইউজার: {current_user.username}, IP: {request.remote_addr}")

    return jsonify({'success': True, 'message': f'রেকর্ড আইডি {record_id} সফলভাবে মুছে ফেলা হয়েছে!'})

# ── পাসওয়ার্ড পরিবর্তন (সকল ইউজার নিজে করতে পারবেন) ─────────────
@app.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        old_password = request.form.get('old_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        if not current_user.check_password(old_password):
            flash('পুরনো পাসওয়ার্ড সঠিক নয়!', 'danger')
            return redirect(url_for('change_password'))

        if len(new_password) < 6:
            flash('নতুন পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে!', 'danger')
            return redirect(url_for('change_password'))

        if new_password != confirm_password:
            flash('নতুন পাসওয়ার্ড ও নিশ্চিত পাসওয়ার্ড মিলছে না!', 'danger')
            return redirect(url_for('change_password'))

        current_user.set_password(new_password)
        db.session.commit()
        app.logger.info(f"পাসওয়ার্ড পরিবর্তন — ইউজার: {current_user.username}, IP: {request.remote_addr}")
        flash('পাসওয়ার্ড সফলভাবে পরিবর্তন হয়েছে!', 'success')
        return redirect(url_for('dashboard'))

    return render_template('change_password.html')


# ── সুপার অ্যাডমিন প্যানেল ─────────────────────────────────────────
@app.route('/admin')
@login_required
def admin_panel():
    if not current_user.is_super_admin:
        flash('এই পাতায় প্রবেশের অনুমতি নেই!', 'danger')
        return redirect(url_for('dashboard'))
    users = User.query.order_by(User.id).all()
    return render_template('admin_panel.html', users=users)


@app.route('/admin/create_user', methods=['POST'])
@login_required
def admin_create_user():
    if not current_user.is_super_admin:
        flash('অনুমতি নেই!', 'danger')
        return redirect(url_for('dashboard'))

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    is_super_admin = request.form.get('is_super_admin') == 'on'

    if not username or not password:
        flash('ইউজারনেম ও পাসওয়ার্ড আবশ্যক!', 'danger')
        return redirect(url_for('admin_panel'))

    if len(password) < 6:
        flash('পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে!', 'danger')
        return redirect(url_for('admin_panel'))

    if User.query.filter_by(username=username).first():
        flash(f'"{username}" ইউজারনেমটি আগেই নেওয়া আছে!', 'danger')
        return redirect(url_for('admin_panel'))

    new_user = User(username=username, is_super_admin=is_super_admin)
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.commit()
    app.logger.info(f"নতুন ইউজার তৈরি — '{username}', সুপার অ্যাডমিন: {is_super_admin}, তৈরিকারী: {current_user.username}, IP: {request.remote_addr}")
    flash(f'ইউজার "{username}" সফলভাবে তৈরি হয়েছে!', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/change_password/<int:user_id>', methods=['POST'])
@login_required
def admin_change_password(user_id):
    if not current_user.is_super_admin:
        flash('অনুমতি নেই!', 'danger')
        return redirect(url_for('dashboard'))

    user = User.query.get(user_id)
    if not user:
        flash('ইউজার পাওয়া যায়নি!', 'danger')
        return redirect(url_for('admin_panel'))

    new_password = request.form.get('new_password', '')
    if len(new_password) < 6:
        flash('পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে!', 'danger')
        return redirect(url_for('admin_panel'))

    user.set_password(new_password)
    db.session.commit()
    app.logger.info(f"অ্যাডমিন কর্তৃক পাসওয়ার্ড পরিবর্তন — লক্ষ্য ইউজার: {user.username}, অ্যাডমিন: {current_user.username}, IP: {request.remote_addr}")
    flash(f'"{user.username}"-এর পাসওয়ার্ড সফলভাবে পরিবর্তন হয়েছে!', 'success')
    return redirect(url_for('admin_panel'))


@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
def admin_delete_user(user_id):
    if not current_user.is_super_admin:
        flash('অনুমতি নেই!', 'danger')
        return redirect(url_for('dashboard'))

    if user_id == current_user.id:
        flash('নিজেকে মুছে ফেলা যাবে না!', 'danger')
        return redirect(url_for('admin_panel'))

    user = User.query.get(user_id)
    if not user:
        flash('ইউজার পাওয়া যায়নি!', 'danger')
        return redirect(url_for('admin_panel'))

    username = user.username
    db.session.delete(user)
    db.session.commit()
    app.logger.warning(f"ইউজার ডিলিট — '{username}', অ্যাডমিন: {current_user.username}, IP: {request.remote_addr}")
    flash(f'ইউজার "{username}" সফলভাবে মুছে ফেলা হয়েছে!', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin/toggle_active/<int:user_id>', methods=['POST'])
@login_required
def admin_toggle_active(user_id):
    if not current_user.is_super_admin:
        return jsonify({'success': False, 'message': 'অনুমতি নেই!'}), 403

    if user_id == current_user.id:
        return jsonify({'success': False, 'message': 'নিজেকে নিষ্ক্রিয় করা যাবে না!'}), 400

    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'message': 'ইউজার পাওয়া যায়নি!'}), 404

    user.is_active_user = not user.is_active_user
    db.session.commit()
    app.logger.info(f"ইউজার স্ট্যাটাস পরিবর্তন — '{user.username}': {'সক্রিয়' if user.is_active_user else 'নিষ্ক্রিয়'}, অ্যাডমিন: {current_user.username}")
    return jsonify({'success': True, 'is_active': user.is_active_user})


@app.route('/admin/toggle_super_admin/<int:user_id>', methods=['POST'])
@login_required
def admin_toggle_super_admin(user_id):
    if not current_user.is_super_admin:
        return jsonify({'success': False, 'message': 'অনুমতি নেই!'}), 403

    if user_id == current_user.id:
        return jsonify({'success': False, 'message': 'নিজের অ্যাডমিন সুবিধা বাতিল করা যাবে না!'}), 400

    user = User.query.get(user_id)
    if not user:
        return jsonify({'success': False, 'message': 'ইউজার পাওয়া যায়নি!'}), 404

    user.is_super_admin = not user.is_super_admin
    db.session.commit()
    app.logger.info(f"সুপার অ্যাডমিন পরিবর্তন — '{user.username}': {user.is_super_admin}, অ্যাডমিন: {current_user.username}")
    return jsonify({'success': True, 'is_super_admin': user.is_super_admin})


@app.route('/logout')
@login_required
def logout():
    app.logger.info(f"লগআউট — ইউজার: {current_user.username}, IP: {request.remote_addr}")
    logout_user()
    return redirect(url_for('login'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.logger.info("অ্যাপ চালু হয়েছে — মোবাইল কোর্ট সিস্টেম নওগাঁ")
    app.run(host='0.0.0.0', port=5000, debug=True)