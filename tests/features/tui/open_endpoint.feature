Feature: Opening an external SPARQL endpoint from the File menu

  A session can read a SPARQL endpoint instead of a file, but only when ster is started on one. File ▸ "Open
  endpoint…" switches the running session to an endpoint: it asks for the address (recent endpoints are listed), an
  optional named graph and an optional header such as an Authorization header, then reads the endpoint read-only in
  place of the open file. Pending edits are saved first, as for "Open file…".

  Scenario: The File menu offers to open an endpoint
    Given ster has a file open
    Then the File menu lists "Open endpoint…" right after "Open file…"

  Scenario: Choosing it asks for the address and lists the recent endpoints
    Given ster has a file open
    And the endpoints used before are "https://a.example/sparql" and "https://b.example/sparql"
    When "Open endpoint…" is chosen
    Then ster asks for the address of an endpoint
    And the recent endpoints are listed

  Scenario: A reachable endpoint replaces the open file with a read-only session
    Given ster has a file open
    And the endpoint "https://a.example/sparql" answers with one concept
    When an endpoint is opened at "https://a.example/sparql"
    Then ster shows the concept of the endpoint
    And ster no longer has a file open
    And the session is read-only
    And ster says "Opened https://a.example/sparql"

  Scenario: A named graph is the only graph read
    Given ster has a file open
    And the endpoint "https://a.example/sparql" answers with one concept
    When an endpoint is opened at "https://a.example/sparql" for the graph "https://a.example/g1"
    Then the endpoint was asked for the graph "https://a.example/g1"

  Scenario: An address that is not an address is refused before anything is sent
    Given ster has a file open
    When an endpoint is opened at "not an address"
    Then the form says why, and stays open
    And no request was made

  Scenario: A header that is not "Name: value" is refused before anything is sent
    Given ster has a file open
    When an endpoint is opened at "https://a.example/sparql" with the header "oops"
    Then the form says why, and stays open
    And no request was made

  Scenario: An endpoint that cannot be reached says why and keeps the open file
    Given ster has a file open
    And the endpoint "https://down.example/sparql" cannot be reached
    When an endpoint is opened at "https://down.example/sparql"
    Then ster says "Could not open https://down.example/sparql"
    And the file is still open

  Scenario: Cancelling changes nothing
    Given ster has a file open
    When the endpoint form is cancelled
    Then the file is still open

  Scenario: From an endpoint session a file can be opened again
    Given ster is reading the endpoint "https://a.example/sparql"
    When "Open file…" is chosen
    Then ster asks which file to open
