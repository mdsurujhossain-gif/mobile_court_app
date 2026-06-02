import os
import io
import csv
import pdfkit
from datetime import timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, session, Response
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)
app.secret_key = "naogaon_secret_key"

# সেশন কনফিগারেশন (১৫ মিনিট অলস থাকলে সেশন এক্সপায়ার হবে)
app.permanent_session_lifetime = timedelta(minutes=15)

@app.before_request
def make_session_permanent():
    session.permanent = True

# MySQL কানেকশন স্ট্রিং
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+mysqlconnector://naogaon_dcoffice:DCNaogaon##1122@localhost/mobile_court_naogaon'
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
    month = db.Column(db.String(20))
    year = db.Column(db.String(20))
    accused_info = db.Column(db.Text)  # আসামীর তথ্যের জন্য নতুন কলাম

# --- ডিফল্ট ডাটা ---
LAWS = [
    "মাদকদ্রব্য নিয়ন্ত্রণ আইন, ২০১৮", "সড়ক পরিবহন আইন, ২০১৮", "ভোক্তা অধিকার সংরক্ষণ আইন, ২০০৯",
    "পণ্যে পাটজাত মোড়কের বাধ্যতামূলক ব্যবহার আইন, ২০১০", "দণ্ডবিধি, ১৮৬০ এর ১৮৮, ২৯১ ধারা",
    "ওজন ও পরিমাপ মানদণ্ড আইন, ২০১৮", "কৃষি বিপণন আইন, ২০১৮", "বালুমহাল ও মাটি ব্যবস্থাপনা আইন, ২০১০",
    "ধূমপান ও তামাকজাত দ্রব্য ব্যবহার (নিয়ন্ত্রণ) আইন, ২০০৫", "ঔষধ ও কসমেটিকস আইন, ২০২৩",
    "বাংলাদেশ পরিবেশ সংরক্ষণ আইন, ১৯৯৫", "বাংলাদেশ হোটেল ও রেস্তোরাঁ আইন, ২০১৪", "বঙ্গীয় প্রকাশ্য জুয়া আইন, ১৮৬৭",
    "ইট প্রস্তুত ও ভাটা স্থাপন আইন, ২০১৩", "সার ব্যবস্থাপনা আইন, ২০০৬", "বাংলাদেশ স্ট্যান্ডার্ডস এ্যান্ড টেস্টিং ইন্সটিটিউশন আইন, ২০১৮",
    "মৎস্য সুরক্ষা ও সংরক্ষণ আইন, ১৯৫০", "মৎস্য ও পশু খাদ্য আইন, ২০১০", "শব্দ দূষণ (নিয়ন্ত্রণ) বিধিমালা, ২০০৬",
    "স্থানীয় সরকার (ইউনিয়ন পরিষদ) আইন, ২০০৯", "অত্যাবশ্যকীয় পণ্য নিয়ন্ত্রণ আইন, ১৯৫৬"
]
DIVISIONS = ["রাজশাহী"]
DISTRICTS = ["নওগাঁ"]
UPAZILAS = ["নওগাঁ সদর", "বদলগাছী", "আত্রাই", "রানীনগর", "মান্দা", "মহাদেবপুর", "পোরশা", "সাপাহার", "পত্নীতলা", "নিয়ামতপুর", "ধামইরহাট"]
MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]

# সংখ্যাকে বাংলায় রূপান্তর করার ফাংশন
def convert_to_bn(input_str):
    if input_str is None or str(input_str).strip() == "": 
        return "০"
    input_str = str(input_str).strip()
    en_digits = "0123456789"
    bn_digits = "০১২৩৪৫৬৭৮৯"
    mapping = str.maketrans(en_digits, bn_digits)
    return input_str.translate(mapping)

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
        new_record = CourtRecord(
            division=request.form.get('division'),
            district=request.form.get('district'),
            upazila=request.form.get('upazila'),
            law_name=request.form.get('law_name'),
            court_count=convert_to_bn(request.form.get('court_count')),
            case_count=convert_to_bn(request.form.get('case_count')),
            fine_amount=convert_to_bn(request.form.get('fine_amount')),
            jail_count=convert_to_bn(request.form.get('jail_count')),
            accused_info=request.form.get('accused_info'), # নতুন ইনপুট
            month=request.form.get('month'),
            year=convert_to_bn(request.form.get('year'))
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
    law	= args.get('filter_law')
    accused=args.get('filter_accused_info')
    query = CourtRecord.query

    if month and month.strip() != "" and month != "সকল মাস":
        query = query.filter(CourtRecord.month == month.strip())
    if year_input and year_input.strip() != "":
        search_year = convert_to_bn(year_input.strip())
        query = query.filter(CourtRecord.year == search_year)
    if division and division != "সকল বিভাগ":
        query = query.filter(CourtRecord.division == division)
    if district and district != "সকল জেলা":
        query = query.filter(CourtRecord.district == district)
    if upazila and upazila != "সকল উপজেলা":
        query = query.filter(CourtRecord.upazila == upazila)
    # নতুন যুক্ত করা আইনের ফিল্টার লজিক
    if args.get('filter_law') and args.get('filter_law') != "সকল আইন":
        query = query.filter(CourtRecord.law_name == law)
    if accused and accused != 'সকল আসামী':
        query = query.filter(CourtRecord.accused_info.contains(accused))

    return query.all()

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
            record.month,
            record.year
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
