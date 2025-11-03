from flask import Blueprint, render_template, request, redirect, url_for, flash,session
from app import db
from app.models import Transaction
import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

main = Blueprint('main', __name__)

# -----------------------------
# Home Page
# -----------------------------
@main.route('/')
def index():
    transactions = Transaction.query.all()
    total_income = sum(t.amount for t in transactions if t.type == 'income')
    total_expense = sum(t.amount for t in transactions if t.type == 'expense')
    balance = total_income - total_expense

    return render_template('index.html', transactions=transactions, balance=balance)

# -----------------------------
# Add a transaction manually
# -----------------------------
@main.route('/add', methods=['POST'])
def add_transaction():
    description = request.form['description']
    amount = float(request.form['amount'])
    type_ = request.form['type']

    new_transaction = Transaction(description=description, amount=amount, type=type_)
    db.session.add(new_transaction)
    db.session.commit()

    flash("✅ Transaction added successfully!", "success")
    return redirect(url_for('main.index'))

# -----------------------------
# Delete a transaction
# -----------------------------
@main.route('/delete/<int:id>')
def delete_transaction(id):
    t = Transaction.query.get_or_404(id)
    db.session.delete(t)
    db.session.commit()

    flash("🗑️ Transaction deleted.", "info")
    return redirect(url_for('main.index'))

# -----------------------------
# Chart route
# -----------------------------
@main.route('/chart')
def chart():
    transactions = Transaction.query.all()
    total_income = sum(t.amount for t in transactions if t.type == 'income')
    total_expense = sum(t.amount for t in transactions if t.type == 'expense')

    chart_data = {
        'income': total_income,
        'expense': total_expense
    }

    return render_template('chart.html', chart_data=chart_data)

# -----------------------------
# Upload Excel/CSV file
# -----------------------------
@main.route('/upload', methods=['GET', 'POST'])
def upload_files():
    if request.method == "POST":
        file = request.files.get('file')

        if not file:
            flash("⚠️ No file selected.", "error")
            return redirect(request.url)

        # Try reading Excel or CSV
        try:
            if file.filename.endswith(".csv"):
                df = pd.read_csv(file)
            else:
                df = pd.read_excel(file)
        except Exception:
            flash("❌ Error reading file. Please upload a valid CSV or Excel file.", "error")
            return redirect(request.url)

        # Normalize column names
        df.columns = df.columns.str.lower().str.strip()

        # Expected columns
        expected_cols = ["description", "amount", "type"]
        missing = [col for col in expected_cols if col not in df.columns]
        if missing:
            flash(f"❌ Missing required columns: {', '.join(missing)}", "error")
            return redirect(request.url)

        duplicates = []
        new_transactions = []

        for _, row in df.iterrows():
            if pd.isna(row["amount"]) or pd.isna(row["description"]) or pd.isna(row["type"]):
                continue

            desc = str(row["description"]).strip()
            amt = float(row["amount"])
            ttype = str(row["type"]).strip().lower()

            existing = Transaction.query.filter_by(description=desc, type=ttype).first()

            if existing:
                duplicates.append({
                    "description": desc,
                    "amount": amt,
                    "type": ttype,
                    "existing_amount": existing.amount
                })
            else:
                new_transactions.append((desc, amt, ttype))

        # Save temporarily for next route
        session['duplicates'] = duplicates
        session['new_transactions'] = new_transactions

        if duplicates:
            # Ask user what to do with duplicates
            return render_template('resolve_duplicates.html', duplicates=duplicates)

        # If no duplicates, add directly
        for desc, amt, ttype in new_transactions:
            db.session.add(Transaction(description=desc, amount=amt, type=ttype))

        try:
            db.session.commit()
            flash(f"✅ {len(new_transactions)} transactions uploaded successfully!", "success")
        except SQLAlchemyError as e:
            db.session.rollback()
            flash(f"❌ Database error: {e}", "error")

        return redirect(url_for("main.index"))

    return render_template("upload.html")

@main.route('/resolve_duplicates', methods=['POST'])
def resolve_duplicates():
    choice = request.form.get('choice')  # 'sum' or 'skip'
    duplicates = session.get('duplicates', [])
    new_transactions = session.get('new_transactions', [])

    # Add all new transactions first
    for desc, amt, ttype in new_transactions:
        db.session.add(Transaction(description=desc, amount=amt, type=ttype))

    # Process duplicates
    if choice == 'sum':
        for d in duplicates:
            existing = Transaction.query.filter_by(description=d["description"], type=d["type"]).first()
            if existing:
                existing.amount += d["amount"]
    elif choice == 'skip':
        pass  # Do nothing

    try:
        db.session.commit()
        flash("✅ Transactions processed successfully!", "success")
    except SQLAlchemyError as e:
        db.session.rollback()
        flash(f"❌ Database error: {e}", "error")

    # Clean session
    session.pop('duplicates', None)
    session.pop('new_transactions', None)

    return redirect(url_for('main.index'))
