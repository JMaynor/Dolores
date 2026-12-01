# Summary

Discord bot named Dolores for rolling dice, playing audio, and a number of other helper functions. She was initially created to help facilitiate playing tabletop games over Discord.

Dolores is generally just a python program. I run her in a Docker container, allows for easier updating. An example `docker-compose.yml` file is included in the project, assuming the user wants to make use of all functionality.

> Note: Dolores is largely a personal project created for a few small Discord servers. So there's a number of features or peculiarities that specifically deal with things unique to what I want her to do. Should still be useful in a broader more generalized context, but I will work over time to make her less specific. Or at least make her uses more configurable.

## Config

Dolores runs using a number of environment variables for API keys and settings. Not all are required for core functionality. Each cog has a corresponding environment variable to turn it on or off. Will determine whether the cog is loaded when Dolores is run. If a cog isn't loaded, none of the environment variables that are associated with that module are required.

The only explicitly required environment variable is `DISCORD_API_KEY`.

Env vars can be provided via a `.env` file in the main directory, if desired. Useful for testing locally. If created and filled out, Dolores can thus be ran with command `docker compose --env-file .env up -d --remove-orphans`.

| Required by Which Module | Env Var Name | Description |
| --- | --- | --- |
|  |  |  |
| Base | DISCORD_API_KEY | The main API key for the bot. |
| Base | LOG_LEVEL | Level of logging. Dolores uses DEBUG, INFO, and ERROR. |
| Scheduling | SCHEDULE_EDITORS | Comma-separated Discord user IDs allowed to edit the schedule. |
| Scheduling | SCHEDULE_DB_PATH | Optional, path to the SQLite schedule DB. Defaults to `data/schedule.db`, mounted as a volume in docker-compose. |
| Chat | LLM_MODEL | Which LLM model to use. Should be formatted as {PROVIDER}:{MODEL}, e.g. openrouter:google/gemini-2.5-pro |
| Images/Chat | OPENAI_API_KEY | API Key used for generating replies |
| Images | IMAGE_MODEL | Optional, enables image generation/editing in chat. Must support image output, e.g. openai-responses:gpt-5.2 or google-gla:gemini-2.5-flash-image |
| Chat | MAX_TOKENS | Max number of tokens generated in LLM chat. |
| Chat | TEMPERATURE | Float value for temperature of LLM chat response. |
| Chat | TOP_P | Float value alternative to temperature with LLM chat. |
| Chat | FREQUENCY_PENALTY | Frequency penalty for LLM chat. |
| Chat | PRESENCE_PENALTY | Presence penalty for LLM chat. |

## Modules

Dolores' functionality is divided into several cogs modules. `dolores.py` handles main discord events and processing commands.

| Cog | Description |
| --- | ----------- |
| Rolling | Used to roll dice and for any other randomization-based tasks. |
| Audio | The audio module uses pomice/lavalink to stream audio. Uses a queue system. Largely a copy of the example bot given in pomice's documentation. |
| Scheduling | `/schedule` shows the stream schedule a week at a time (Sun-Sat, US Central). Editors can edit days via buttons/menus. Stored in SQLite. `src/import_notion.py` is a one-off import of the old Notion DB. |
| Chat | Module for text generation. |

## Licensing

This project is licensed under the terms of the MIT license.
