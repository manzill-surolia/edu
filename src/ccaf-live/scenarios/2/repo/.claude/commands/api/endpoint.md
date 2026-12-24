---
# /api:endpoint: add one endpoint the way the team builds them.
# A team command: git shares it.
# It is in a sub-folder, so the folder becomes a prefix:
#   commands/api/endpoint.md is /api:endpoint. Commands for other areas
#   can sit next to it (commands/web/, commands/jobs/) without clashes.
# Call: /api:endpoint GET /orders/{parcelId} (the method, then the path).
# description is what Claude matches to start it by itself;
#   argument-hint shows while you type.
# Step 5: Give the typed words of custom slash commands names with arguments: $method, then $path.
#
#   In /api:endpoint GET /orders/{parcelId} the text reads more easily as $method and $path than as $0 and $1. The names in arguments take the typed words in order, so $method is GET; a name with no word becomes empty, which is why the text asks Claude to check that both are there.
#
#   Good practice: give command arguments names, and tell Claude in the text to ask for any that are missing, so it never works from an empty value.
#   Bad practice: relying on everyone to type every word: /api:endpoint GET with no path leaves $path empty, and without "ask me" Claude would have to guess one.
#
#   So arguments lists the two names and argument-hint shows them; prompt_for(command, typed) gives each name the word at its place in arguments, or nothing.
# description is what Claude matches to start /api:endpoint by itself.
description: Add an API endpoint with its handler, schema, test and OpenAPI entry
# The hint "[method] [path]" shows while you type.
argument-hint: "[method] [path]"
# The names, in the order the words are typed: $method takes the first word, $path the second.
arguments: [method, path]
---
Add the endpoint $method $path to the Parcelo API.
If the method or the path is missing, ask me for it first.

1. Write the handler in src/api/, with a zod schema for the request.
2. Add its route to src/api/app.ts.
3. Write a test next to the handler that fails, then make it pass.
4. Add the endpoint to src/api/openapi.yaml.

Tell me the files you changed, one line each.
