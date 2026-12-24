# Transcript

One JSON object per line, appended while the session runs.

- `{"type": "assistant", "message": {"usage": {"input_tokens": 3, "cache_read_input_tokens": 90000, "cache_creation_input_tokens": 1200, "output_tokens": 50}}}`:
  one model call. The three input fields together are the size of the context it read.
- The same with `"isSidechain": true`: a call made by a subagent.
- `{"type": "system", "subtype": "compact_boundary"}`: the session was compacted here.
- Other types exist and carry no size.
