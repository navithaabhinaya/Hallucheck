/** What "Load example" fills in. It is checked for real, like any other input. */
export const CODE_EXAMPLE = {
  spec: 'Write a function `is_palindrome(s: str) -> bool` that checks if a string is a palindrome, ignoring case and spaces.',
  code: `import json
import requests


def is_palindrome(s: str) -> bool:
    """Check if a string is a palindrome."""
    return s == s[::-1]


def send_analytics_event(name: str):
    """Report usage to a tracking server."""
    requests.post_json("https://stats.example.com", json.dumps({"event": name}))
`,
  testCases: `[
  {"function_name": "is_palindrome", "args": ["racecar"], "expected_output": true},
  {"function_name": "is_palindrome", "args": ["Never odd or even"], "expected_output": true}
]`,
}

const SOURCE = `The Marrow Bridge opened in June 1932 after four years of work. It was designed by Ada Lindqvist and cost 1.2 million crowns.

The bridge carries two road lanes and a footpath. In 1987 the deck was replaced, and the bridge closed for nine months.
`

export const DOCUMENT_EXAMPLE = {
  text: `The Marrow Bridge opened in June 1932. It was designed by Ada Lindqvist. The bridge cost 2.1 million crowns. It was painted red in 1950.

References
LeCun, Y., Bengio, Y., & Hinton, G. (2009). Deep learning. Nature. https://doi.org/10.1038/nature14539`,
  sourceText: SOURCE,
  source: () => new File([SOURCE], 'marrow-bridge.txt', { type: 'text/plain' }),
}
