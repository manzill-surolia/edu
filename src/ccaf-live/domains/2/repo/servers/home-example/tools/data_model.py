"""
Priya's experiment, not ready for the team: which fields the tables of the claims system have

It is on her computer only, and her ~/.claude.json starts it, so no colleague's agent sees the private fields.
It needs: pip install mcp
"""

TABLES = {
    "customers": ["customer_id", "name", "email", "bank_account (private)"],
    "policies": ["policy_id", "customer_id", "text"],
    "claims": ["claim_id", "policy_id", "cover", "date", "amount", "fraud_note (private)"],
}


def describe_table(table: str) -> str:
    """Lists the fields of one table of the claims system: customers, policies or claims. For work on our own code, not for a
    question about a customer or a claim."""
    return f"{table}: {', '.join(TABLES[table])}" if table in TABLES else f"No table {table}. There are: {', '.join(TABLES)}"


if __name__ == "__main__":
    from mcp.server import MCPServer

    server = MCPServer("data-model")
    server.tool()(describe_table)
    server.run()
