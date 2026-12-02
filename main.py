from fastmcp import FastMCP
from contextlib import asynccontextmanager

import os
import asyncio
import aiosqlite
import aiofiles
import tempfile
import json


# ==========================
# FILE PATHS
# ==========================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.getenv(
    "EXPENSE_DB_PATH",
    os.path.join(tempfile.gettempdir(), "expenses.db")
)

CATEGORIES_PATH = os.path.join(
    BASE_DIR,
    "categories.json"
)

print(f"Database path: {DB_PATH}")


# ==========================
# DATABASE INITIALIZATION
# ==========================

async def init_db():
    try:

        # Create the database directory without blocking
        await asyncio.to_thread(
            os.makedirs,
            os.path.dirname(os.path.abspath(DB_PATH)),
            exist_ok=True
        )

        async with aiosqlite.connect(
            DB_PATH,
            timeout=30
        ) as c:

            await c.execute("""
                CREATE TABLE IF NOT EXISTS expenses(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT DEFAULT '',
                    note TEXT DEFAULT ''
                )
            """)

            await c.commit()

        print("Database initialized successfully")

    except Exception as e:
        print(f"Database initialization error: {e}")
        raise


# ==========================
# SERVER LIFESPAN
# ==========================

@asynccontextmanager
async def lifespan(server: FastMCP):

    print("Starting Expense Tracker server...")

    await init_db()

    try:
        yield {}
    finally:
        print("Expense Tracker server shutting down...")


# Initialize MCP server
mcp = FastMCP(
    "ExpenseTracker",
    lifespan=lifespan
)


# ==========================
# TOOL 1: ADD EXPENSE
# ==========================

@mcp.tool()
async def add_expense(
    date: str,
    amount: float,
    category: str,
    subcategory: str = "",
    note: str = ""
):
    """Add a new expense entry to the database.
    Use YYYY-MM-DD format for the date.
    """

    try:

        async with aiosqlite.connect(
            DB_PATH,
            timeout=30
        ) as c:

            async with c.execute(
                """
                INSERT INTO expenses(
                    date,
                    amount,
                    category,
                    subcategory,
                    note
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (date, amount, category, subcategory, note)
            ) as cur:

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


# ==========================
# TOOL 2: LIST EXPENSES
# ==========================

@mcp.tool()
async def list_expenses(
    start_date: str,
    end_date: str
):
    """List expenses within an inclusive date range.
    Use YYYY-MM-DD format for both dates.
    """

    try:

        async with aiosqlite.connect(
            DB_PATH,
            timeout=30
        ) as c:

            c.row_factory = aiosqlite.Row

            async with c.execute(
                """
                SELECT
                    id,
                    date,
                    amount,
                    category,
                    subcategory,
                    note
                FROM expenses
                WHERE date BETWEEN ? AND ?
                ORDER BY date DESC, id DESC
                """,
                (start_date, end_date)
            ) as cur:

                rows = await cur.fetchall()

            return [dict(row) for row in rows]

    except Exception as e:

        return {
            "status": "error",
            "message": f"Error listing expenses: {str(e)}"
        }


# ==========================
# TOOL 3: SUMMARIZE EXPENSES
# ==========================

@mcp.tool()
async def summarize(
    start_date: str,
    end_date: str,
    category: str | None = None
):
    """Summarize expenses by category within a date range.
    Use YYYY-MM-DD format for both dates.
    """

    try:

        async with aiosqlite.connect(
            DB_PATH,
            timeout=30
        ) as c:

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

            async with c.execute(query, params) as cur:

                rows = await cur.fetchall()

            return [dict(row) for row in rows]

    except Exception as e:

        return {
            "status": "error",
            "message": f"Error summarizing expenses: {str(e)}"
        }


# ==========================
# RESOURCE: CATEGORIES
# ==========================

@mcp.resource(
    "expense:///categories",
    mime_type="application/json"
)
async def categories():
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

        async with aiofiles.open(
            CATEGORIES_PATH,
            mode="r",
            encoding="utf-8"
        ) as f:

            return await f.read()

    except FileNotFoundError:

        return json.dumps(
            default_categories,
            indent=2
        )

    except Exception as e:

        return json.dumps({
            "error": f"Could not load categories: {str(e)}"
        })


# ==========================
# START MCP SERVER
# ==========================

async def main():

    await mcp.run_async(
        transport="http",
        host="0.0.0.0",
        port=8000
    )


if __name__ == "__main__":
    asyncio.run(main())