import sqlite3
from ai_agent.settings import DATA_DIR


DB_PATH = DATA_DIR / "tickets.db"

SAMPLE_TICKETS = [
    ("INC-1001", "Finance app access request", "In progress", "Service Desk"),
    ("INC-1002", "Laptop VPN connectivity", "Waiting for user", "Workplace Support"),
    ("INC-1003", "Email setup on mobile", "Resolved", "Service Desk"),
]


def initialize_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id TEXT PRIMARY KEY,
                summary TEXT NOT NULL,
                status TEXT NOT NULL,
                owner TEXT NOT NULL
            )
            """
        )
        connection.execute("""
            CREATE TABLE IF NOT EXISTS ticket_grants (
                ticket_id TEXT NOT NULL, user_id TEXT NOT NULL,
                PRIMARY KEY (ticket_id, user_id)
            )
        """)
        connection.executemany(
            "INSERT OR IGNORE INTO tickets VALUES (?, ?, ?, ?)",
            SAMPLE_TICKETS,
        )


def list_tickets(user: str) -> list[dict]:
    initialize_db()
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute("""
            SELECT ticket_id, summary, status, owner FROM tickets
            JOIN ticket_grants USING (ticket_id)
            WHERE user_id = ? ORDER BY ticket_id
        """, (user,))
        return [dict(row) for row in rows]


def get_ticket(ticket_id: str, user: str) -> dict | None:
    initialize_db()

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT ticket_id, summary, status, owner
            FROM tickets
            WHERE ticket_id = ? AND EXISTS (
                SELECT 1 FROM ticket_grants g
                WHERE g.ticket_id = tickets.ticket_id AND g.user_id = ?
            )
            """,
            (ticket_id.upper(), user,),
        ).fetchone()

    return dict(row) if row else None

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Manage ticket visibility")
    parser.add_argument("action", choices=["grant", "revoke"])
    parser.add_argument("user")
    parser.add_argument("ticket_id")
    args = parser.parse_args()
    initialize_db()
    ticket_id = args.ticket_id.upper()
    with sqlite3.connect(DB_PATH) as db:
        if not db.execute("SELECT 1 FROM tickets WHERE ticket_id=?", (ticket_id,)).fetchone():
            parser.error("Unknown ticket")
        if args.action == "grant":
            from ai_agent.access import database
            with database() as auth:
                if not auth.execute("SELECT 1 FROM tokens WHERE user=?", (args.user,)).fetchone():
                    parser.error("Create the user before granting access")
            db.execute("INSERT OR IGNORE INTO ticket_grants VALUES (?,?)", (ticket_id, args.user))
        else:
            db.execute("DELETE FROM ticket_grants WHERE ticket_id=? AND user_id=?", (ticket_id,args.user))

if __name__ == "__main__":
    main()
