---
# /api:endpoint: add one endpoint the way the team builds them.
# A team command: git shares it.
# It is in a sub-folder, so the folder becomes a prefix:
#   commands/api/endpoint.md is /api:endpoint. Commands for other areas
#   can sit next to it (commands/web/, commands/jobs/) without clashes.
# Call: /api:endpoint GET /orders/{parcelId} (the method, then the path).
# description is what Claude matches to start it by itself;
#   argument-hint shows while you type.
# Step 5: Name the typed words with arguments: $method, then $path.
#   Why: the text can say $method and $path instead of $0 and $1.
#   - The names take the words in order: $method is the first (GET).
#   - A name with no word becomes empty, so the text below asks Claude
#     to check that both are there.
description: Add an API endpoint with its handler, schema, test and OpenAPI entry
argument-hint: "[method] [path]"
arguments: [method, path]
---
Add the endpoint $method $path to the Parcelo API.
If the method or the path is missing, ask me for it first.

1. Write the handler in src/api/, with a zod schema for the request.
2. Add its route to src/api/app.ts.
3. Write a test next to the handler that fails, then make it pass.
4. Add the endpoint to src/api/openapi.yaml.

Tell me the files you changed, one line each.
