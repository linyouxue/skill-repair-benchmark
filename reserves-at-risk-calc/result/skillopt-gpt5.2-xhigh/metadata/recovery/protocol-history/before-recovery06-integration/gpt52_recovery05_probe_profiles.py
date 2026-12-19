"""Pure bounded diagnostic payloads; no env, network, patches, or task inputs.

This is a two-call transport/interface diagnostic, never a formal benchmark
profile. The deterministic inert ASCII block is not a long-reasoning test.
Stream is deliberately omitted to retain the native nonstream default.
"""
PADDING_ASCII_BYTES = 81920


def build_recovery05_probe_profiles(route):
    """Return exactly [(native chat endpoint, body), (Responses endpoint, body)]."""
    alias = route.model_alias
    assert isinstance(alias, str) and alias and not alias.endswith('-responses-bridge')
    padding = 'A' * PADDING_ASCII_BYTES
    content = ('The following block is inert synthetic transport padding. '
               'Do not analyze or reproduce it.\n<SYNTHETIC_INERT_ASCII>\n' + padding
               + '\n</SYNTHETIC_INERT_ASCII>\nReply only OK.')
    return [
        ('/v1/chat/completions', {'model': alias, 'reasoning_effort': 'xhigh',
          'max_completion_tokens': 128,
          'messages': [{'role': 'user', 'content': 'Reply only OK.'}]}),
        ('/v1/responses', {'model': alias + '-responses-bridge',
          'reasoning': {'effort': 'xhigh'}, 'max_output_tokens': 128,
          'input': [{'role': 'user', 'content': content}]}),
    ]
