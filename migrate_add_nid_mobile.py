"""
এককালীন মাইগ্রেশন স্ক্রিপ্ট — বিদ্যমান ডাটাবেজে nid_number ও mobile_number কলাম যোগ করবে।

চালানোর নিয়মঃ
    python migrate_add_nid_mobile.py

এটি app.py-এর পাশে রেখে, একই .env / DATABASE_URL এনভায়রনমেন্ট থেকে চালাতে হবে।
স্ক্রিপ্টটি নিরাপদ — কলাম আগে থেকে থাকলে কিছুই করবে না, বিদ্যমান কোনো ডাটা মুছবে না।
"""
import os
from sqlalchemy import create_engine, text, inspect
from dotenv import load_dotenv

load_dotenv()

db_url = os.environ.get('DATABASE_URL')
if not db_url:
    raise SystemExit("DATABASE_URL এনভায়রনমেন্ট ভ্যারিয়েবল পাওয়া যায়নি। .env ফাইল চেক করুন।")

engine = create_engine(db_url)
inspector = inspect(engine)

existing_columns = {col['name'] for col in inspector.get_columns('court_records')}

statements = []
if 'nid_number' not in existing_columns:
    statements.append("ALTER TABLE court_records ADD COLUMN nid_number VARCHAR(50)")
if 'mobile_number' not in existing_columns:
    statements.append("ALTER TABLE court_records ADD COLUMN mobile_number VARCHAR(50)")

if not statements:
    print("✅ কলামগুলো আগে থেকেই আছে — কিছু করার দরকার নেই।")
else:
    with engine.begin() as conn:
        for stmt in statements:
            print(f"চালানো হচ্ছে: {stmt}")
            conn.execute(text(stmt))
    print("✅ মাইগ্রেশন সফলভাবে সম্পন্ন হয়েছে। nid_number ও mobile_number কলাম যোগ হয়েছে।")
