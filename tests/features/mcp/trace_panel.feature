Feature: The query trace panel in Config
  The panel lists the project's recent tool calls without drawing thousands of
  rows, and points to the browser timeline for the rest.

  Scenario: Many runs are summarised, not all listed
    Given a project with 60 recorded runs
    When the trace panel is opened
    Then it summarises 60 runs and the limits that apply
    And it lists only the latest 50 runs under their days

  Scenario: Older runs are reachable from the panel
    Given a project with 60 recorded runs
    And the ster server is at "http://127.0.0.1:8765"
    When the trace panel is opened
    Then it says older runs are in the full timeline
    And a button opens the server's query trace timeline
