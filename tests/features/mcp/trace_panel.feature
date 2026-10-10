Feature: The query trace panel in Config
  The panel lists the project's recent tool calls without drawing thousands of
  rows.

  Scenario: Many runs are summarised, not all listed
    Given a project with 60 recorded runs
    When the trace panel is opened
    Then it summarises 60 runs and the limits that apply
    And it lists only the latest 50 runs under their days
