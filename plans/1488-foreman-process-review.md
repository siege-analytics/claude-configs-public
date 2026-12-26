# Foreman process name disambiguation

The release review identified a literal collision between the EI foreman and the Ruby Foreman process manager. The reported Ruby process request reproduced against the previous resolver. The change scopes the exclusion to the foreman alias itself. Another valid coordination signal in the same request can still select the route.

The resolver regression suite passed. Independent review of the two-file delta at SHA-256 `6d2e9a889a870ed90403f21a85ba02253a76090ed7d45c8dba7576bc30350ac1` checked real foreman and FTH requests, process/service/daemon negatives, and mixed requests with a genuine child-transfer signal. Input beyond the named process nouns retains the existing routing behavior. This affects advisory skill discovery only.

Refs #1488 and #1879.
