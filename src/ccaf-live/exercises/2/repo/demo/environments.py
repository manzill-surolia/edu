"""For checks/server_scopes.py: what two people have set in their shell. Invented values.

A real token comes from each person's own shell or password manager. It never goes in a file you commit.
"""

ENVIRONMENT = {"alice": {"HOME": "/home/alice", "TRACKER_TOKEN": "alices-own-token"},
               "carla": {"HOME": "/home/carla"}}  # new today: she hasn't set a token yet
