"""For mcp_server/which_servers.py: two developers who open the same project. home-example/ is Asha's."""

PROJECT = "/home/asha/depot"  # where Asha keeps the project; ~/.claude.json lists her local servers by this path
ASHA_ENV = {"GITHUB_PAT": "sample-value"}
BEN_ENV = {}
QUESTION = "Read the module catalogue, then tell me in two sentences which modules break if shipping_fee changes."
