import os
import io
import csv
from pdfkit import pdfkit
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

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
csrf = CSRFProtect(app)
#app.secret_key = "naogaon_secret_key"
load_dotenv() # এটি .env ফাইল থেকে ভেরিয়েবলগুলো পড়ে নেয়

app.secret_key = os.environ.get('SECRET_KEY')

# সেশন কনফিগারেশন (১৫ মিনিট অলস থাকলে সেশন এক্সপায়ার হবে)
app.permanent_session_lifetime = timedelta(minutes=15)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True, # জাভাস্ক্রিপ্ট সেশন কুকি পড়তে পারবে না
    SESSION_COOKIE_SECURE=False,   # শুধুমাত্র HTTPS এ কাজ করবে
    SESSION_COOKIE_SAMESITE='Lax',
)


@app.before_request
def make_session_permanent():
    session.permanent = True

# MySQL কানেকশন স্ট্রিং
#app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+mysqlconnector://naogaon_dcoffice:DCNaogaon##1122@localhost/mobile_court_naogaon'

app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL')

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Flask-Login সেটআপ
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ইউজার মডেল
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ডাটাবেস মডেল
class CourtRecord(db.Model):
    __tablename__ = 'court_records'
    id = db.Column(db.Integer, primary_key=True)
    division = db.Column(db.String(50))
    district = db.Column(db.String(50))
    upazila = db.Column(db.String(50))
    law_name = db.Column(db.String(255))
    court_count = db.Column(db.String(20))
    case_count = db.Column(db.String(20))
    fine_amount = db.Column(db.String(50))
    jail_count = db.Column(db.String(20))
    court_location = db.Column(db.String(255))
    accused_info = db.Column(db.Text)  # আসামীর তথ্যের জন্য নতুন কলাম
    jail_duration = db.Column(db.Text)
    court_date = db.Column(db.Date) # নতুন কলাম


# --- ডিফল্ট ডাটা ---
LAWS = [
 "দণ্ডবিধি,১৮৬০",
"সর্বজনীন জুয়া আইন,১৮৬৭",
"সরাই আইন,১৮৬৭",
"দালাল আইন,১৮৭৯",
"ফেরি আইন,১৮৮৫",
"রেলওয়ে আইন,১৮৯০",
"বন্দর আইন,১৯০৮",
"বিদ্যুৎ আইন,২০১৮",
"চলচ্চিত্র আইন,১৯১৮",
"কিশোর ধূমপান আইন,১৯১৯",
"বিষ আইন,১৯১৯",
"পশু নিষ্ঠুরতা আইন,১৯২০",
"পাসপোর্ট আইন,১৯২০",
"ক্যান্টনমেন্ট আইন,২০১৮",
"মহাসড়ক আইন,২০২১",
"বন আইন,১৯২৭",
"শব্দ দূষণ নিয়ন্ত্রণ বিধিমালা ২০২৫",
"বাল্যবিবাহ নিরোধ আইন,২০১৭",
"সর্বসাধারণের বিনোদনের স্থান আইন,১৯৩৩",
"পেট্রোলিয়াম আইন,২০১৬",
"ফৌজদারি আইন (শিল্প এলাকা) সংশোধন আইন,১৯৪২",
"বন্দর সংরক্ষণ (বিশেষ ব্যবস্থা) আইন,১৯৪৮",
"মৎস্য সংরক্ষণ ও রক্ষণ আইন,১৯৫০",
"প্রবেশ নিয়ন্ত্রণ আইন,১৯৫২",
"ভবন নির্মাণ আইন,১৯৫২",
"অত্যাবশ্যকীয় পণ্য নিয়ন্ত্রণ আইন,১৯৫৬",
"পশু জবাই ও মাংসের মান নিয়ন্ত্রণ আইন,২০১১",
"নিরাপদ খাদ্য আইন,২০১৩",
"বেসামরিক বিমান চলাচল অধ্যাদেশ,১৯৬০",
"বন্দর কর্তৃপক্ষের জমি ও ভবন (দখল পুনরুদ্ধার) অধ্যাদেশ,১৯৬২",
"চলচ্চিত্র সেন্সরশিপ আইন,১৯৬৩",
"কৃষি পণ্য বাজার নিয়ন্ত্রণ আইন,১৯৬৪",
"পাইলটেজ অধ্যাদেশ,১৯৬৯",
"সরকার ও স্থানীয় কর্তৃপক্ষের জমি ও ভবন (দখল পুনরুদ্ধার) অধ্যাদেশ,১৯৭০",
"বালাইনাশক আইন ২০১৮",
"জনপ্রতিনিধিত্ব আদেশ,১৯৭২",
"মুদ্রণযন্ত্র ও প্রকাশনা (ঘোষণা ও নিবন্ধন) আইন,১৯৭৩",
"বাংলাদেশ বন্যপ্রাণী (সংরক্ষণ) আদেশ,১৯৭৩",
"আঞ্চলিক সমুদ্র ও সামুদ্রিক অঞ্চল আইন,১৯৭৪",
"চট্টগ্রাম বন্দর কর্তৃপক্ষ অধ্যাদেশ,১৯৭৬",
"মংলা বন্দর কর্তৃপক্ষ আইন,২০২২",
"অভ্যন্তরীণ নৌচলাচল অধ্যাদেশ,১৯৭৬",
"বীজ আইন,২০১৮ ",
"নোট-বুক (নিষিদ্ধ)আইন,১৯৮০",
"বাংলাদেশ মেডিকেল ও ডেন্টাল কাউন্সিল আইন,২০১০",
"পাবলিক পরীক্ষা (অপরাধ) আইন,১৯৮০",
"চিকিৎসা অনুশীলন ও বেসরকারি ক্লিনিক এবং পরীক্ষাগার (নিয়ন্ত্রণ) অধ্যাদেশ,১৯৮২",
"ঔষধ ও কসমেটিক্স আইন,২০২৩",
"ওজন ও পরিমাপ মানদণ্ড আইন,২০১৮",
"মৎস্য ও মৎস্যপণ্য আইন,২০২০",
"বাংলাদেশ বণিক জাহাজ চলাচল অধ্যাদেশ,১৯৮৩",
"বাংলাদেশ ইউনানি ও আয়ুর্বেদিক চিকিৎসক অধ্যাদেশ,১৯৮৩",
"বাংলাদেশ হোমিওপ্যাথিক চিকিৎসক অধ্যাদেশ,১৯৮৩",
"সড়ক পরিবহন আইন,২০১৮",
"মাতৃদুগ্ধ বিকল্প (বিপণন নিয়ন্ত্রণ) অধ্যাদেশ,১৯৮৪",
"বাংলাদেশ স্ট্যান্ডার্ডস ও টেস্টিং ইনস্টিটিউশন আইন,২০১৮",
"অস্থাবর সম্পত্তি হুকুম দখল আইন,১৯৮৮",
"ইট প্রস্তুত ও ভাটা স্থাপন (নিয়ন্ত্রণ) আইন,২০১৩",
"আয়োডিন অভাবজনিত রোগ প্রতিরোধ আইন,১৯৮৯",
"মাদকদ্রব্য নিয়ন্ত্রণ আইন,২০১৮",
"খনি ও খনিজ সম্পদ (নিয়ন্ত্রণ ও উন্নয়ন) আইন,১৯৯২",
"বাংলাদেশ পরিবেশ সংরক্ষণ আইন,১৯৯৫",
"পানি সরবরাহ ও পয়ঃনিষ্কাশন কর্তৃপক্ষ আইন,১৯৯৬",
"বিমান-নিরাপত্তা বিরোধী অপরাধ দমন আইন,১৯৯৭",
"মানবদেহে অঙ্গ-প্রত্যঙ্গ সংযোজন আইন,১৯৯৯",
"এসিড নিয়ন্ত্রণ আইন,২০০২",
"নিরাপদ রক্ত পরিসঞ্চালন আইন,২০০২",
"অগ্নি প্রতিরোধ ও নির্বাপণ আইন,২০০৩",
"জন্ম ও মৃত্যু নিবন্ধন আইন,২০০৪",
"ধূমপান ও তামাকজাত দ্রব্য ব্যবহার (নিয়ন্ত্রণ) আইন,২০০৫",
"সার ব্যবস্থাপনা আইন,২০০৬",
"বাংলাদেশ অ্যাক্রেডিটেশন আইন,২০০৬",
"কেবল টেলিভিশন নেটওয়ার্ক পরিচালনা আইন,২০০৬",
"বাংলাদেশ শ্রম আইন,২০০৬",
"ভোক্তা অধিকার সংরক্ষণ আইন,২০০৯",
"উপজেলা পরিষদ আইন,১৯৯৮",
"স্থানীয় সরকার (পৌরসভা) আইন,২০০৯",
"স্থানীয় সরকার (সিটি কর্পোরেশন) আইন,২০০৯",
"স্থানীয় সরকার (ইউনিয়ন পরিষদ) আইন,২০০৯",
"পাট অধ্যাদেশ,১৯৬২",
"বাংলাদেশ জাতীয় সংগীত, পতাকা ও প্রতীক আদেশ,১৯৭২",
"বাংলাদেশ গ্যাস আইন,২০১০",
"দণ্ডবিধি,১৮৬০,ধারা ৫০৯",
"মহানগরী,বিভাগীয় শহর ও জেলা শহরের পৌর এলাকাসহ দেশের সকল পৌর এলাকার খেলার মাঠ, উন্মুক্ত স্থান, উদ্যান এবং প্রাকৃতিক জলাধার সংরক্ষণ আইন,২০০০",
"রিয়েল এস্টেট উন্নয়ন ও ব্যবস্থাপনা আইন,২০১০",
"বায়ুমহাল ও মাটি ব্যবস্থাপনা আইন,২০১০",
"দেওয়াল লিখন ও পোস্টার লাগানো (নিয়ন্ত্রণ) আইন,২০১২",
"বন্যপ্রাণী (সংরক্ষণ ও নিরাপত্তা) আইন,২০১২",
"দুর্যোগ ব্যবস্থাপনা আইন,২০১২",
"পণ্যে পাটজাত মোড়কের বাধ্যতামূলক ব্যবহার আইন,২০১০",
"বৈদেশিক কর্মসংস্থান ও অভিবাসী আইন,২০১৩",
"মৎস্যখাদ্য ও পশুখাদ্য আইন,২০১০",
"মৎস্য হ্যাচারি আইন,২০১০",
"ভবঘুরে ও নিরাশ্রয় ব্যক্তি (পুনর্বাসন) আইন,২০১১",
"বাংলাদেশ ট্রাভেল এজেন্সি (নিবন্ধন ও নিয়ন্ত্রণ) আইন,২০১৩",
"বাংলাদেশ হোটেল ও রেস্তোরাঁ আইন,২০১৪",
"পশুরোগ আইন,২০০৫",
"বাংলাদেশ পশু ও পশুজাত পণ্য সঙ্গনিরোধ আইন,২০০৫",
"ভোজ্যতেলে ভিটামিন 'এ' সমৃদ্ধকরণ আইন,২০১৩",
"পর্নোগ্রাফি নিয়ন্ত্রণ আইন,২০১২",
"কৃষি বিপণন আইন,২০১৮",
"বিস্ফোরক আইন,১৮৮৪",
"চট্টগ্রাম উন্নয়ন কর্তৃপক্ষ আইন,২০১৮",
"রাজশাহী উন্নয়ন কর্তৃপক্ষ আইন,২০১৮",
"খুলনা উন্নয়ন কর্তৃপক্ষ আইন,২০১৮",
"কক্সবাজার উন্নয়ন কর্তৃপক্ষ আইন,২০১৬",
"সংক্রামক রোগ (প্রতিরোধ, নিয়ন্ত্রণ ও নির্মূল) আইন,২০১৮",
"ফরমালিন নিয়ন্ত্রণ আইন,২০১৫",
"বাংলাদেশ টেলিযোগাযোগ নিয়ন্ত্রণ আইন,২০০১ এর ধারা ৭০",
"চা আইন,২০১৬",
"বাংলাদেশ ভেটেরিনারি কাউন্সিল আইন,২০১৯",
"দণ্ডবিধি,১৮৬০,ধারা ২২৮;",
"দণ্ডবিধি,১৮৬০,ধারা ১৭০ ও ১৭১;",
"বয়লার আইন,২০২২",
"বাংলাদেশ টেলিযোগাযোগ নিয়ন্ত্রণ আইন,২০০১ এর ৬৯,৭০,৭১ ধারা",
"খাদ্যদ্রব্য উৎপাদন, মজুত, স্থানান্তর,পরিবহণ, সরবরাহ, বিরতণ ও বিপণন (ক্ষতিকর কার্যক্রম প্রতিরোধ) আইন,২০২৩ ",
"বাংলাদেশ সরকারী কর্ম কমিশন আইন,২০২৩ ",
"ভূমি অপরাধ প্রতিরোধ ও প্রতিকার আইন,২০২৩",
"দণ্ডবিধি,১৮৬০,ধারা ২৬২",
"কপিরাইট আইন,২০২৩ ",
"বাংলাদেশ পানি আইন,২০১৩ "
]
DIVISIONS = ["রাজশাহী"]
DISTRICTS = ["নওগাঁ"]
UPAZILAS = ["নওগাঁ সদর", "বদলগাছী", "আত্রাই", "রানীনগর", "মান্দা", "মহাদেবপুর", "পোরশা", "সাপাহার", "পত্নীতলা", "নিয়ামতপুর", "ধামইরহাট"]
MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]

# সংখ্যাকে বাংলায় রূপান্তর করার ফাংশন
def convert_to_bn(number):
    if number is None:
        return ""
    # সংখ্যাটি স্ট্রিং এ রূপান্তর করা
    number_str = str(number)
    
    # ইংরেজি ও বাংলা সংখ্যার ম্যাপ
    en_to_bn = {
        '0': '০', '1': '১', '2': '২', '3': '৩', '4': '৪',
        '5': '৫', '6': '৬', '7': '৭', '8': '৮', '9': '৯'
    }
    
    result = ""
    for char in number_str:
        if char in en_to_bn:
            result += en_to_bn[char]
        else:
            result += char # যদি আগে থেকেই বাংলা থাকে তবে তা அப்படியே থাকবে
    return result

@app.template_filter('format_date_bn')

def format_date_bn(value):
    if value is None:
        return ""
    # যদি এটি ডেট অবজেক্ট হয় তবে স্ট্রিং এ রূপান্তর
    if hasattr(value, 'strftime'):
        value = value.strftime('%d-%m-%Y')
    
    return convert_to_bn(value)

# টেমপ্লেটে ব্যবহারের জন্য এটি যুক্ত করুন (render_template এর আগে)
app.jinja_env.filters['format_date_bn'] = format_date_bn

# --- রুটসমূহ ---

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

# রেট লিমিট সেটআপ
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
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash("ভুল ইউজারনেম অথবা পাসওয়ার্ড!", "danger")
            
    return render_template('login.html')

@app.route('/dashboard', methods=['GET', 'POST'])
@login_required
def dashboard():
    if request.method == 'POST':
        date_str = request.form.get('court_date') # '2026-06-03' ফরম্যাটে আসবে
        new_record = CourtRecord(
            division=request.form.get('division'),
            district=request.form.get('district'),
            upazila=request.form.get('upazila'),
            court_location=request.form.get('court_location'),
            law_name=request.form.get('law_name'),
            court_count=convert_to_bn(request.form.get('court_count')),
            case_count=convert_to_bn(request.form.get('case_count')),
            fine_amount=convert_to_bn(request.form.get('fine_amount')),
            jail_count=convert_to_bn(request.form.get('jail_count')),
            accused_info=request.form.get('accused_info'), # নতুন ইনপুট
            jail_duration = request.form.get('jail_duration'), # নতুন ইনপুট
           court_date=datetime.strptime(date_str, '%Y-%m-%d').date() # স্ট্রিং থেকে ডেট অবজে
        )
        db.session.add(new_record)
        db.session.commit()
        flash("ডাটা সফলভাবে সংরক্ষিত হয়েছে!", "success")
        return redirect(url_for('dashboard'))

    return render_template('dashboard.html',
                           laws=LAWS,
                           upazilas=UPAZILAS,
                           months=MONTHS,
                           division=DIVISIONS,
                           district=DISTRICTS)

# ডায়নামিক কোয়েরি ফিল্টার জেনারেটর ফাংশন
def get_filtered_records(args):
    month = args.get('filter_month')
    year_input = args.get('filter_year')
    division = args.get('filter_division')
    district = args.get('filter_district')
    upazila = args.get('filter_upazila')
    law = args.get('filter_law')
    accused = args.get('filter_accused_info')
    location = args.get('filter_location')
    jailed_duration=args.get('filter_jailed_duration')
    
    query = CourtRecord.query

    # মাসের ফিল্টার
    if month and month.strip() != "" and month != "সকল মাস":
        if month in MONTHS:
            month_index = MONTHS.index(month) + 1
            query = query.filter(db.extract('month', CourtRecord.court_date) == month_index)
            
    # বছরের ফিল্টার (বাংলা ও ইংরেজি উভয় সাপোর্ট করবে)
    if year_input and year_input.strip() != "" and year_input != "সকল বছর":
        # বাংলা সংখ্যাকে ইংরেজিতে রূপান্তর করার লজিক
        bn_digits = "০১২৩৪৫৬৭৮৯"
        en_digits = "0123456789"
        trans = str.maketrans(bn_digits, en_digits)
        en_year = year_input.translate(trans)
        
        query = query.filter(db.extract('year', CourtRecord.court_date) == en_year)

    # অন্যান্য ফিল্টার
    if division and division != "সকল বিভাগ":
        query = query.filter(CourtRecord.division == division)
    if district and district != "সকল জেলা":
        query = query.filter(CourtRecord.district == district)
    if upazila and upazila != "সকল উপজেলা":
        query = query.filter(CourtRecord.upazila == upazila)
    if law and law != "সকল আইন":
        query = query.filter(CourtRecord.law_name == law)
    if accused and accused.strip() != "":
        query = query.filter(CourtRecord.accused_info.contains(accused))
    if location and location.strip() != "":
        query = query.filter(CourtRecord.court_location.contains(location))

    if jailed_duration and jailed_duration.strip() != "":
        query = query.filter(CourtRecord.jail_duration.contains(jailed_duration))

    

    return query.order_by(CourtRecord.court_date.desc()).all()

@app.route('/report')
##@login_required

def report():
    # ডাটাবেস থেকে ফিল্টার করা রেকর্ড নিয়ে আসা
    records = get_filtered_records(request.args)
    
    # সেশন থেকে সরাসরি ডাটা না নিয়ে Flask-Login এর current_user ব্যবহার করা ভালো
    return render_template('report.html',
                           records=records,
                           division=DIVISIONS,
                           district=DISTRICTS,
                           upazilas=UPAZILAS,
                           laws=LAWS,
                           months=MONTHS)


@app.route('/report/download')
##@login_required
def download_report():
    # URL এর প্যারামিটার থেকে আপনার ছবির ফিল্ড অনুযায়ী ডাটা সংগ্রহ
    f_division = request.args.get('filter_division')
    f_district = request.args.get('filter_district')
    f_upazila = request.args.get('filter_upazila')
    f_month = request.args.get('filter_month')
    f_year = request.args.get('filter_year')

    # ফিল্টার অনুযায়ী ডাটাবেস থেকে রেকর্ড নিয়ে আসা
    records = get_filtered_records(request.args)

    # ইন-মেমোরি ফাইল তৈরি করা
    output = io.StringIO()
    # বাংলা ফন্ট এক্সেলের জন্য ঠিক রাখতে UTF-8-BOM যোগ করা
    output.write(u'\ufeff')

    writer = csv.writer(output)

    # --- রিপোর্টের হেডিং অংশ (আপনার ছবির ফিল্ড অনুযায়ী) ---
    writer.writerow(["মোবাইল কোর্ট প্রতিবেদন"])
    
    # প্রথম সারিতে বিভাগ ও জেলা
    writer.writerow([f"বিভাগ: {f_division}", f"জেলা: {f_district}"])
    
    # দ্বিতীয় সারিতে উপজেলা, মাস ও বছর (ছবির সিকুয়েন্স অনুযায়ী)
    writer.writerow([
        f"উপজেলা: {f_upazila}", 
        f"মাস: {f_month}", 
        f"বছর: {convert_to_bn(f_year) if f_year != 'সকল বছর' else f_year}"
    ])
    
    writer.writerow([]) # টেবিলের আগে একটি খালি সারি (গ্যাপ)

    # মূল টেবিলের কলামের নামসমূহ
    writer.writerow([
        "ক্রমিক নং", "বিভাগ", "জেলা", "উপজেলা", "আইনের নাম",
        "আদালতের সংখ্যা", "মামলার সংখ্যা", "জরিমানার পরিমাণ (টাকা)", "কারাদণ্ড সংখ্যা", "মাস", "বছর"
    ])

    # ডেটা সারিগুলো যোগ করা
    for index, record in enumerate(records, start=1):
     writer.writerow([
        convert_to_bn(index),
        record.division,
        record.district,
        record.upazila,
        record.law_name,
        record.court_count,
        record.case_count,
        record.fine_amount,
        record.jail_count,
        format_date_bn(record.court_date) if record.court_date else record.month,
        record.court_date.year if record.court_date else record.year
         ])

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-disposition": "attachment; filename=Mobile_Court_Report.csv"}
    )

@app.route('/report/pdf')
##@login_required
def download_pdf_report():
    # ফিল্টার ডাটা সংগ্রহ
    f_division = request.args.get('filter_division', 'সকল বিভাগ')
    f_district = request.args.get('filter_district', 'সকল জেলা')
    f_upazila = request.args.get('filter_upazila', 'সকল উপজেলা')
    f_month = request.args.get('filter_month', 'সকল মাস')
    f_year = request.args.get('filter_year', 'সকল বছর')

    records = get_filtered_records(request.args)

    # একটি HTML টেমপ্লেট তৈরি করা যা PDF এ রূপান্তরিত হবে
    # এখানে ছবির মতো হেডার এবং টেবিল ডিজাইন করা হয়েছে
    rendered = render_template('pdf_report_template.html', 
                               records=records,
                               f_division=f_division,
                               f_district=f_district,
                               f_upazila=f_upazila,
                               f_month=f_month,
                               f_year=convert_to_bn(f_year) if f_year != 'সকল বছর' else f_year)

    # PDF কনফিগারেশন (বাংলা ফন্ট সাপোর্ট করার জন্য এনকোডিং সেট করা)
    options = {
        'encoding': "UTF-8",
        'quiet': ''
    }

    pdf = pdfkit.from_string(rendered, False, options=options)

    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-disposition": "attachment; filename=Mobile_Court_Report.pdf"}
    )


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000, debug=True)
