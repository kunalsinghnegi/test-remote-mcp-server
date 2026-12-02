from fastmcp import FastMCP
import os
import sqlite3
import aiosqlite
import tempfile
import json

# File paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Use a writable directory for SQLite
DB_PATH = os.getenv(
    "EXPENSE_DB_PATH",
    os.path.join(tempfile.gettempdir(), "expenses.db")
)

CATEGORIES_PATH = os.path.join(BASE_DIR, "categories.json")

print(f"Database path: {DB_PATH}")

mcp = FastMCP("ExpenseTracker")


# Initialize database
def init_db():
    try:
        os.makedirs(
            os.path.dirname(os.path.abspath(DB_PATH)),
            exist_ok=True
        )

        with sqlite3.connect(DB_PATH, timeout=30) as c:

            c.execute("""
                CREATE TABLE IF NOT EXISTS expenses(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                )
            """)

            c.commit()

        print("Database initialized successfully")

    except Exception as e:
        print(f"Database initialization error: {e}")
        raise


init_db()


# Tool 1: Add expense
@mcp.tool()
async def add_expense(
    date: str,
    amount: float,
    category: str,
    subcategory: str = "",
    note: str = ""
):
    """Add a new expense entry to the database."""

    try:
        async with aiosqlite.connect(DB_PATH, timeout=30) as c:

            cur = await c.execute(
                """
                INSERT INTO expenses(
                    date, amount, category, subcategory, note
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (date, amount, category, subcategory, note)
            )

            expense_id = cur.lastrowid

            await c.commit()

            return {
                "status": "success",
                "id": expense_id,
                "message": "Expense added successfully"
            }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Database error: {str(e)}"
        }


# Tool 2: List expenses
@mcp.tool()
async def list_expenses(
    start_date: str,
    end_date: str
):
    """List expense entries within an inclusive date range."""

    try:
        async with aiosqlite.connect(DB_PATH, timeout=30) as c:

            c.row_factory = aiosqlite.Row

            cur = await c.execute(
                """
                SELECT id, date, amount, category, subcategory, note
                FROM expenses
                WHERE date BETWEEN ? AND ?
                ORDER BY date DESC, id DESC
                """,
                (start_date, end_date)
            )

            rows = await cur.fetchall()

            return [dict(row) for row in rows]

    except Exception as e:
        return {
            "status": "error",
            "message": f"Error listing expenses: {str(e)}"
        }


# Tool 3: Summarize expenses
@mcp.tool()
async def summarize(
    start_date: str,
    end_date: str,
    category: str | None = None
):
    """Summarize expenses by category within a date range."""

    try:
        async with aiosqlite.connect(DB_PATH, timeout=30) as c:

            c.row_factory = aiosqlite.Row

            query = """
                SELECT
                    category,
                    SUM(amount) AS total_amount,
                    COUNT(*) AS count
                FROM expenses
                WHERE date BETWEEN ? AND ?
            """

            params = [start_date, end_date]

            if category:
                query += " AND category = ?"
                params.append(category)

            query += """
                GROUP BY category
                ORDER BY total_amount DESC
            """

            cur = await c.execute(query, params)

            rows = await cur.fetchall()

            return [dict(row) for row in rows]

    except Exception as e:
        return {
            "status": "error",
            "message": f"Error summarizing expenses: {str(e)}"
        }


# Resource: Expense categories
@mcp.resource(
    "expense:///categories",
    mime_type="application/json"
)
def categories():
    """Return available expense categories."""

    default_categories = {
        "categories": [
            "Food & Dining",
            "Transportation",
            "Shopping",
            "Entertainment",
            "Bills & Utilities",
            "Healthcare",
            "Travel",
            "Education",
            "Business",
            "Other"
        ]
    }

    try:
        with open(CATEGORIES_PATH, "r", encoding="utf-8") as f:
            return f.read()

    except FileNotFoundError:
        return json.dumps(default_categories, indent=2)

    except Exception as e:
        return json.dumps({
            "error": f"Could not load categories: {str(e)}"
        })


# Start the MCP server
if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=8000
    )