import os
import sqlite3
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, flash

BASE_DIR = Path(file).resolve().parent

app = Flask(name)
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "dev-key-change-before-deploy"
)
app.config["DATABASE"] = str(BASE_DIR / "finance.db")


def get_db():
    db = sqlite3.connect(app.config["DATABASE"])
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL CHECK(kind IN ('income', 'expense')),
                amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
                category TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def to_cents(value):
    try:
        amount = Decimal(value)
        if not amount.is_finite() or amount <= 0:
            return None
        cents = (amount * 100).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        if cents <= 0 or cents > 100_000_000_00:
            return None
        return int(cents)
    except (InvalidOperation, ValueError, TypeError):
        return None


@app.route("/")
def index():
    with get_db() as db:
        transactions = db.execute("""
            SELECT * FROM transactions
            ORDER BY created_at DESC, id DESC
        """).fetchall()

        totals = db.execute("""
            SELECT
                COALESCE(SUM(CASE WHEN kind = 'income'
                    THEN amount_cents ELSE 0 END), 0) AS income,
                COALESCE(SUM(CASE WHEN kind = 'expense'
                    THEN amount_cents ELSE 0 END), 0) AS expenses
            FROM transactions
        """).fetchone()

    return render_template(
        "index.html",
        transactions=transactions,
        income=totals["income"],
        expenses=totals["expenses"],
        balance=totals["income"] - totals["expenses"],
    )


@app.route("/add", methods=["POST"])
def add_transaction():
    kind = request.form.get("kind", "")
    amount = to_cents(request.form.get("amount", ""))
    category = request.form.get("category", "").strip()
    note = request.form.get("note", "").strip()

    if kind not in ("income", "expense"):
        flash("Выбери доход или расход.")
    elif amount is None:
        flash("Введи корректную положительную сумму.")
    elif not category or len(category) > 60:
        flash("Категория обязательна (до 60 символов).")
    elif len(note) > 200:
        flash("Комментарий не должен превышать 200 символов.")
    else:
        with get_db() as db:
            db.execute("""
                INSERT INTO transactions
                    (kind, amount_cents, category, note)
                VALUES (?, ?, ?, ?)
            """, (kind, amount, category, note))
        flash("Операция добавлена.")

    return redirect(url_for("index"))


@app.route("/delete/<int:transaction_id>", methods=["POST"])
def delete_transaction(transaction_id):
    with get_db() as db:
        db.execute(
            "DELETE FROM transactions WHERE id = ?",
            (transaction_id,)
        )
    flash("Операция удалена.")
    return redirect(url_for("index"))


@app.template_filter("money")
def money(cents):
    return f"{cents / 100:,.2f}".replace(",", " ")


with app.app_context():
    init_db()


if name == "main":
    app.run(debug=True)
