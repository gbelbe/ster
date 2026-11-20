Feature: The editor asks an agent port to answer questions, never the plugin that runs the agent
  As a front-end beside the editor
  I want to ask for an answer, an agent page and the agents set up by name
  So that an install with no agent offers none, and one with the plugin offers the same as before

  Scenario: With no agent installed the option is off and no agent is set up
    Given no agent is installed
    Then the option is off and no agent is set up

  Scenario: With no agent installed a question is answered with why not
    Given no agent is installed
    When a question is asked
    Then the answer is an error saying no agent is installed

  Scenario: With no agent installed the agent page has no address and says why
    Given no agent is installed
    Then the agent page has no address and says why

  Scenario: The agent key opens the page the installed agent names
    Given an installed agent that names the page "http://127.0.0.1:9000/"
    When the agent key opens the page
    Then the editor says the agent page was opened at "http://127.0.0.1:9000/"

  Scenario: The agent key says why when the installed agent names no page
    Given an installed agent that cannot start the page because "no agent is set up"
    When the agent key opens the page
    Then the editor warns "no agent is set up"

  Scenario: A question typed in the query screen goes to the installed agent
    Given an installed agent that answers every question with "SELECT 1"
    When a question is asked in the query screen
    Then the query screen is given "SELECT 1"

  Scenario: The config menu lists the agents the installed agent knows and saves the choice
    Given an installed agent that knows "Claude" and has "claude.yaml" chosen
    When the config menu draws its agent choice
    Then the choice lists "Claude" for "claude.yaml" after the automatic one
    And choosing "claude.yaml" again saves it in the installed agent

  Scenario: The talk-to-graph plugin answers for the agent port
    Given the talk-to-graph plugin as the installed agent
    Then every call of the port goes to the plugin with its arguments

  Scenario: The agent key says so when no browser can be opened for the page
    Given an installed agent that names the page "http://127.0.0.1:9000/"
    And no browser can be opened
    When the agent key opens the page
    Then the editor warns "Couldn't open a browser for the agent page."
