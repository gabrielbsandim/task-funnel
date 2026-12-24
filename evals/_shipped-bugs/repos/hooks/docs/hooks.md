# Hooks

A hook receives one JSON payload on stdin, for a shell command:

```json
{"tool_name": "Bash", "cwd": "/path/of/the/project", "tool_input": {"command": "git status"}}
```

- Exit 0 lets the command run. Exit 2 blocks it, and stderr is shown to the agent.
- A hook fails open: whatever it cannot understand, it lets through with exit 0. A crash
  is shown to the user as an error on every command.
